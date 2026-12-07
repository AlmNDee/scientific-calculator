"""Conformance tests for the two calculator engines.

``calculator.py`` and ``worker.js`` are independent implementations of the
same expression language.  This suite evaluates one shared list of expressions
in both engines and fails if either the success/error outcome or the displayed
result differs, so the two cannot drift silently.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

import calculator

ROOT = Path(__file__).resolve().parents[1]
NODE_SCRIPT = ROOT / "scripts" / "conformance_worker.mjs"


# (expression, mode, variables, ans).  ``ans`` is shorthand for variables["ans"].
CASES = [
    # Arithmetic and precedence.
    ("1 + 2 * 3", "deg", {}, None),
    ("(1 + 2) * 3", "deg", {}, None),
    ("2 ^ 10", "deg", {}, None),
    ("2 ** 10", "deg", {}, None),
    ("10 // 3", "deg", {}, None),
    ("10 % 3", "deg", {}, None),
    ("-2 + 3 * -4", "deg", {}, None),
    ("1 + 2 + 3", "deg", {}, None),
    # Powers, roots and logarithms.
    ("sqrt(2)", "deg", {}, None),
    ("cbrt(-8)", "deg", {}, None),
    ("2 ^ 0.5", "deg", {}, None),
    ("ln(e)", "deg", {}, None),
    ("log(1000)", "deg", {}, None),
    ("log2(8)", "deg", {}, None),
    ("exp(0)", "deg", {}, None),
    ("abs(-3.5)", "deg", {}, None),
    ("floor(2.9)", "deg", {}, None),
    ("ceil(2.1)", "deg", {}, None),
    ("round(2.5)", "deg", {}, None),
    ("round(3.5)", "deg", {}, None),
    # Factorials.
    ("fact(5)", "deg", {}, None),
    ("factorial(0)", "deg", {}, None),
    ("fact(3.0)", "deg", {}, None),
    # Trigonometry in both angle modes.
    ("sin(30)", "deg", {}, None),
    ("cos(60)", "deg", {}, None),
    ("tan(45)", "deg", {}, None),
    ("asin(0.5)", "deg", {}, None),
    ("acos(0.5)", "deg", {}, None),
    ("atan(1)", "deg", {}, None),
    ("sin(30)", "rad", {}, None),
    ("asin(0.5)", "rad", {}, None),
    ("sinh(1)", "deg", {}, None),
    ("cosh(0)", "deg", {}, None),
    ("tanh(1)", "deg", {}, None),
    # Constants and variables.
    ("pi", "deg", {}, None),
    ("e", "deg", {}, None),
    ("tau", "deg", {}, None),
    ("ans + 1", "deg", {}, 41),
    ("m + 2", "deg", {"m": 7}, None),
    ("deg(rad(pi))", "deg", {}, None),
    # Unicode operators accepted by both.
    ("2 × 3 ÷ 4", "deg", {}, None),
    ("2^3", "deg", {}, None),
    # Large/small values and formatting.
    ("10 ^ 12 + 0.1", "deg", {}, None),
    ("1 / 3", "deg", {}, None),
    ("1 / 7", "deg", {}, None),
    ("1234567890123.4567", "deg", {}, None),
    # Errors that both engines should reject.
    ("", "deg", {}, None),
    ("1 / 0", "deg", {}, None),
    ("sqrt(-1)", "deg", {}, None),
    ("log(0)", "deg", {}, None),
    ("asin(2)", "deg", {}, None),
    ("fact(3.5)", "deg", {}, None),
    ("fact(-1)", "deg", {}, None),
    ("unknown(x)", "deg", {}, None),
    ("1 +", "deg", {}, None),
    ("(1 + 2", "deg", {}, None),
    ("1 + 2)", "deg", {}, None),
]


class TestConformance(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if shutil.which("node") is None:
            raise unittest.SkipTest("node is required for worker.js conformance tests")

    def test_python_and_worker_agree(self) -> None:
        cases = [
            {"expression": expression, "mode": mode, "variables": variables, "ans": ans}
            for expression, mode, variables, ans in CASES
        ]

        completed = subprocess.run(
            ["node", str(NODE_SCRIPT)],
            input=json.dumps(cases),
            text=True,
            capture_output=True,
            check=True,
        )
        worker_results = json.loads(completed.stdout)
        self.assertEqual(len(worker_results), len(cases))

        for (expression, mode, variables, ans), worker in zip(CASES, worker_results):
            with self.subTest(expression=expression, mode=mode):
                py_variables = dict(variables)
                if ans is not None:
                    py_variables["ans"] = ans
                try:
                    value = calculator.evaluate(expression, py_variables, angle=mode)
                    python = {"ok": True, "display": calculator.format_number(value)}
                except calculator.CalculatorError as exc:
                    python = {"ok": False, "error": str(exc)}

                self.assertEqual(
                    python["ok"],
                    worker["ok"],
                    f"outcome differs for {expression!r}: python={python!r}, worker={worker!r}",
                )
                if python["ok"]:
                    self.assertEqual(
                        python["display"],
                        worker["display"],
                        f"display differs for {expression!r}: python={python['display']!r}, worker={worker['display']!r}",
                    )
                else:
                    self.assertEqual(
                        python["error"],
                        worker["error"],
                        f"error message differs for {expression!r}: python={python['error']!r}, worker={worker['error']!r}",
                    )


if __name__ == "__main__":
    unittest.main()
