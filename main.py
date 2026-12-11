#!/usr/bin/env python3
"""STS2 Cyber Companion (API & MCP Edition) — Desktop HUD + Local Bridge + API Autopilot."""
import argparse
import os
import sys
import threading
import tkinter as tk

if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from core import autopilot, bridge, config, hud, state, tts


def main() -> None:
    parser = argparse.ArgumentParser(description="STS2 Cyber Companion (API & MCP Edition)")
    parser.add_argument("--autopilot", action="store_true", help="Start with API Autopilot enabled immediately")
    parser.add_argument("--port", type=int, default=int(config.get_env("HUD_BRIDGE_PORT", "15527")))
    args = parser.parse_args()

    if args.autopilot:
        state.set_autopilot(True)

    threading.Thread(target=bridge.start_server, kwargs={"port": args.port}, daemon=True).start()
    threading.Thread(target=tts.tts_worker_loop, daemon=True).start()
    threading.Thread(target=autopilot.map_follow_loop, daemon=True).start()
    threading.Thread(target=autopilot.autopilot_loop, daemon=True).start()

    root = tk.Tk()
    hud.CompanionHUD(root)
    root.mainloop()


if __name__ == "__main__":
    main()
