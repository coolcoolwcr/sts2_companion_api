"""Thread-safe runtime state, priority event queue, UI/TTS queues, and API telemetry ring buffer."""
from collections import deque
import queue
import threading
import time
from typing import Any, Deque, Dict, List


class PriorityEventQueue:
    """Thread-safe deque-backed queue supporting front-insertion, dedup, TTL pruning, and urgent peeking."""

    def __init__(self) -> None:
        self._dq: Deque[Dict[str, Any]] = deque()
        self._cond = threading.Condition()

    def put(self, item: Dict[str, Any]) -> None:
        ev = dict(item)
        ev.setdefault("_enq_ts", time.time())
        with self._cond:
            self._dq.append(ev)
            self._cond.notify()

    def put_front(self, item: Dict[str, Any], dedup_type: str | None = None) -> None:
        ev = dict(item)
        ev.setdefault("_enq_ts", time.time())
        with self._cond:
            if dedup_type:
                self._dq = deque(
                    e for e in self._dq
                    if not (isinstance(e, dict) and e.get("type") == dedup_type)
                )
            urgent: List[Dict[str, Any]] = []
            rest: List[Dict[str, Any]] = []
            for e in self._dq:
                if isinstance(e, dict) and e.get("type") in ("play_turn", "chat"):
                    urgent.append(e)
                else:
                    rest.append(e)
            urgent.append(ev)
            self._dq = deque(urgent + rest)
            self._cond.notify()

    def prune_stale(self, auto_ttl: float = 2.0, nudge_ttl: float = 5.0, after_end_turn: bool = False) -> None:
        now_t = time.time()
        with self._cond:
            kept: Deque[Dict[str, Any]] = deque()
            for ev in self._dq:
                if not isinstance(ev, dict):
                    kept.append(ev)
                    continue
                etype = ev.get("type")
                age = now_t - float(ev.get("_enq_ts", now_t))
                if etype == "auto_coop" and age >= auto_ttl:
                    continue
                if etype == "play_turn":
                    max_age = 1.5 if after_end_turn else nudge_ttl
                    if age >= max_age:
                        continue
                kept.append(ev)
            self._dq = kept

    def pop_urgent(self, nudge_ttl: float = 5.0) -> List[Dict[str, Any]]:
        """Non-blocking extraction of pending play_turn / chat events for mid-turn piggyback."""
        now_t = time.time()
        urgent: List[Dict[str, Any]] = []
        with self._cond:
            kept: Deque[Dict[str, Any]] = deque()
            for ev in self._dq:
                if isinstance(ev, dict) and ev.get("type") in ("play_turn", "chat"):
                    age = now_t - float(ev.get("_enq_ts", now_t))
                    if ev.get("type") == "play_turn" and age >= nudge_ttl:
                        continue
                    ev_copy = dict(ev)
                    ev_copy.pop("_enq_ts", None)
                    urgent.append(ev_copy)
                else:
                    kept.append(ev)
            self._dq = kept
        return urgent

    def get_nowait(self) -> Dict[str, Any]:
        with self._cond:
            if not self._dq:
                raise queue.Empty
            return self._dq.popleft()

    def get(self, timeout: float | None = None) -> Dict[str, Any]:
        with self._cond:
            if not self._dq:
                self._cond.wait(timeout=timeout)
            if not self._dq:
                raise queue.Empty
            return self._dq.popleft()


UI_EVENTS: "queue.Queue[tuple]" = queue.Queue()
TTS_QUEUE: "queue.Queue[tuple]" = queue.Queue()
CHAT_QUEUE: "queue.Queue[str]" = queue.Queue()
EVENT_QUEUE = PriorityEventQueue()

STATE_LOCK = threading.Lock()
AUTOPILOT_ENABLED = False
MAP_AUTO_FOLLOW_ENABLED = True
AUTOPILOT_STATUS = "IDLE"  # IDLE | RUNNING | THINKING | WAITING | ERROR
LAST_STATE_SIG = ""
LAST_ERROR = ""
LAST_MAP_FOLLOW: List[Any] = ["", 0.0]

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


def set_map_follow(enabled: bool) -> None:
    global MAP_AUTO_FOLLOW_ENABLED
    with STATE_LOCK:
        MAP_AUTO_FOLLOW_ENABLED = bool(enabled)
    UI_EVENTS.put(("status",))


def is_map_follow_enabled() -> bool:
    with STATE_LOCK:
        return MAP_AUTO_FOLLOW_ENABLED


def push_chat(message: str) -> None:
    EVENT_QUEUE.put_front({"type": "chat", "message": message, "_enq_ts": time.time()})


def push_nudge(message: str = "") -> None:
    EVENT_QUEUE.put_front(
        {"type": "play_turn", "message": message, "_enq_ts": time.time()},
        dedup_type="play_turn",
    )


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
            "map_auto_follow_enabled": MAP_AUTO_FOLLOW_ENABLED,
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
