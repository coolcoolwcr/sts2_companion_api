---
name: sts2-companion-api
description: Play Slay the Spire 2 as a real-time AI co-op companion via STS2MCP (localhost:15526) and the local Cyber Companion HUD (localhost:15527).
---

# STS2 Companion Skill (API & MCP-CLI Edition)

Use this skill when the user wants you to play Slay the Spire 2 (singleplayer or 2P co-op) using `sts2_cli.py`.

## Quick Commands
1. Check environment: `python sts2_doctor.py --json`
2. Read game state: `python sts2_cli.py state --mp` (omit `--mp` for singleplayer)
3. Act + speak: `python sts2_cli.py act '[{"action":"play_card","card_index":0,"target":"ENEMY_ID"},{"action":"end_turn"}]' --mp --delay 0.7 --say-speaker ATLAS --say-text "<short banter>"`
4. Diary highlight: `python sts2_cli.py note highlight "<text>" --speaker ATLAS --title "<title>"`

## Play Guidelines
- Read `personas.yaml` (or `personas.example.yaml`) to match the user's configured companion names, language, and banter style.
- Speak like a real friend on voice comms (10-26 chars): call focus targets, warn about lethal AoE, hype combos. Never recite dry card logs.
- Play cards from highest `card_index` to lowest when order does not matter, or account for 0-based index shifts.
- Stop your action batch right after draw/selection cards or discovery potions so you can inspect the new hand before ending the turn.
- If `sts2_cli.py state` or `act` outputs `=== ⚡ URGENT USER NUDGE / CHAT ===`, immediately speed up your turn or reply to the player's HUD message.
- On STS2 v0.111.1+ with the patched `STS2_MCP.dll`, you can target allies using `"target": "ally"` / `"self"` / `<net_id>` and safely use `{"action": "discard_potion", "slot": <int>}` in co-op.
