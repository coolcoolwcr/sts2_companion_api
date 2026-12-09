"""Abstract base class for pluggable TTS providers."""
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Dict, Any


class TTSProvider(ABC):
    """Implement this interface to add any custom TTS engine (Kokoro, IndexTTS, ElevenLabs, etc.)."""

    name: str = "base"
    file_ext: str = ".mp3"

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if dependencies and configuration for this provider are ready."""

    @abstractmethod
    def synthesize(self, text: str, speaker: str, persona: Dict[str, Any], out_path: Path) -> bool:
        """Synthesize `text` to `out_path`. Return True on success."""
