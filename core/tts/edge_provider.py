"""Default Microsoft Edge-TTS provider (zero GPU, works out of the box)."""
import asyncio
from pathlib import Path
from typing import Any, Dict

from core.tts.base import TTSProvider

try:
    import edge_tts
except ImportError:
    edge_tts = None


class EdgeTTSProvider(TTSProvider):
    name = "edge"
    file_ext = ".mp3"

    def is_available(self) -> bool:
        return edge_tts is not None

    def synthesize(self, text: str, speaker: str, persona: Dict[str, Any], out_path: Path) -> bool:
        if edge_tts is None:
            return False
        voice = str(persona.get("edge_voice") or "zh-CN-YunxiNeural")
        rate = str(persona.get("edge_rate") or "+6%")

        async def _run() -> None:
            comm = edge_tts.Communicate(text, voice=voice, rate=rate)
            await comm.save(str(out_path))

        asyncio.run(_run())
        return out_path.exists() and out_path.stat().st_size > 200
