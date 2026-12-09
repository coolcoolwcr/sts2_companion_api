"""Thread-safe runtime state, UI/TTS queues, and API telemetry ring buffer."""
from collections import deque
import queue
import threading
import time
from typing import Any, Deque, Dict, List

UI_EVENTS: "queue.Queue[tuple]" = queue.Queue()
TTS_QUEUE: "queue.Queue[tuple]" = queue.Queue()
CHAT_QUEUE: "queue.Queue[str]" = queue.Queue()

STATE_LOCK = threading.Lock()
AUTOPILOT_ENABLED = False
AUTOPILOT_STATUS = "IDLE"  # IDLE | RUNNING | THINKING | WAITING | ERROR
LAST_STATE_SIG = ""
LAST_ERROR = ""

TOKEN_STATS: Dict[str, int] = {
    "requests": 0,
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "total_tokens": 0,
    "errors": 0,
}

API_LOGS: Deque[Dict[str, Any]] = deque(maxlen=200)


def set_autopilot(enabled: bool) -> None:
    global AUTOPILOT_ENABLED, AUTOPILOT_STATUS
    with STATE_LOCK:
        AUTOPILOT_ENABLED = bool(enabled)
        if not AUTOPILOT_ENABLED:
            AUTOPILOT_STATUS = "IDLE"
        elif AUTOPILOT_STATUS == "IDLE":
            AUTOPILOT_STATUS = "RUNNING"
    UI_EVENTS.put(("status",))


def is_autopilot_enabled() -> bool:
    with STATE_LOCK:
        return AUTOPILOT_ENABLED


def set_status(status: str, error: str = "") -> None:
    global AUTOPILOT_STATUS, LAST_ERROR
    with STATE_LOCK:
        AUTOPILOT_STATUS = status
        if error:
            LAST_ERROR = error
        elif status in ("RUNNING", "THINKING", "IDLE"):
            LAST_ERROR = ""
    UI_EVENTS.put(("status",))


def set_last_sig(sig: str) -> None:
    global LAST_STATE_SIG
    with STATE_LOCK:
        LAST_STATE_SIG = sig
    UI_EVENTS.put(("status",))


def get_status_snapshot() -> Dict[str, Any]:
    with STATE_LOCK:
        return {
            "autopilot_enabled": AUTOPILOT_ENABLED,
            "status": AUTOPILOT_STATUS,
            "last_sig": LAST_STATE_SIG,
            "last_error": LAST_ERROR,
            "tokens": dict(TOKEN_STATS),
        }


def record_api_log(
    event: str,
    model: str = "",
    latency_ms: float = 0.0,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    summary: str = "",
    raw_response: str = "",
    error: str = "",
) -> None:
    entry = {
        "ts": time.strftime("%H:%M:%S"),
        "event": event,
        "model": model,
        "latency_ms": round(latency_ms, 1),
        "prompt_tokens": int(prompt_tokens or 0),
        "completion_tokens": int(completion_tokens or 0),
        "summary": summary,
        "raw_response": raw_response[:2000],
        "error": error,
    }
    with STATE_LOCK:
        API_LOGS.append(entry)
        if event == "llm_call":
            TOKEN_STATS["requests"] += 1
            TOKEN_STATS["prompt_tokens"] += entry["prompt_tokens"]
            TOKEN_STATS["completion_tokens"] += entry["completion_tokens"]
            TOKEN_STATS["total_tokens"] += entry["prompt_tokens"] + entry["completion_tokens"]
        if error:
            TOKEN_STATS["errors"] += 1
    UI_EVENTS.put(("api_log", entry))


def get_api_logs(limit: int = 50) -> List[Dict[str, Any]]:
    with STATE_LOCK:
        items = list(API_LOGS)
    return items[-limit:]


def push_message(speaker: str, text: str, speak: bool = True) -> None:
    UI_EVENTS.put(("msg", speaker.upper(), text, bool(speak)))
