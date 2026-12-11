# Changelog

## [v0.2.0] - 2026-12-11

### Added
- **Independent Cerebellum Map Auto-Follow (0.35s + 1.5s Debounce)** (`core/sts2_client.py`, `core/autopilot.py`, `core/state.py`, `core/hud.py`, `main.py`):
  - Dedicated background `map_follow_loop()` polls MP map state every `0.35s` independently of LLM API calls (`0 tokens`, instant teammate vote follow even while the LLM is thinking or right after claiming rewards).
  - Added `LAST_MAP_FOLLOW` `1.5s` same-coordinate debounce lock and HUD **地图秒跟** toggle (`POST /map_follow/toggle`).
- **Priority Nudge (`⚡ 催一下`) + TTL Pruning + Mid-turn Piggyback** (`core/state.py`, `core/bridge.py`, `core/hud.py`, `core/autopilot.py`, `sts2_cli.py`):
  - Added `PriorityEventQueue` supporting front-insertion (`put_front`) with `play_turn` deduplication and automatic TTL pruning (`5.0s` normal, `1.5s` after `end_turn` to prevent stale nudges from firing on the next turn).
  - Added `POST /nudge` and `GET /api/peek_nudge` on the local HTTP bridge (`:15527`), HUD **⚡ 催一下** button, and `sts2_cli.py nudge`.
  - `sts2_cli.py state` and `sts2_cli.py act` now non-blockingly piggyback `GET /api/peek_nudge` and print `=== ⚡ URGENT USER NUDGE / CHAT ===` so external Agents receive mid-turn nudges and chat messages immediately.
- **STS2 v0.111.1+ Co-op Actions & Public `STS2_MCP.dll` Patch** (`core/sts2_client.py`, `core/llm_provider.py`, `docs/STS2_MCP_v01111_PATCH.md`):
  - Added `discard_potion` normalization & prompt schema (safe in multiplayer with the patched `STS2_MCP.dll`) plus ally targeting (`"self"`, `"ally"`, `"teammate"`, NetId) for `AnyAlly` / `AnyPlayer` buff cards and potions.
  - Published standalone `STS2_MCP.dll` (Release build, 0 Warnings / 0 Errors) and full unified diff patch on GitHub Releases for all Slay the Spire 2 v0.111.1+ players.
- Documented local **Breeze-TTS-2** alongside Kokoro / IndexTTS / GPT-SoVITS / Fish Speech for `TTS_PROVIDER=http`.

## [v0.1.0] - 2026-12-09
- Initial public release of STS2 Cyber Companion (API & MCP Edition) with floating HUD, OpenAI/Gemini/Ollama backends, pluggable TTS (Edge/OpenAI/HTTP), `sts2_doctor.py --json`, `sts2_cli.py`, and local HTTP bridge.
