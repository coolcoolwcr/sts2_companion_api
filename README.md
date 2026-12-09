# ⚡ STS2 Cyber Companion (API & MCP Edition)

> **一个有灵魂、会开麦吐槽、支持双人联机（Co-op）的《杀戮尖塔 2》赛博伴侣。**
> A floating, voice-enabled AI co-op companion HUD for **Slay the Spire 2** powered by **STS2MCP**, supporting any **OpenAI-compatible / Gemini / Ollama API** as well as direct **AI Agent / MCP-CLI** control.

---

## 🤖 AI Agent 一键安装（推荐 / Agent-First Setup）

不想手动建虚拟环境、改 `.env`、调配置？直接把下面这句话发给你的 **Claude Code / Cursor / Gemini CLI / Codex / OpenClaw**：

```text
请克隆 https://github.com/coolcoolwcr/sts2_companion_api，阅读根目录的 AGENTS.md，帮我自动创建虚拟环境、安装依赖、初始化 .env 和 personas.yaml，并运行 python sts2_doctor.py --json 检查环境。然后问我 API Key 和想用的伴侣人设，帮我配好并启动赛博小窗！
```

*(English)*
```text
Clone https://github.com/coolcoolwcr/sts2_companion_api, read AGENTS.md, set up the Python venv and dependencies, initialize .env and personas.yaml, and run `python sts2_doctor.py --json`. Then ask me for my API key and preferred companion personas, configure them, and launch the HUD.
```

---

## ✨ 核心特性 / Features

- **🎮 赛博悬浮小窗 HUD**：置顶半透明暗黑风格小窗，支持 Windows **`F9` 一键鼠标穿透**（划过不遮挡操作），自带实时对话输入框与语音开关。
- **🧠 双模式驱动**：
  - **模式 A（内置 API 自动伴航）**：点小窗 **▶ 启动伴航 (API)** 即可全自动接管（支持双排 2P 与单排），一条配置兼容 **OpenAI / Gemini / DeepSeek / OpenRouter / 本地 Ollama**。
  - **模式 B（外部 Agent / MCP-CLI 亲自下场）**：内置 `sts2_cli.py` + `AGENTS.md` + `skills/sts2-companion/SKILL.md`，让你的 Claude Code / Cursor / Gemini CLI / OpenClaw 直接接管打牌并驱动小窗语音。
- **📊 实时 API Log & Token 监控**：点击小窗 **📊 API Log** 查看每次决策耗时、Prompt/Completion Token 消耗、原始 JSON 决策与报错。
- **🔊 开箱即用语音 + 可插拔 TTS 接口**：默认内置免显卡的微软 **Edge-TTS**，同时抽离 `core/tts/base.py` 标准接口，可一键切换 **OpenAI TTS** 或接入本地 **Kokoro / IndexTTS / GPT-SoVITS / Fish Speech** HTTP 服务。
- **🎭 完全自定义人设**：通过 `personas.yaml` 自由定义你的双人或单人伴侣名字、性格、气泡颜色与音色（默认自带示例人设 `ATLAS` & `SPARK`，随时替换成你喜欢的角色）。
- **📓 自动战局日记**：高光配合与 Boss 战绩自动记录在 `logs/diary_run_*.md`。

---

## 🚀 手动快速上手 / Manual Quick Start

### 前置条件 / Prerequisites
1. Python 3.10+
2. 安装并启用 **Slay the Spire 2** 的 **STS2MCP** Mod（默认监听 `http://127.0.0.1:15526`）。

### 安装与启动
```bash
# 1. 克隆仓库并安装依赖
git clone https://github.com/coolcoolwcr/sts2_companion_api.git
cd sts2_companion_api
python -m venv .venv
.venv\Scripts\activate      # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# 2. 初始化配置文件 (.env 和 personas.yaml)
python sts2_doctor.py --init-files

# 3. 写入你的 API Key（也可以启动后在 HUD 右上角 ⚙ 设置里填）
python sts2_doctor.py --provider openai --model gpt-4o-mini --api-key "YOUR_KEY"

# 4. 运行自检并启动赛博小窗
python sts2_doctor.py
python main.py
```

Windows 用户也可以直接双击 **`Start-Companion.bat`** 启动。

---

## 🔌 自定义 TTS 语音接口 / Custom TTS Providers

默认使用免费的微软 **Edge-TTS**（`TTS_PROVIDER=edge`）。如需更换其他语音引擎：
- **OpenAI TTS**：在 `.env` 设置 `TTS_PROVIDER=openai`。
- **本地 TTS 微服务（Kokoro / IndexTTS / Fish Speech 等）**：设置 `TTS_PROVIDER=http` 与 `TTS_HTTP_URL=http://127.0.0.1:15529/tts`。
- **自己写插件**：继承 `core/tts/base.py` 中的 `TTSProvider` 即可在 20 行代码内接入任意语音引擎。

---

## 📁 目录结构 / Project Layout

```text
sts2_companion_api/
├── AGENTS.md                 # AI Agent 通用安装与伴航指令
├── CLAUDE.md                 # Claude Code 入口指针
├── README.md                 # 项目说明（置顶 AI 一键安装提示词）
├── main.py                   # 赛博伴侣 HUD + API 伴航 + 本地桥接入口
├── sts2_cli.py               # 供外部 Agent / MCP 调用的轻量 CLI
├── sts2_doctor.py            # 非交互式环境诊断与配置工具（支持 --json）
├── personas.example.yaml     # 可自定义人设模板
├── .env.example              # 环境变量配置模板
├── core/
│   ├── sts2_client.py        # STS2MCP (:15526) 客户端与动作标准化
│   ├── llm_provider.py       # OpenAI 兼容 + Google GenAI 双后端
│   ├── autopilot.py          # API 自动伴航主循环与聊天响应
│   ├── hud.py                # 赛博伴侣悬浮小窗 + API Log 面板 + 设置弹窗
│   ├── bridge.py             # 本地 HTTP 桥接 (:15527)
│   └── tts/                  # 可插拔 TTS（edge / openai / http）
└── skills/sts2-companion/    # 标准 Agent Skill 文件
```

## 📄 License
MIT License
