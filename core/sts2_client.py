"""Clean HTTP client for STS2MCP (default http://127.0.0.1:15526) with SP<->MP fallback."""
import json
import re
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Tuple

from core.config import get_env

_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

ACTION_ALIASES = {
    "play": "play_card",
    "end": "end_turn",
    "pass": "end_turn",
    "potion": "use_potion",
    "discard": "discard_potion",
    "drop_potion": "discard_potion",
    "skip": "skip_card_reward",
    "skip_card": "skip_card_reward",
    "choose_card": "select_card_reward",
    "pick_card": "select_card_reward",
    "map": "choose_map_node",
    "rest": "choose_rest_option",
    "event": "choose_event_option",
    "reward": "claim_reward",
}


def sts2_base_url() -> str:
    return get_env("STS2_MCP_URL", "http://127.0.0.1:15526").rstrip("/")


def http_json(url: str, method: str = "GET", body: Any = None, timeout: float = 10.0) -> Tuple[int, str]:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with _NO_PROXY_OPENER.open(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="replace")
    except Exception as e:
        return 0, str(e)


def strip_glossary(text: str) -> str:
    if "## Keyword Glossary" in text:
        return text.split("## Keyword Glossary", 1)[0].strip()
    return text.strip()


def _is_not_mp(txt: str) -> bool:
    low = (txt or "").lower()
    return ("not in a multiplayer run" in low) or ("use /api/v1/singleplayer" in low)


def _is_in_mp(txt: str) -> bool:
    low = (txt or "").lower()
    return ("multiplayer run is active" in low) or ("use /api/v1/multiplayer" in low)


def check_health(timeout: float = 2.5) -> Tuple[bool, str]:
    code, txt = http_json(f"{sts2_base_url()}/api/v1/singleplayer?format=markdown", timeout=timeout)
    if code in (200, 400, 404, 409):
        return True, f"HTTP {code}"
    return False, txt or f"HTTP {code}"


def get_state(mp: bool = True, fmt: str = "markdown", timeout: float = 6.0) -> Tuple[int, str, bool]:
    """Fetch current STS2 game state with automatic SP<->MP fallback.

    Returns (http_code, text, effective_is_mp).
    """
    base = sts2_base_url()
    ep1 = "/api/v1/multiplayer" if mp else "/api/v1/singleplayer"
    ep2 = "/api/v1/singleplayer" if mp else "/api/v1/multiplayer"
    effective_mp = mp

    code, txt = http_json(f"{base}{ep1}?format={fmt}", timeout=timeout)
    if mp and _is_not_mp(txt):
        code, txt = http_json(f"{base}{ep2}?format={fmt}", timeout=timeout)
        effective_mp = False
    elif (not mp) and _is_in_mp(txt):
        code, txt = http_json(f"{base}{ep2}?format={fmt}", timeout=timeout)
        effective_mp = True

    if code == 200 and fmt == "markdown":
        txt = strip_glossary(txt)
    return code, txt, effective_mp


def normalize_action(raw: Any) -> Dict[str, Any]:
    """Normalize common LLM action field variations to STS2MCP schema."""
    if isinstance(raw, str):
        act: Dict[str, Any] = {"action": raw}
    elif isinstance(raw, dict):
        act = dict(raw)
    else:
        raise ValueError(f"Unsupported action payload type: {type(raw).__name__}")

    name = str(act.get("action") or "").strip().lower()
    name = ACTION_ALIASES.get(name, name)
    act["action"] = name

    if "target" in act and (act["target"] is None or str(act["target"]).strip() == ""):
        act.pop("target", None)

    if name in ("use_potion", "discard_potion"):
        if "potion_index" in act and "slot" not in act:
            act["slot"] = act.pop("potion_index")
        elif "index" in act and "slot" not in act:
            act["slot"] = act.pop("index")
    elif name == "select_card_reward":
        if "index" in act and "card_index" not in act:
            act["card_index"] = act.pop("index")
    elif name == "claim_reward":
        if "reward_index" in act and "index" not in act:
            act["index"] = act.pop("reward_index")
    elif name == "choose_map_node":
        if "node_index" in act and "index" not in act:
            act["index"] = act.pop("node_index")
    elif name == "play_card":
        if "index" in act and "card_index" not in act:
            act["card_index"] = act.pop("index")

    for int_field in ("card_index", "slot", "index"):
        if int_field in act and isinstance(act[int_field], str) and act[int_field].strip().isdigit():
            act[int_field] = int(act[int_field].strip())

    return act


