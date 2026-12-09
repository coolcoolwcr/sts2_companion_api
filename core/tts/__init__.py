"""Pluggable TTS router, worker thread, and cross-platform audio playback."""
import ctypes
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Dict

from core import config, state
from core.tts.base import TTSProvider
from core.tts.edge_provider import EdgeTTSProvider
from core.tts.http_provider import LocalHTTPTTSProvider
from core.tts.openai_provider import OpenAITTSProvider

_PROVIDERS: Dict[str, TTSProvider] = {}


def get_provider(name: str | None = None) -> TTSProvider:
    key = (name or config.get_env("TTS_PROVIDER", "edge")).strip().lower()
    if key not in _PROVIDERS:
        if key == "openai":
            _PROVIDERS[key] = OpenAITTSProvider()
        elif key in ("http", "local"):
            _PROVIDERS[key] = LocalHTTPTTSProvider()
        else:
            _PROVIDERS["edge"] = EdgeTTSProvider()
            key = "edge"
    return _PROVIDERS[key]


def clean_for_speech(text: str) -> str:
    s = re.sub(r"```.*?```", "", text or "", flags=re.S)
    s = re.sub(r"[*_`#>~|\[\]]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def play_audio_file(path: Path) -> bool:
    """Play MP3/WAV cleanly on Windows (winmm MCI), macOS (afplay), or Linux (ffplay/mpg123)."""
    if not path.exists():
        return False
    if sys.platform == "win32":
        return _play_winmm(str(path))
    if sys.platform == "darwin" and shutil.which("afplay"):
        return subprocess.run(["afplay", str(path)], check=False).returncode == 0
    for player in ("ffplay", "mpg123", "aplay"):
        if shutil.which(player):
            args = [player, "-nodisp", "-autoexit", "-loglevel", "quiet", str(path)] if player == "ffplay" else [player, str(path)]
            return subprocess.run(args, check=False).returncode == 0
    return False


def _play_winmm(filepath: str) -> bool:
    alias = f"sts2tts_{int(time.time() * 1000) % 100000}"
    try:
        winmm = ctypes.windll.winmm
        buf = ctypes.create_unicode_buffer(256)
        err = winmm.mciSendStringW(f'open "{filepath}" type mpegvideo alias {alias}', buf, 255, 0)
        if err != 0:
            err = winmm.mciSendStringW(f'open "{filepath}" alias {alias}', buf, 255, 0)
        if err != 0:
            return False
        winmm.mciSendStringW(f"play {alias} wait", buf, 255, 0)
        winmm.mciSendStringW(f"close {alias}", buf, 255, 0)
        return True
    except Exception:
        try:
            ctypes.windll.winmm.mciSendStringW(f"close {alias}", None, 0, 0)
        except Exception:
            pass
        return False


def speak_once(speaker: str, text: str) -> bool:
    cleaned = clean_for_speech(text)
    if not cleaned:
        return False
    provider = get_provider()
    if not provider.is_available() and provider.name != "edge":
        provider = get_provider("edge")
    if not provider.is_available():
        return False

    chars = config.get_character_map()
    persona = chars.get(speaker.upper()) or (next(iter(chars.values())) if chars else {})
    tmp_path = None
    try:
        fd, raw = tempfile.mkstemp(prefix="sts2_tts_", suffix=provider.file_ext)
        os.close(fd)
        tmp_path = Path(raw)
        if provider.synthesize(cleaned, speaker.upper(), persona, tmp_path):
            return play_audio_file(tmp_path)
    except Exception as ex:
        state.record_api_log("tts_error", summary=f"{provider.name}: {ex}", error=str(ex))
    finally:
        if tmp_path and tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass
    return False


def tts_worker_loop() -> None:
    while True:
        speaker, raw_text, _ts = state.TTS_QUEUE.get()
        try:
            speak_once(speaker, raw_text)
        except Exception:
            pass
