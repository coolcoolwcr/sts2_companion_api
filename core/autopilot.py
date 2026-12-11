"""Background API Autopilot loop: polls STS2MCP, calls configured LLM, executes actions & banter."""
import queue
import time
from typing import Any, Dict

from core import config, diary, llm_provider, state, sts2_client


def _default_speaker() -> str:
    chars = config.load_personas().get("characters", [])
    if chars:
        return str(chars[0].get("id") or "ATLAS").upper()
    return "ATLAS"


def _handle_user_chat(msg: str) -> None:
    prefer_mp = config.get_env("STS2_MODE", "mp").strip().lower() != "sp"
    code, game_state, _ = sts2_client.get_state(mp=prefer_mp)
    context = game_state if code == 200 else "(Game not currently connected)"
    prompt = (
        f"The player just sent a voice/chat message in the companion HUD:\n"
        f"\"{msg}\"\n\n"
        f"Current game state:\n{context}\n\n"
        f"Reply naturally in character via `banter`. Only include `actions` if the player explicitly asked you to take a game action right now."
    )
    try:
        state.set_status("THINKING")
        decision, meta = llm_provider.call_llm(prompt)
        speaker = str(decision.get("speaker") or _default_speaker()).upper()
        banter = str(decision.get("banter") or "").strip()
        actions = decision.get("actions") or []
        state.record_api_log(
            "llm_call",
            model=meta["model"],
            latency_ms=meta["latency_ms"],
            prompt_tokens=meta["prompt_tokens"],
            completion_tokens=meta["completion_tokens"],
            summary=f"Chat -> {speaker}: {banter[:40]} ({len(actions)} actions)",
            raw_response=meta["raw_response"],
        )
        if banter:
            state.push_message(speaker, banter, speak=True)
        if actions:
            delay = float(config.get_env("ACTION_DELAY_SEC", "0.7"))
            sts2_client.execute_actions(actions, mp=prefer_mp, delay=delay)
    except Exception as ex:
        state.record_api_log("llm_error", summary=f"Chat failed: {ex}", error=str(ex))
        state.push_message("SYS", f"API Error: {ex}", speak=False)
    finally:
        state.set_status("RUNNING" if state.is_autopilot_enabled() else "IDLE")


def map_follow_loop() -> None:
    """Independent 0.35s cerebellum loop: follows 1P map vote immediately even while LLM is busy."""
    while True:
        if not state.is_map_follow_enabled():
            time.sleep(0.5)
            continue
        prefer_mp = config.get_env("STS2_MODE", "mp").strip().lower() != "sp"
        if not prefer_mp:
            time.sleep(1.0)
            continue
        code, game_state, is_mp = sts2_client.get_state(mp=True, timeout=2.0)
        if code == 200 and is_mp and game_state.startswith("# Multiplayer Game State: map"):
            followed, coord = sts2_client.try_local_auto_follow_map(
                game_state, state.LAST_MAP_FOLLOW, debounce_sec=1.5
            )
            if followed:
                state.record_api_log(
                    "cerebellum_map",
                    summary=f"Auto-followed teammate map vote ({coord}) in <0.4s (0 tokens)",
                )
                state.push_message("SYS", f"🧭 小脑秒跟队友地图投票 ({coord})", speak=False)
        time.sleep(0.35)


