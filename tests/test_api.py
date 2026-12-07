"""Integration tests for server.py, including the /api/calc endpoint.

Each test talks to a real ThreadingHTTPServer on an ephemeral port, so the
routing, request parsing, validation and JSON encoding are exercised end to
end without mocking the handler.
"""

from __future__ import annotations

import http.client
import json
import math
import threading
import unittest
from http.server import ThreadingHTTPServer

import server as web_server

SERVER: ThreadingHTTPServer | None = None
THREAD: threading.Thread | None = None
PORT = 0


class QuietHandler(web_server.CalculatorHandler):
    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        pass


def setUpModule() -> None:
    global SERVER, THREAD, PORT
    SERVER = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
    PORT = SERVER.server_address[1]
    THREAD = threading.Thread(target=SERVER.serve_forever, daemon=True)
    THREAD.start()


def tearDownModule() -> None:
    assert SERVER is not None
    SERVER.shutdown()
    SERVER.server_close()
    if THREAD is not None:
        THREAD.join(timeout=5)


def request(method: str, path: str, body: bytes | None = None,
            headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], bytes]:
    connection = http.client.HTTPConnection("127.0.0.1", PORT, timeout=5)
    try:
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        connection.close()


def post_json(payload: object) -> tuple[int, dict]:
    body = json.dumps(payload).encode("utf-8")
    status, _, data = request(
        "POST", "/api/calc", body, {"Content-Type": "application/json"}
    )
    return status, json.loads(data)


def post_raw(body: bytes) -> tuple[int, dict]:
    status, _, data = request(
        "POST", "/api/calc", body, {"Content-Type": "application/json"}
    )
    try:
        return status, json.loads(data)
    except json.JSONDecodeError:
        return status, {}


class StaticFileTests(unittest.TestCase):
    def test_index_is_served(self) -> None:
        status, headers, body = request("GET", "/")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "text/html; charset=utf-8")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertIn(b"<title>Scientific Calculator</title>", body)

    def test_static_assets_have_correct_types(self) -> None:
        for path, content_type in (
            ("/styles.css", "text/css; charset=utf-8"),
            ("/app.js", "application/javascript; charset=utf-8"),
        ):
            with self.subTest(path=path):
                status, headers, body = request("GET", path)
                self.assertEqual(status, 200)
                self.assertEqual(headers["Content-Type"], content_type)
                self.assertTrue(body)

    def test_health_check(self) -> None:
        status, _, body = request("GET", "/healthz")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"ok")

    def test_unknown_path_is_404(self) -> None:
        status, _, _ = request("GET", "/nope")
        self.assertEqual(status, 404)

    def test_api_only_accepts_post(self) -> None:
        status, _, _ = request("GET", "/api/calc")
        self.assertEqual(status, 404)


class CalculationTests(unittest.TestCase):
    def test_degrees_by_default(self) -> None:
        status, payload = post_json({"expr": "sin(30)"})
        self.assertEqual(status, 200)
        self.assertEqual(payload["ok"], True)
        self.assertEqual(payload["display"], "0.5")
        self.assertAlmostEqual(payload["value"], 0.5)

    def test_explicit_degree_mode(self) -> None:
        status, payload = post_json({"expr": "cos(60)", "mode": "deg"})
        self.assertEqual(status, 200)
        self.assertEqual(payload["display"], "0.5")

    def test_radian_mode(self) -> None:
        status, payload = post_json({"expr": "sin(30)", "mode": "rad"})
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.assertAlmostEqual(payload["value"], math.sin(30))

    def test_unknown_mode_falls_back_to_degrees(self) -> None:
        _, payload = post_json({"expr": "sin(30)", "mode": "grad"})
        self.assertEqual(payload["display"], "0.5")

    def test_uppercase_math_names_are_normalized(self) -> None:
        _, payload = post_json({"expr": "SIN(30)"})
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["display"], "0.5")

    def test_unicode_operators(self) -> None:
        _, payload = post_json({"expr": "6×7"})
        self.assertEqual(payload["display"], "42")
        _, payload = post_json({"expr": "9÷3"})
        self.assertEqual(payload["display"], "3")

    def test_ans_chaining(self) -> None:
        _, payload = post_json({"expr": "ans + 4", "ans": 56})
        self.assertEqual(payload["display"], "60")
        self.assertEqual(payload["value"], 60)

    def test_power_and_constants(self) -> None:
        _, payload = post_json({"expr": "2^10"})
        self.assertEqual(payload["display"], "1024")
        _, payload = post_json({"expr": "2×pi"})
        self.assertAlmostEqual(payload["value"], 2 * math.pi)

    def test_factorial(self) -> None:
        _, payload = post_json({"expr": "fact(5)"})
        self.assertEqual(payload["display"], "120")

    def test_non_numeric_ans_is_treated_as_zero(self) -> None:
        _, payload = post_json({"expr": "ans + 4", "ans": "abc"})
        self.assertEqual(payload["display"], "4")


class ValidationTests(unittest.TestCase):
    def assert_rejected(self, expression: str) -> None:
        status, payload = post_json({"expr": expression})
        self.assertEqual(status, 200)
        self.assertEqual(payload["ok"], False)
        self.assertIn("only numbers", payload["error"])

    def test_stray_letters_are_rejected(self) -> None:
        for expression in (
            "q13",
            "hello",
            "foo(1)",
            "2x",
            "sin(30)abc",
            "system('ls')",
        ):
            with self.subTest(expression=expression):
                self.assert_rejected(expression)

    def test_bang_factorial_is_rejected(self) -> None:
        self.assert_rejected("5!")

    def test_empty_expression_is_a_400(self) -> None:
        for payload in ({}, {"expr": ""}, {"expr": "   "}, {"expr": 123}):
            with self.subTest(payload=payload):
                status, data = post_json(payload)
                self.assertEqual(status, 400)
                self.assertEqual(data["error"], "empty expression")

    def test_expression_length_limit(self) -> None:
        status, data = post_json({"expr": "1+" * 300})
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "expression is too long")

    def test_invalid_json(self) -> None:
        for body in (b"{not json", b"[]", b'"text"'):
            with self.subTest(body=body):
                status, data = post_raw(body)
                self.assertEqual(status, 400)
                self.assertEqual(data["error"], "invalid JSON")

    def test_empty_body(self) -> None:
        status, _, data = request("POST", "/api/calc", b"", {})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(data)["error"], "empty request")

    def test_oversized_body_is_413(self) -> None:
        status, data = post_raw(b"x" * (web_server.MAX_BODY_BYTES + 1))
        self.assertEqual(status, 413)
        self.assertEqual(data["error"], "request too large")

    def test_unknown_post_path_is_404(self) -> None:
        status, _, _ = request("POST", "/nope", b"{}", {})
        self.assertEqual(status, 404)


class MathErrorTests(unittest.TestCase):
    def assert_math_error(self, expression: str, fragment: str) -> None:
        status, payload = post_json({"expr": expression})
        self.assertEqual(status, 200)
        self.assertEqual(payload["ok"], False)
        self.assertIn(fragment, payload["error"])

    def test_division_by_zero(self) -> None:
        self.assert_math_error("1/0", "division by zero")

    def test_syntax_error(self) -> None:
        self.assert_math_error("2+", "syntax error")

    def test_domain_error(self) -> None:
        self.assert_math_error("sqrt(-1)", "math error")

    def test_unknown_function(self) -> None:
        self.assert_math_error("nope(1)", "only numbers")

    def test_keyword_arguments(self) -> None:
        self.assert_math_error("sin(x=1)", "only numbers")


if __name__ == "__main__":
    unittest.main()
