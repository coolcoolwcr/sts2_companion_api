#!/usr/bin/env python3
"""Standalone CLI for Direct Agent / MCP-CLI Co-op (Mode B).

Allows external coding Agents (Claude Code, Cursor, Gemini CLI, OpenClaw, Codex)
to inspect Slay the Spire 2 game state, execute actions via STS2MCP (:15526),
send voice banter to the Cyber Companion HUD (:15527), and log run diary notes.
"""
import argparse
import json
import sys
import urllib.request

from core import config, diary, sts2_client

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

_NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _bridge_url() -> str:
    port = config.get_env("HUD_BRIDGE_PORT", "15527")
    return f"http://127.0.0.1:{port}"


def _notify_hud(speaker: str, text: str, speak: bool = True) -> bool:
    try:
        payload = json.dumps({"speaker": speaker, "text": text, "speak": speak}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"{_bridge_url()}/notify",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with _NO_PROXY.open(req, timeout=3) as resp:
            return resp.status == 200
    except Exception:
        return False


def peek_and_print_nudge() -> None:
    """Non-blocking mid-turn piggyback: checks /api/peek_nudge on local HUD bridge."""
    try:
        with _NO_PROXY.open(f"{_bridge_url()}/api/peek_nudge", timeout=0.6) as resp:
            if resp.status != 200:
                return
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        if not data.get("has_urgent"):
            return
        print("\n=== ⚡ URGENT USER NUDGE / CHAT ===")
        for ev in data.get("events") or []:
            etype = ev.get("type")
            msg = str(ev.get("message") or "").strip()
            if etype == "play_turn":
                extra = f" ({msg})" if msg else ""
                print(f"[NUDGE] Player nudged you to play faster this turn!{extra}")
            elif etype == "chat" and msg:
                print(f"[CHAT] Player said: {msg}")
    except Exception:
        return


def cmd_state(args: argparse.Namespace) -> int:
    code, txt, is_mp = sts2_client.get_state(mp=args.mp, fmt=args.format)
    if code != 200:
        print(f"ERROR (HTTP {code}): {txt}", file=sys.stderr)
        return 1
    print(txt)
    peek_and_print_nudge()
    return 0


def cmd_act(args: argparse.Namespace) -> int:
    raw = sys.stdin.read() if args.actions == "-" else args.actions
    try:
        parsed = json.loads(raw)
    except Exception as ex:
        print(f"ERROR: Invalid JSON actions: {ex}", file=sys.stderr)
        return 1

    actions = parsed if isinstance(parsed, list) else [parsed]
    if args.say_text:
        _notify_hud(args.say_speaker, args.say_text, speak=True)

    results = sts2_client.execute_actions(actions, mp=args.mp, delay=args.delay)
    for r in results:
        print(f"[{r['step']}/{len(results)}] {r['action']} -> HTTP {r['status_code']}: {r['response']}")
    peek_and_print_nudge()
    return 0 if all(r["status_code"] == 200 for r in results) else 1


def cmd_nudge(args: argparse.Namespace) -> int:
    try:
        payload = json.dumps({"message": args.message}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"{_bridge_url()}/nudge",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with _NO_PROXY.open(req, timeout=3) as resp:
            ok = resp.status == 200
    except Exception:
        ok = False
    print(json.dumps({"ok": ok, "queued": "play_turn"}, ensure_ascii=False))
    return 0 if ok else 1


def cmd_say(args: argparse.Namespace) -> int:
    ok = _notify_hud(args.speaker, args.text, speak=not args.silent)
    print(json.dumps({"ok": ok, "speaker": args.speaker.upper(), "text": args.text}, ensure_ascii=False))
    return 0 if ok else 1


def cmd_note(args: argparse.Namespace) -> int:
    path = diary.append_note(args.kind, args.text, speaker=args.speaker, title=args.title)
    print(f"Diary updated ({args.kind}): {path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="STS2 Companion CLI (STS2MCP :15526 + HUD :15527)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_state = sub.add_parser("state", help="Fetch current STS2 game state")
    p_state.add_argument("--mp", action="store_true", help="Prefer multiplayer endpoint")
    p_state.add_argument("--format", choices=["markdown", "json"], default="markdown")
    p_state.set_defaults(func=cmd_state)

    p_act = sub.add_parser("act", help="Execute one or more JSON actions")
    p_act.add_argument("actions", help="JSON object/array string, or '-' to read from stdin")
    p_act.add_argument("--mp", action="store_true", help="Prefer multiplayer endpoint")
    p_act.add_argument("--delay", type=float, default=0.7, help="Seconds between chained actions")
    p_act.add_argument("--say-speaker", default="ATLAS", help="Optional HUD speaker name")
    p_act.add_argument("--say-text", default="", help="Optional HUD voice line")
    p_act.set_defaults(func=cmd_act)

    p_say = sub.add_parser("say", help="Send a voice banter line to the Companion HUD")
    p_say.add_argument("speaker", help="Character ID from personas.yaml (e.g. ATLAS, SPARK)")
    p_say.add_argument("text", help="Line to display and speak")
    p_say.add_argument("--silent", action="store_true", help="Display in HUD without TTS")
    p_say.set_defaults(func=cmd_say)

    p_note = sub.add_parser("note", help="Append a highlight or recap to the run diary")
    p_note.add_argument("kind", choices=["highlight", "reflection", "summary"])
    p_note.add_argument("text", help="Diary entry text")
    p_note.add_argument("--speaker", default="ATLAS")
    p_note.add_argument("--title", default="")
    p_note.set_defaults(func=cmd_note)

    p_nudge = sub.add_parser("nudge", help="Send a front-priority play_turn nudge to the Companion HUD")
    p_nudge.add_argument("--message", default="", help="Optional short nudge note")
    p_nudge.set_defaults(func=cmd_nudge)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
