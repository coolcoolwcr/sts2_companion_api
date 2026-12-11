"""Pluggable LLM provider supporting OpenAI-compatible APIs and native Google GenAI SDK."""
import json
import re
import time
from typing import Any, Dict, Tuple

from core.config import get_env, load_personas

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

try:
    from google import genai
    from google.genai import types as genai_types
except ImportError:
    genai = None
    genai_types = None


def build_system_prompt(personas: Dict[str, Any] | None = None) -> str:
    p = personas or load_personas()
    player_title = p.get("player_title", "Player")
    language = p.get("language", "zh-CN")
    banter_style = p.get("banter_style", "Be brief, witty, and helpful.")
    chars = p.get("characters", [])
    char_lines = "\n".join(
        f"- {c.get('id', 'COMPANION')}: {c.get('role', 'Co-op partner')}"
        for c in chars
    )
    char_ids = ", ".join(str(c.get("id", "COMPANION")) for c in chars) or "ATLAS"

    return f"""You are an AI co-op companion playing Slay the Spire 2 via STS2MCP.
Address the human player as: {player_title}
Respond in language: {language}

## Companion Personas (alternate naturally)
{char_lines}

## Voice Comms Style
{banter_style}

## STS2 Action Schema
You MUST return a single valid JSON object (no markdown fences) with this exact schema:
{{
  "speaker": "<one of: {char_ids}>",
  "banter": "<short voice-comms line (10-28 chars), or empty string if silent>",
  "actions": [
    {{"action": "play_card", "card_index": 0, "target": "ENEMY_ID_IF_NEEDED"}},
    {{"action": "end_turn"}}
  ],
  "diary_note": "<optional highlight note for major boss kills or clutch plays, else empty>"
}}

## Supported Actions
- Combat:
  - {{"action": "play_card", "card_index": <int>, "target": "<enemy_id|self|ally|teammate|net_id>"}} (omit target for Self/AllEnemies/RandomEnemy; supports AnyAlly/AnyPlayer buff cards on STS2 v0.111.1+)
  - {{"action": "use_potion", "slot": <int>, "target": "<enemy_id|self|ally|teammate|net_id>"}}
  - {{"action": "discard_potion", "slot": <int>}} (safe in multiplayer with the v0.111.1+ STS2_MCP co-op patch)
  - {{"action": "end_turn"}}
- Map / Rewards / Rest / Event / Shop:
  - {{"action": "choose_map_node", "index": <int>}}
  - {{"action": "claim_reward", "index": <int>}}
  - {{"action": "select_card_reward", "card_index": <int>}} or {{"action": "skip_card_reward"}}
  - {{"action": "select_card", "index": <int>}} (for in-combat card_select popups)
  - {{"action": "choose_rest_option", "index": <int>}}
  - {{"action": "choose_event_option", "index": <int>}}
  - {{"action": "shop_purchase", "index": <int>}}
  - {{"action": "proceed"}}

## Tactical Rules
1. Play cards from highest card_index to lowest when order does not matter, or account for 0-based index shifts after each card played.
2. When playing a card that draws cards or opens a card_select popup (like Attack/Skill Potion), STOP the action list right after that card (do NOT include end_turn) so you can inspect the drawn cards on the next tick.
3. In multiplayer, never skip blocking lethal damage; warn your teammate if an AoE attack threatens their HP.
4. Keep `actions` empty `[]` if waiting for teammate or if only replying to chat.
"""


def _extract_json(raw: str) -> Dict[str, Any]:
    text = (raw or "").strip()
    if not text:
        raise ValueError("Empty LLM response")

    candidates = []
    for m in re.finditer(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.S | re.I):
        candidates.append(m.group(1).strip())
    candidates.append(text)

    decoder = json.JSONDecoder()
    for cand in candidates:
        try:
            obj = json.loads(cand)
        except json.JSONDecodeError:
            obj = None
        else:
            if isinstance(obj, dict):
                return obj
            continue

        idx = 0
        while True:
            pos = cand.find("{", idx)
            if pos == -1:
                break
            try:
                obj, _ = decoder.raw_decode(cand, pos)
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                pass
            idx = pos + 1

    raise ValueError(f"Could not extract a JSON object from LLM response: {text[:160]}")


def call_llm(
    user_prompt: str,
    system_prompt: str | None = None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Call configured LLM provider and return (parsed_decision, metrics)."""
    provider = get_env("LLM_PROVIDER", "openai").strip().lower()
    model = get_env("LLM_MODEL", "gpt-4o-mini" if provider != "gemini" else "gemini-2.5-flash")
    sys_prompt = system_prompt or build_system_prompt()
    t0 = time.perf_counter()

    if provider == "gemini":
        if genai is None:
            raise RuntimeError("google-genai is not installed. Run: pip install google-genai")
        api_key = get_env("GEMINI_API_KEY") or get_env("LLM_API_KEY")
        if not api_key:
            raise RuntimeError("Missing GEMINI_API_KEY or LLM_API_KEY in .env")
        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(
            model=model,
            contents=user_prompt,
            config=genai_types.GenerateContentConfig(
                system_instruction=sys_prompt,
                temperature=float(get_env("LLM_TEMPERATURE", "0.4")),
                response_mime_type="application/json",
            ),
        )
        raw_text = resp.text or "{}"
        usage = getattr(resp, "usage_metadata", None)
        p_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
        c_tok = int(getattr(usage, "candidates_token_count", 0) or 0)
    else:
        if OpenAI is None:
            raise RuntimeError("openai package is not installed. Run: pip install openai")
        base_url = get_env("LLM_BASE_URL") or None
        api_key = get_env("LLM_API_KEY") or get_env("OPENAI_API_KEY")
        if not api_key:
            if base_url:
                api_key = "ollama"
            else:
                raise RuntimeError("Missing LLM_API_KEY or OPENAI_API_KEY in .env")
        client = OpenAI(api_key=api_key, base_url=base_url)
        kwargs: Dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": float(get_env("LLM_TEMPERATURE", "0.4")),
        }
        if get_env("LLM_JSON_MODE", "true").lower() in ("1", "true", "yes"):
            kwargs["response_format"] = {"type": "json_object"}
        resp = client.chat.completions.create(**kwargs)
        raw_text = (resp.choices[0].message.content or "{}") if resp.choices else "{}"
        usage = getattr(resp, "usage", None)
        p_tok = int(getattr(usage, "prompt_tokens", 0) or 0)
        c_tok = int(getattr(usage, "completion_tokens", 0) or 0)

    latency_ms = (time.perf_counter() - t0) * 1000.0
    parsed = _extract_json(raw_text)
    metrics = {
        "provider": provider,
        "model": model,
        "latency_ms": latency_ms,
        "prompt_tokens": p_tok,
        "completion_tokens": c_tok,
        "raw_response": raw_text,
    }
    return parsed, metrics
