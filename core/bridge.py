"""Lightweight local HTTP server (:15527) for external Agents/MCP CLIs and HUD telemetry."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from urllib.parse import parse_qs, urlsplit

from core import state, sts2_client


class CompanionBridgeHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return  # Keep console clean

    def _send_json(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        if not raw.strip():
            return {}
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("JSON body must be an object")
        return data

    def do_GET(self) -> None:
        parsed = urlsplit(self.path)
        route = parsed.path.rstrip("/") or "/"
        qs = parse_qs(parsed.query)

        if route == "/health":
            self._send_json(200, {"ok": True, **state.get_status_snapshot()})
        elif route == "/api/peek_nudge":
            try:
                ttl = max(0.5, min(30.0, float(qs.get("ttl", ["5.0"])[0])))
            except ValueError:
                ttl = 5.0
            urgent = state.EVENT_QUEUE.pop_urgent(nudge_ttl=ttl)
            self._send_json(200, {"ok": True, "has_urgent": bool(urgent), "events": urgent})
        elif route == "/api/logs":
            try:
                limit = max(1, min(200, int(qs.get("limit", ["50"])[0])))
            except ValueError:
                limit = 50
            self._send_json(200, {"ok": True, "logs": state.get_api_logs(limit), "stats": state.get_status_snapshot()})
        elif route == "/state":
            mode = qs.get("mode", [""])[0].lower()
            prefer_mp = (mode != "sp") and ("sp" not in parsed.query.lower())
            code, txt, is_mp = sts2_client.get_state(mp=prefer_mp)
            self._send_json(200, {"ok": code == 200, "http_code": code, "is_mp": is_mp, "state": txt})
        else:
            self._send_json(404, {"ok": False, "error": "Not found"})

    def do_POST(self) -> None:
        route = urlsplit(self.path).path.rstrip("/") or "/"
        try:
            body = self._read_json()
        except Exception as ex:
            self._send_json(400, {"ok": False, "error": f"Invalid JSON: {ex}"})
            return

        if route == "/notify":
            speaker = str(body.get("speaker") or "ATLAS").upper()
            text = str(body.get("text") or "").strip()
            speak = bool(body.get("speak", True))
            if not text:
                self._send_json(400, {"ok": False, "error": "Missing text"})
                return
            state.push_message(speaker, text, speak=speak)
            self._send_json(200, {"ok": True})
        elif route == "/nudge":
            msg = str(body.get("message") or "").strip()
            state.push_nudge(msg)
            self._send_json(200, {"ok": True, "queued": "play_turn"})
        elif route == "/autopilot/toggle":
            enabled = body.get("enabled")
            if enabled is None:
                enabled = not state.is_autopilot_enabled()
            state.set_autopilot(bool(enabled))
            self._send_json(200, {"ok": True, "autopilot_enabled": state.is_autopilot_enabled()})
        elif route == "/map_follow/toggle":
            enabled = body.get("enabled")
            if enabled is None:
                enabled = not state.is_map_follow_enabled()
            state.set_map_follow(bool(enabled))
            self._send_json(200, {"ok": True, "map_auto_follow_enabled": state.is_map_follow_enabled()})
        else:
            self._send_json(404, {"ok": False, "error": "Not found"})


def create_server(port: int = 15527) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", port), CompanionBridgeHandler)
    server.daemon_threads = True
    return server


def start_server(port: int = 15527) -> None:
    server = create_server(port)
    server.serve_forever()
