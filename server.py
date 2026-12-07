#!/usr/bin/env python3
"""Web app wrapper around calculator.evaluate().

Run:
    python3 server.py
Then open http://127.0.0.1:8000 (or set PORT).

Endpoints:
    GET  /            the calculator page
    GET  /healthz     health check
    POST /api/calc    {"expr": "...", "ans": 0.0, "mode": "deg"|"rad"}
                      -> {"ok": true, "display": "...", "value": 1.23}
                      or {"ok": false, "error": "..."}
"""

from __future__ import annotations

import json
import math
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import calculator

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"

MAX_BODY_BYTES = 16_384
MAX_EXPRESSION_CHARS = 500
MAX_DISPLAY_CHARS = 2000

# The only names that may contain letters; anything else is rejected.
ALLOWED_WORDS = frozenset(
    {
        "sin", "cos", "tan", "asin", "acos", "atan", "sinh", "cosh", "tanh",
        "sqrt", "cbrt", "ln", "log", "log2", "exp", "abs", "fact", "factorial",
        "floor", "ceil", "round", "deg", "rad", "pi", "e", "tau", "ans", "m",
    }
)
WORD_RE = re.compile(r"[A-Za-z]+")
ALLOWED_TEXT_RE = re.compile(r"[0-9A-Za-z+\-*/%^().\u00d7\u00f7\s]+")


def normalize_expression(expression: str) -> str | None:
    """Reject stray letters and lowercase known math names; None if invalid."""
    if not ALLOWED_TEXT_RE.fullmatch(expression):
        return None
    for word in WORD_RE.findall(expression):
        if word.lower() not in ALLOWED_WORDS:
            return None
    return WORD_RE.sub(lambda match: match.group(0).lower(), expression)

STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
}


def _json_bytes(payload: dict) -> bytes:
    return json.dumps(payload).encode("utf-8")


class CalculatorHandler(BaseHTTPRequestHandler):
    server_version = "ScientificCalculator/1.0"

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: dict) -> None:
        self._send(status, _json_bytes(payload), "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802 (http.server API)
        path = self.path.split("?", 1)[0]
        if path == "/healthz":
            self._send(200, b"ok", "text/plain; charset=utf-8")
            return

        entry = STATIC_FILES.get(path)
        if entry is None:
            self._send(404, b"not found", "text/plain; charset=utf-8")
            return

        filename, content_type = entry
        try:
            body = (WEB_DIR / filename).read_bytes()
        except OSError:
            self._send(
                500,
                f"missing web/{filename}".encode(),
                "text/plain; charset=utf-8",
            )
            return
        self._send(200, body, content_type)

    def do_POST(self) -> None:  # noqa: N802 (http.server API)
        if self.path.split("?", 1)[0] != "/api/calc":
            self._send(404, b"not found", "text/plain; charset=utf-8")
            return

        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            self._send_json(400, {"ok": False, "error": "empty request"})
            return
        if length > MAX_BODY_BYTES:
            self._send_json(413, {"ok": False, "error": "request too large"})
            return

        try:
            payload = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(400, {"ok": False, "error": "invalid JSON"})
            return
        if not isinstance(payload, dict):
            self._send_json(400, {"ok": False, "error": "invalid JSON"})
            return

        expression = payload.get("expr")
        if not isinstance(expression, str) or not expression.strip():
            self._send_json(400, {"ok": False, "error": "empty expression"})
            return
        if len(expression) > MAX_EXPRESSION_CHARS:
            self._send_json(
                400,
                {"ok": False, "error": "expression is too long"},
            )
            return

        normalized = normalize_expression(expression)
        if normalized is None:
            self._send_json(
                200,
                {
                    "ok": False,
                    "error": "only numbers, operators and math names (sin, sqrt, pi…) are allowed",
                },
            )
            return
        expression = normalized

        mode = payload.get("mode")
        if mode not in ("deg", "rad"):
            mode = "deg"

        try:
            ans = float(payload.get("ans", 0.0))
        except (TypeError, ValueError):
            ans = 0.0
        if not math.isfinite(ans):
            ans = 0.0

        try:
            value = calculator.evaluate(expression, {"ans": ans}, angle=mode)
            display = calculator.format_number(value)
        except calculator.CalculatorError as exc:
            self._send_json(200, {"ok": False, "error": str(exc)})
            return
        except Exception:  # keep the server alive on unexpected math/parse issues
            self._send_json(200, {"ok": False, "error": "could not evaluate that"})
            return

        if len(display) > MAX_DISPLAY_CHARS:
            self._send_json(
                200,
                {"ok": False, "error": "result is too large to display"},
            )
            return

        try:
            numeric = float(value)
            finite = math.isfinite(numeric)
        except (OverflowError, TypeError, ValueError):
            numeric, finite = None, False

        self._send_json(
            200,
            {
                "ok": True,
                "display": display,
                "value": numeric if finite else None,
            },
        )

    def log_message(self, fmt: str, *args) -> None:
        print(f"{self.address_string()} - {fmt % args}", file=sys.stderr)


def main() -> int:
    try:
        port = int(os.environ.get("PORT", "8000"))
    except ValueError:
        port = 8000

    server = ThreadingHTTPServer(("0.0.0.0", port), CalculatorHandler)
    print(f"Scientific calculator web app: http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
