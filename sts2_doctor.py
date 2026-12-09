#!/usr/bin/env python3
"""Non-interactive environment diagnostics & configuration helper built for AI Agents."""
import argparse
import importlib
import json
import shutil
import sys
import urllib.request

from core import config, sts2_client

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

_NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _check_pkg(mod: str) -> bool:
    try:
        importlib.import_module(mod)
        return True
    except Exception:
        return False


def _check_hud(port: int) -> bool:
    try:
        with _NO_PROXY.open(f"http://127.0.0.1:{port}/health", timeout=1.5) as r:
            return r.status == 200
    except Exception:
        return False


def run_diagnostics() -> dict:
    port = int(config.get_env("HUD_BRIDGE_PORT", "15527"))
    sts2_ok, sts2_msg = sts2_client.check_health(timeout=2.0)
    hud_ok = _check_hud(port)
    provider = config.get_env("LLM_PROVIDER", "openai").strip().lower()
    base_url = config.get_env("LLM_BASE_URL", "")
    if provider == "gemini":
        api_key_set = bool(config.get_env("GEMINI_API_KEY") or config.get_env("LLM_API_KEY"))
    else:
        api_key_set = bool(
            config.get_env("LLM_API_KEY")
            or config.get_env("OPENAI_API_KEY")
            or ("11434" in base_url)
        )

    deps = {
        "edge_tts": _check_pkg("edge_tts"),
        "yaml": _check_pkg("yaml"),
        "openai": _check_pkg("openai"),
        "google_genai": _check_pkg("google.genai"),
        "tkinter": _check_pkg("tkinter"),
    }
    llm_dep_ok = deps["google_genai"] if provider == "gemini" else deps["openai"]

    report = {
        "ok": deps["edge_tts"] and deps["yaml"] and deps["tkinter"] and llm_dep_ok,
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "env_file_exists": config.ENV_PATH.exists(),
        "personas_file_exists": config.PERSONAS_PATH.exists(),
        "dependencies": deps,
        "config": {
            "llm_provider": provider,
            "llm_model": config.get_env("LLM_MODEL", "gpt-4o-mini"),
            "llm_base_url": base_url,
            "api_key_configured": api_key_set,
            "tts_provider": config.get_env("TTS_PROVIDER", "edge"),
            "sts2_mode": config.get_env("STS2_MODE", "mp"),
            "sts2_mcp_url": sts2_client.sts2_base_url(),
            "hud_bridge_port": port,
        },
        "services": {
            "sts2mcp_reachable": sts2_ok,
            "sts2mcp_detail": sts2_msg,
            "hud_bridge_reachable": hud_ok,
        },
        "next_steps": [],
    }

    if not deps["edge_tts"] or not deps["yaml"] or not llm_dep_ok:
        report["next_steps"].append("Run: pip install -r requirements.txt")
    if not deps["tkinter"]:
        report["next_steps"].append("Install tkinter for the floating HUD (macOS: brew install python-tk; Linux: sudo apt install python3-tk)")
    if not config.ENV_PATH.exists():
        report["next_steps"].append("Run: python sts2_doctor.py --init-files")
    if not api_key_set:
        report["next_steps"].append("Set LLM_API_KEY (or GEMINI_API_KEY) in .env via: python sts2_doctor.py --provider openai --model gpt-4o-mini --api-key YOUR_KEY")
    if not sts2_ok:
        report["next_steps"].append("Launch Slay the Spire 2 with the STS2MCP mod enabled (localhost:15526)")
    if not hud_ok:
        report["next_steps"].append("Launch the Companion HUD: python main.py")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="STS2 Companion Agent-Friendly Doctor & Config Helper")
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON")
    parser.add_argument("--init-files", action="store_true", help="Create .env and personas.yaml from examples if missing")
    parser.add_argument("--provider", help="Set LLM_PROVIDER (openai | gemini)")
    parser.add_argument("--base-url", help="Set LLM_BASE_URL (e.g. https://api.deepseek.com/v1 or http://localhost:11434/v1)")
    parser.add_argument("--model", help="Set LLM_MODEL (e.g. gpt-4o-mini, gemini-2.5-flash, deepseek-chat)")
    parser.add_argument("--api-key", help="Set LLM_API_KEY")
    parser.add_argument("--tts", help="Set TTS_PROVIDER (edge | openai | http)")
    parser.add_argument("--mode", choices=["mp", "sp"], help="Set STS2_MODE (mp | sp)")
    args = parser.parse_args()

    if args.init_files:
        if not config.ENV_PATH.exists() and (config.ROOT_DIR / ".env.example").exists():
            shutil.copyfile(config.ROOT_DIR / ".env.example", config.ENV_PATH)
        if not config.PERSONAS_PATH.exists() and config.PERSONAS_EXAMPLE_PATH.exists():
            shutil.copyfile(config.PERSONAS_EXAMPLE_PATH, config.PERSONAS_PATH)

    updates = {}
    if args.provider:
        updates["LLM_PROVIDER"] = args.provider
    if args.base_url is not None:
        updates["LLM_BASE_URL"] = args.base_url
    if args.model:
        updates["LLM_MODEL"] = args.model
    if args.api_key:
        updates["LLM_API_KEY"] = args.api_key
    if args.tts:
        updates["TTS_PROVIDER"] = args.tts
    if args.mode:
        updates["STS2_MODE"] = args.mode
    if updates:
        config.save_env_updates(updates)

    report = run_diagnostics()
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"STS2 Companion Doctor — Python {report['python']} ({report['platform']})")
        print(f"  Dependencies: {report['dependencies']}")
        print(f"  LLM Config:   provider={report['config']['llm_provider']} model={report['config']['llm_model']} key_set={report['config']['api_key_configured']}")
        print(f"  TTS Provider: {report['config']['tts_provider']}")
        print(f"  STS2MCP:      {'OK' if report['services']['sts2mcp_reachable'] else 'OFFLINE'} ({report['services']['sts2mcp_detail']})")
        print(f"  HUD Bridge:   {'OK' if report['services']['hud_bridge_reachable'] else 'OFFLINE'}")
        if report["next_steps"]:
            print("  Next Steps:")
            for s in report["next_steps"]:
                print(f"    - {s}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
