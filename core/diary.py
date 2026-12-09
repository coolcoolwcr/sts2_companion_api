"""Markdown run diary logger for memorable highlights and run recaps."""
from datetime import datetime
from pathlib import Path
from typing import Optional

from core.config import ROOT_DIR

LOGS_DIR = ROOT_DIR / "logs"
_ACTIVE_DIARY: Optional[Path] = None


def get_diary_path() -> Path:
    global _ACTIVE_DIARY
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    if _ACTIVE_DIARY is None:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        _ACTIVE_DIARY = LOGS_DIR / f"diary_run_{stamp}.md"
        if not _ACTIVE_DIARY.exists():
            _ACTIVE_DIARY.write_text(
                f"# Slay the Spire 2 Run Diary ({datetime.now().strftime('%Y-%m-%d %H:%M')})\n\n",
                encoding="utf-8",
            )
    return _ACTIVE_DIARY


def append_note(kind: str, text: str, speaker: str = "COMPANION", title: str = "") -> Path:
    path = get_diary_path()
    ts = datetime.now().strftime("%H:%M:%S")
    heading = f"## [{ts}] {kind.upper()}" + (f" — {title}" if title else "")
    block = f"{heading}\n**{speaker.upper()}**: {text.strip()}\n\n"
    with path.open("a", encoding="utf-8") as f:
        f.write(block)
    return path
