"""Configuration and customizable persona loader (.env + personas.yaml)."""
import os
from pathlib import Path
from typing import Any, Dict, List

try:
    import yaml
except ImportError:
    yaml = None

ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT_DIR / ".env"
PERSONAS_PATH = ROOT_DIR / "personas.yaml"
PERSONAS_EXAMPLE_PATH = ROOT_DIR / "personas.example.yaml"

DEFAULT_PERSONAS: Dict[str, Any] = {
    "player_title": "Player",
    "language": "zh-CN",
    "banter_style": (
        "Talk like a real friend on voice comms: short punchy callouts (10-26 chars), "
        "focus-target pings, danger warnings, light teasing, and combo hype. "
        "Never recite dry play-by-play card logs."
    ),
    "characters": [
        {
            "id": "ATLAS",
            "display_name": "ATLAS",
            "color": "#58a6ff",
            "role": "Calm tactical co-op partner who spots lethal lines, danger turns, and combo setups.",
            "edge_voice": "zh-CN-YunxiNeural",
            "edge_rate": "+6%",
            "openai_voice": "onyx",
        },
        {
            "id": "SPARK",
            "display_name": "SPARK",
            "color": "#ff7b72",
            "role": "Energetic, witty co-op teammate who hypes big plays, jokes about RNG, and cheers on clutch saves.",
            "edge_voice": "zh-CN-XiaoyiNeural",
            "edge_rate": "+8%",
            "openai_voice": "nova",
        },
    ],
}


def load_env(path: Path = ENV_PATH) -> Dict[str, str]:
    """Parse key=value pairs from .env without requiring python-dotenv."""
    parsed: Dict[str, str] = {}
    if path.exists():
        for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            val = v.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
                val = val[1:-1]
            parsed[k.strip()] = val
    return parsed


def get_env(key: str, default: str = "") -> str:
    """Return config value from .env (hot-reloaded) falling back to os.environ."""
    env_map = load_env()
    if key in env_map and env_map[key] != "":
        return env_map[key]
    return os.environ.get(key, default)


def save_env_updates(updates: Dict[str, str], path: Path = ENV_PATH) -> None:
    """Non-destructively update or append keys in .env."""
    existing_lines: List[str] = []
    if path.exists():
        existing_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    elif (ROOT_DIR / ".env.example").exists():
        existing_lines = (ROOT_DIR / ".env.example").read_text(encoding="utf-8", errors="replace").splitlines()

    remaining = dict(updates)
    new_lines: List[str] = []
    for line in existing_lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            k = stripped.split("=", 1)[0].strip()
            if k in remaining:
                new_lines.append(f"{k}={remaining.pop(k)}")
                continue
        new_lines.append(line)

    for k, v in remaining.items():
        new_lines.append(f"{k}={v}")

    path.write_text("\n".join(new_lines).rstrip() + "\n", encoding="utf-8")


def load_personas() -> Dict[str, Any]:
    """Load personas from personas.yaml -> personas.example.yaml -> defaults."""
    target = PERSONAS_PATH if PERSONAS_PATH.exists() else PERSONAS_EXAMPLE_PATH
    if yaml is not None and target.exists():
        try:
            data = yaml.safe_load(target.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("characters"):
                merged = dict(DEFAULT_PERSONAS)
                merged.update(data)
                return merged
        except Exception:
            pass
    return dict(DEFAULT_PERSONAS)


def get_character_map(personas: Dict[str, Any] | None = None) -> Dict[str, Dict[str, Any]]:
    data = personas or load_personas()
    out: Dict[str, Dict[str, Any]] = {}
    for ch in data.get("characters", []):
        cid = str(ch.get("id") or ch.get("display_name") or "COMPANION").upper()
        out[cid] = ch
    return out
