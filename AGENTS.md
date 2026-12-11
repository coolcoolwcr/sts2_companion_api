# AGENTS.md — AI Agent Setup & Co-op Playbook

This repository is designed to be **installed, configured, verified, and played by AI Agents** (Claude Code, Cursor, Gemini CLI, Codex, OpenClaw, etc.) with minimal human friction.

## 1. Non-Interactive Setup Flow (Run When User Asks to Install/Configure)

Execute these steps in order without prompting the user unnecessarily:

1. **Create a virtual environment & install dependencies**
   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\pip install -r requirements.txt
   # macOS / Linux:
   .venv/bin/pip install -r requirements.txt
   ```
2. **Initialize `.env` and `personas.yaml` from templates**
   ```bash
   python sts2_doctor.py --init-files --json
   ```
3. **Configure LLM / TTS non-interactively** (ask the user only for their API key / preferred provider if not already provided):
   ```bash
   # OpenAI-compatible example (OpenAI / DeepSeek / OpenRouter / Ollama):
   python sts2_doctor.py --provider openai --base-url "https://api.deepseek.com/v1" --model "deepseek-chat" --api-key "<KEY>" --tts edge --mode mp --json

   # Native Google Gemini API example:
   python sts2_doctor.py --provider gemini --model "gemini-2.5-flash" --api-key "<KEY>" --tts edge --mode mp --json

   # Local Ollama (zero API cost):
   python sts2_doctor.py --provider openai --base-url "http://127.0.0.1:11434/v1" --model "qwen2.5:14b" --api-key "ollama" --tts edge --mode mp --json
   ```
4. **Customize Personas (Optional)**
   - Edit `personas.yaml` to set the user's preferred character names, speaking style, language, colors, and Edge-TTS voices.
5. **Run Diagnostics & Launch HUD**
   ```bash
   python sts2_doctor.py --json
   ```
   - Verify `dependencies` are all `true`.
   - Start the floating HUD in the background: `python main.py` (or `Start-Companion.bat` on Windows).
   - If `sts2mcp_reachable` is `false`, remind the user to launch **Slay the Spire 2** with the **STS2MCP** mod enabled (`http://127.0.0.1:15526`).

## 2. Two Operating Modes

### Mode A — Built-in API Autopilot (Recommended for Continuous Hands-Free Play)
- Launch `python main.py`.
- Click **▶ 启动伴航 (API)** in the floating HUD (or POST `http://127.0.0.1:15527/autopilot/toggle`).
- Open **📊 API Log** in the HUD to monitor latency, token counts, and raw LLM JSON outputs.

### Mode B — Direct Agent / MCP-CLI Co-op (You Play Directly!)
If the user asks **you** (the coding Agent) to play Slay the Spire 2 with them directly:
- Leave API Autopilot paused in the HUD (`python main.py` still provides the floating voice overlay + TTS on `localhost:15527`).
- Use `sts2_cli.py` to read state, act, speak, and log run diary notes:
  ```bash
  # 1. Read live game state (--mp for multiplayer co-op, omit for singleplayer)
  python sts2_cli.py state --mp

  # 2. Play cards / end turn + send a voice banter line to the HUD
  python sts2_cli.py act '[{"action":"play_card","card_index":2,"target":"ENEMY_0"},{"action":"end_turn"}]' --mp --delay 0.7 --say-speaker ATLAS --say-text "Focus left target, I'll block this turn!"

  # 3. Send standalone HUD voice banter
  python sts2_cli.py say SPARK "Nice lethal!"

  # 4. Log a memorable highlight or run recap to logs/diary_run_*.md
  python sts2_cli.py note highlight "One-turn boss kill!" --speaker ATLAS --title "Act 3 Boss"

  # 5. Note: `sts2_cli.py state` and `act` automatically piggyback `/api/peek_nudge`
  #    and print `=== ⚡ URGENT USER NUDGE / CHAT ===` whenever the player clicks ⚡ 催一下 or chats mid-turn!
  ```

## 3. Architecture Map (For Agents Extending the Repo)
- `core/sts2_client.py`: STS2MCP (`:15526`) HTTP client with SP↔MP auto-fallback, action normalization (including `discard_potion` & v0.111.1+ ally targeting), and local cerebellum map auto-follow (`try_local_auto_follow_map`).
- `core/llm_provider.py`: OpenAI-compatible + native Google GenAI structured JSON decision engine.
- `core/autopilot.py`: Background polling & execution loop + independent 0.35s `map_follow_loop` + HUD chat/nudge handler.
- `core/state.py`: Thread-safe `PriorityEventQueue` (front-insertion dedup, 5s / post-`end_turn` 1.5s TTL pruning, `pop_urgent`) and API telemetry ring buffer.
- `core/hud.py`: Tkinter topmost overlay (`F9` Windows clickthrough, Autopilot toggle, `⚡ 催一下` nudge, `地图秒跟` toggle, API Log & Token monitor, Settings modal).
- `core/tts/`: Pluggable TTS architecture (`base.py` -> `edge_provider.py` default, `openai_provider.py`, `http_provider.py`).
- `core/bridge.py`: Local HTTP bridge (`:15527`) exposing `/health`, `/notify`, `/nudge`, `/api/peek_nudge`, `/state`, `/api/logs`, `/autopilot/toggle`, `/map_follow/toggle`.
- `docs/STS2_MCP_v01111_PATCH.md`: Upstream `Gennadiyev/STS2MCP` v0.111.1+ multiplayer patch notes & diff (prebuilt `STS2_MCP.dll` available in GitHub Releases).
