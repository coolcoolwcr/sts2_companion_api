"""Optional generic local HTTP TTS microservice provider (Kokoro / IndexTTS / Fish / GPT-SoVITS)."""
import json
from pathlib import Path
from typing import Any, Dict
import urllib.request

from core.config import get_env
from core.tts.base import TTSProvider

_NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class LocalHTTPTTSProvider(TTSProvider):
    """POSTs {"text", "speaker", "output_path"} to TTS_HTTP_URL (default http://127.0.0.1:15529/tts)."""

    name = "http"
    file_ext = ".wav"

    def _endpoint(self) -> str:
        return get_env("TTS_HTTP_URL", "http://127.0.0.1:15529/tts").strip()

    def is_available(self) -> bool:
        return bool(self._endpoint())

    def synthesize(self, text: str, speaker: str, persona: Dict[str, Any], out_path: Path) -> bool:
        url = self._endpoint()
        payload = json.dumps(
            {
                "text": text,
                "speaker": speaker,
                "voice": persona.get("custom_voice", speaker),
                "output_path": str(out_path),
            },
            ensure_ascii=False,
        ).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with _NO_PROXY.open(req, timeout=25) as resp:
            ctype = resp.headers.get("Content-Type", "")
            raw = resp.read()
            if "audio/" in ctype or "octet-stream" in ctype:
                out_path.write_bytes(raw)
        return out_path.exists() and out_path.stat().st_size > 200