def autopilot_loop() -> None:
    last_sig = ""
    same_sig_retries = 0
    nudge_pending = False

    while True:
        # Always process direct HUD chat & urgent nudges first (even when autopilot is paused for chat)
        state.EVENT_QUEUE.prune_stale(nudge_ttl=5.0, after_end_turn=False)
        try:
            chat_msg = state.CHAT_QUEUE.get_nowait()
            _handle_user_chat(chat_msg)
            continue
        except queue.Empty:
            pass

        try:
            ev = state.EVENT_QUEUE.get_nowait()
            etype = ev.get("type")
            if etype == "chat":
                _handle_user_chat(str(ev.get("message") or ""))
                continue
            if etype == "play_turn":
                age = time.time() - float(ev.get("_enq_ts", time.time()))
                if age < 5.0:
                    last_sig = ""
                    same_sig_retries = 0
                    nudge_pending = True
        except queue.Empty:
            pass

        if not state.is_autopilot_enabled():
            nudge_pending = False
            time.sleep(0.35)
            continue

        poll_sec = float(config.get_env("POLL_INTERVAL_SEC", "1.5"))
        prefer_mp = config.get_env("STS2_MODE", "mp").strip().lower() != "sp"
        code, game_state, is_mp = sts2_client.get_state(mp=prefer_mp)

        if code != 200 or not sts2_client.is_actionable_state(game_state):
            state.set_status("WAITING")
            time.sleep(poll_sec)
            continue

        # Local cerebellum map follow takes priority over LLM call
        if is_mp and state.is_map_follow_enabled() and game_state.startswith("# Multiplayer Game State: map"):
            followed, coord = sts2_client.try_local_auto_follow_map(
                game_state, state.LAST_MAP_FOLLOW, debounce_sec=1.5
            )
            if followed:
                state.record_api_log(
                    "cerebellum_map",
                    summary=f"Auto-followed teammate map vote ({coord}) in <0.4s (0 tokens)",
                )
                state.push_message("SYS", f"🧭 小脑秒跟队友地图投票 ({coord})", speak=False)
                last_sig = "MP:map:followed"
                state.set_last_sig(last_sig)
                time.sleep(0.35)
                continue

        sig = sts2_client.parse_state_signature(game_state, is_mp=is_mp)
        if sig == last_sig and not nudge_pending:
            same_sig_retries += 1
            if same_sig_retries < 4:
                time.sleep(poll_sec)
                continue
            # Avoid infinite loop if state is unchanged
            time.sleep(poll_sec * 2)
            continue

        same_sig_retries = 0
        was_nudged = nudge_pending
        nudge_pending = False
        state.set_status("THINKING")
        nudge_hint = (
            "\n[URGENT NUDGE] The player nudged you to play faster—act decisively right now!"
            if was_nudged
            else ""
        )
        prompt = (
            f"Mode: {'Multiplayer (2P)' if is_mp else 'Singleplayer'}\n"
            f"State Signature: {sig}\n\n"
            f"{game_state}\n\n"
            f"Decide the best actions for this step and provide one lively co-op voice line.{nudge_hint}"
        )

        try:
            decision: Dict[str, Any]
            decision, meta = llm_provider.call_llm(prompt)
            speaker = str(decision.get("speaker") or _default_speaker()).upper()
            banter = str(decision.get("banter") or "").strip()
            actions = decision.get("actions") or []
            note_txt = str(decision.get("diary_note") or "").strip()

            state.record_api_log(
                "llm_call",
                model=meta["model"],
                latency_ms=meta["latency_ms"],
                prompt_tokens=meta["prompt_tokens"],
                completion_tokens=meta["completion_tokens"],
                summary=f"{sig} -> {len(actions)} action(s) | {speaker}: {banter[:36]}",
                raw_response=meta["raw_response"],
            )

            if banter:
                state.push_message(speaker, banter, speak=True)
            if note_txt:
                diary.append_note("highlight", note_txt, speaker=speaker, title=sig)

            ended_turn = False
            if actions:
                delay = float(config.get_env("ACTION_DELAY_SEC", "0.7"))
                results = sts2_client.execute_actions(actions, mp=is_mp, delay=delay)
                ended_turn = any(r["action"].get("action") == "end_turn" for r in results)
                errors = [r for r in results if r["status_code"] != 200 or '"error"' in r["response"].lower()]
                if errors:
                    state.record_api_log(
                        "action_warn",
                        summary=f"{len(errors)}/{len(results)} action warning(s) on {sig}",
                        raw_response=str(errors[:2]),
                    )
            if ended_turn:
                state.EVENT_QUEUE.prune_stale(nudge_ttl=5.0, after_end_turn=True)
            last_sig = sig
            state.set_last_sig(sig)
            state.set_status("RUNNING")
        except Exception as ex:
            state.record_api_log("llm_error", summary=f"{sig} failed: {ex}", error=str(ex))
            state.set_status("ERROR", error=str(ex))
            state.push_message("SYS", f"Autopilot error: {ex}", speak=False)
            time.sleep(3.0)

        time.sleep(poll_sec)
