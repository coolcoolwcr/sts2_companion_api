"""Optional OpenAI-compatible /audio/speech TTS provider."""
from pathlib import Path
from typing import Any, Dict

from core.config import get_env
from core.tts.base import TTSProvider

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None


class OpenAITTSProvider(TTSProvider):
    name = "openai"
    file_ext = ".mp3"

    def is_available(self) -> bool:
        key = get_env("TTS_OPENAI_API_KEY") or get_env("LLM_API_KEY") or get_env("OPENAI_API_KEY")
        return OpenAI is not None and bool(key)

    def synthesize(self, text: str, speaker: str, persona: Dict[str, Any], out_path: Path) -> bool:
        if OpenAI is None:
            return False
        key = get_env("TTS_OPENAI_API_KEY") or get_env("LLM_API_KEY") or get_env("OPENAI_API_KEY")
        base_url = get_env("TTS_OPENAI_BASE_URL") or get_env("LLM_BASE_URL") or None
        model = get_env("TTS_OPENAI_MODEL", "tts-1")
        voice = str(persona.get("openai_voice") or "alloy")
        client = OpenAI(api_key=key, base_url=base_url)
        with client.audio.speech.with_streaming_response.create(
            model=model,
            voice=voice,
            input=text,
        ) as resp:
            resp.stream_to_file(str(out_path))
        return out_path.exists() and out_path.stat().st_size > 200