def post_action(action: Dict[str, Any], mp: bool = True, timeout: float = 10.0) -> Tuple[int, str]:
    base = sts2_base_url()
    body = normalize_action(action)
    ep1 = "/api/v1/multiplayer" if mp else "/api/v1/singleplayer"
    ep2 = "/api/v1/singleplayer" if mp else "/api/v1/multiplayer"
    code, txt = http_json(f"{base}{ep1}", method="POST", body=body, timeout=timeout)
    if (mp and _is_not_mp(txt)) or ((not mp) and _is_in_mp(txt)):
        code, txt = http_json(f"{base}{ep2}", method="POST", body=body, timeout=timeout)
    return code, txt


def execute_actions(
    actions: List[Dict[str, Any]],
    mp: bool = True,
    delay: float = 0.7,
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    for idx, raw in enumerate(actions):
        norm = normalize_action(raw)
        code, txt = post_action(norm, mp=mp)
        results.append({"step": idx + 1, "action": norm, "status_code": code, "response": txt})
        if idx < len(actions) - 1 and delay > 0:
            time.sleep(delay)
    return results


def parse_state_signature(state_md: str, is_mp: bool = True) -> str:
    """Build a compact signature so the autopilot knows when a new actionable state arrives."""
    if not state_md:
        return ""
    mode = "MP" if is_mp else "SP"
    m_screen = re.search(r"#+\s+(?:Multiplayer\s+)?Game State:\s*(\S+)", state_md)
    screen = m_screen.group(1).strip().lower() if m_screen else "unknown"
    m_floor = re.search(r"Floor\s+(\d+)", state_md)
    floor = m_floor.group(1) if m_floor else "0"
    m_round = re.search(r"(?:\*\*)?Round\s+(\d+)(?:\*\*)?", state_md)
    rnd = m_round.group(1) if m_round else ""
    m_energy = re.search(r"Energy:\s*(\d+/\d+)", state_md)
    energy = m_energy.group(1) if m_energy else ""
    if rnd:
        return f"{mode}:{screen}:F{floor}:R{rnd}:E{energy}"
    return f"{mode}:{screen}:F{floor}:{len(state_md)}"


def is_actionable_state(state_md: str) -> bool:
    """Return True when the local player can take an action (avoid spamming during animations/waiting)."""
    if not state_md:
        return False
    low = state_md.lower()
    if "not in an active run" in low or "waiting for other players" in low:
        return False
    if "combat ended. waiting for rewards" in low:
        return False
    if "turn: enemy" in low or "play phase: false" in low:
        return False
    if "(you): *ready*" in low or "(you) [ready]" in low:
        return False
    if "**you** [ready]" in low or "**(you)** [ready]" in low:
        return False
    return True


def parse_teammate_map_vote(state_md: str) -> Tuple[int | None, str]:
    """Extract (option_index, coord) when a teammate has voted on the MP map and local player has not."""
    if not state_md or not state_md.startswith("# Multiplayer Game State: map"):
        return None, ""
    if "(YOU): voted for" in state_md or "All players have voted!" in state_md:
        return None, ""
    m_votes = re.search(r"## Map Votes([\s\S]*)", state_md)
    if not m_votes:
        return None, ""
    m_coord = re.search(r"voted for[^\n]*\((\d+,\s*\d+)\)", m_votes.group(1))
    if not m_coord:
        return None, ""
    coord = m_coord.group(1)
    m_opt = re.search(r"-\s*\[(\d+)\][^\n]*" + re.escape(coord), state_md)
    if not m_opt:
        return None, ""
    return int(m_opt.group(1)), coord


def try_local_auto_follow_map(
    state_md: str,
    last_follow: List[Any],
    debounce_sec: float = 1.5,
) -> Tuple[bool, str]:
    """Local cerebellum map auto-follow: votes immediately for teammate's chosen map node with debounce."""
    idx, coord = parse_teammate_map_vote(state_md)
    if idx is None or not coord:
        return False, ""
    now_t = time.time()
    if last_follow[0] == coord and (now_t - float(last_follow[1])) < debounce_sec:
        return False, ""
    code, _txt = post_action({"action": "choose_map_node", "index": idx}, mp=True, timeout=2.5)
    if code == 200:
        last_follow[0] = coord
        last_follow[1] = time.time()
        return True, coord
    return False, ""
