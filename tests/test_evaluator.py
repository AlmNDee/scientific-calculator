"""Tests for the Python expression evaluator in calculator.py."""

from __future__ import annotations

import math
import unittest
from concurrent.futures import ThreadPoolExecutor

import calculator
from calculator import CalculatorError, evaluate, format_number


class AngleModeTests(unittest.TestCase):
    """Trig results must respect deg/rad, per call, without leaking state."""

    def setUp(self) -> None:
        self._original_mode = calculator.ANGLE_MODE

    def tearDown(self) -> None:
        calculator.ANGLE_MODE = self._original_mode

    def test_default_mode_is_degrees(self) -> None:
        self.assertAlmostEqual(evaluate("sin(30)"), 0.5)
        self.assertAlmostEqual(evaluate("cos(60)"), 0.5)

    def test_explicit_degree_mode(self) -> None:
        self.assertAlmostEqual(evaluate("sin(30)", angle="deg"), 0.5)
        self.assertAlmostEqual(evaluate("tan(45)", angle="deg"), 1.0)

    def test_explicit_radian_mode(self) -> None:
        self.assertAlmostEqual(evaluate("sin(30)", angle="rad"), math.sin(30))
        self.assertAlmostEqual(evaluate("cos(0)", angle="rad"), 1.0)
        self.assertAlmostEqual(evaluate("sin(pi / 2)", angle="rad"), 1.0)

    def test_inverse_functions_follow_mode(self) -> None:
        self.assertAlmostEqual(evaluate("asin(0.5)", angle="deg"), 30.0)
        self.assertAlmostEqual(evaluate("acos(0.5)", angle="deg"), 60.0)
        self.assertAlmostEqual(evaluate("atan(1)", angle="deg"), 45.0)
        self.assertAlmostEqual(evaluate("asin(0.5)", angle="rad"), math.pi / 6)
        self.assertAlmostEqual(evaluate("atan(1)", angle="rad"), math.pi / 4)

    def test_global_mode_is_used_when_angle_is_omitted(self) -> None:
        calculator.ANGLE_MODE = "rad"
        self.assertAlmostEqual(evaluate("sin(pi / 2)"), 1.0)
        calculator.ANGLE_MODE = "deg"
        self.assertAlmostEqual(evaluate("sin(90)"), 1.0)

    def test_invalid_angle_argument_falls_back_to_global_mode(self) -> None:
        calculator.ANGLE_MODE = "deg"
        self.assertAlmostEqual(evaluate("sin(30)", angle="grad"), 0.5)

    def test_per_call_mode_does_not_leak(self) -> None:
        self.assertAlmostEqual(evaluate("sin(30)", angle="rad"), math.sin(30))
        # A later default call must still be degrees.
        self.assertAlmostEqual(evaluate("sin(30)"), 0.5)

    def test_concurrent_calls_keep_their_own_mode(self) -> None:
        def work(index: int) -> float:
            angle = "deg" if index % 2 == 0 else "rad"
            return evaluate("sin(30)", angle=angle)

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(work, range(80)))

        for index, value in enumerate(results):
            if index % 2 == 0:
                self.assertAlmostEqual(value, 0.5)
            else:
                self.assertAlmostEqual(value, math.sin(30))


class ArithmeticTests(unittest.TestCase):
    def test_precedence_and_parentheses(self) -> None:
        self.assertEqual(evaluate("2 + 3 * 4"), 14)
        self.assertEqual(evaluate("(2 + 3) * 4"), 20)
        self.assertEqual(evaluate("2^3^2"), 512)  # right associative
        self.assertAlmostEqual(evaluate("2^3 + 1"), 9)

    def test_basic_operators(self) -> None:
        self.assertEqual(evaluate("10 / 4"), 2.5)
        self.assertEqual(evaluate("10 // 3"), 3)
        self.assertEqual(evaluate("10 % 3"), 1)
        self.assertEqual(evaluate("-5 + 2"), -3)
        self.assertEqual(evaluate("+7"), 7)
        self.assertAlmostEqual(evaluate("2^-1"), 0.5)

    def test_unicode_operators(self) -> None:
        self.assertEqual(evaluate("6×7"), 42)
        self.assertEqual(evaluate("9÷3"), 3)

    def test_whitespace_is_ignored(self) -> None:
        self.assertEqual(evaluate("  2 + 2  "), 4)

    def test_constants(self) -> None:
        self.assertAlmostEqual(evaluate("pi"), math.pi)
        self.assertAlmostEqual(evaluate("e"), math.e)
        self.assertAlmostEqual(evaluate("tau"), math.tau)

    def test_functions(self) -> None:
        cases = {
            "sqrt(9)": 3.0,
            "cbrt(27)": 3.0,
            "cbrt(-8)": -2.0,
            "abs(-3)": 3,
            "floor(2.9)": 2,
            "ceil(2.1)": 3,
            "round(2.6)": 3,
            "log(1000)": 3.0,
            "log2(8)": 3.0,
            "exp(0)": 1.0,
            "fact(5)": 120,
            "factorial(0)": 1,
            "deg(pi)": 180.0,
            "rad(180)": math.pi,
        }
        for expression, expected in cases.items():
            with self.subTest(expression=expression):
                self.assertAlmostEqual(evaluate(expression), expected)

    def test_ln_of_e(self) -> None:
        self.assertAlmostEqual(evaluate("ln(e)"), 1.0)

    def test_variables(self) -> None:
        self.assertEqual(evaluate("ans + 1", {"ans": 41}), 42)
        self.assertEqual(evaluate("m * 2", {"m": 5}), 10)
        self.assertEqual(evaluate("ans", {"ans": 12.5}), 12.5)

    def test_unknown_variable_is_an_error(self) -> None:
        with self.assertRaisesRegex(CalculatorError, "unknown name 'ans'"):
            evaluate("ans + 1")


class ErrorTests(unittest.TestCase):
    def assert_error(self, expression: str, fragment: str) -> None:
        with self.assertRaises(CalculatorError) as raised:
            evaluate(expression)
        self.assertIn(fragment, str(raised.exception))

    def test_empty_input(self) -> None:
        self.assert_error("", "empty expression")
        self.assert_error("   ", "empty expression")

    def test_syntax_errors(self) -> None:
        self.assert_error("2+", "syntax error")
        self.assert_error("2 2", "syntax error")
        self.assert_error("(1 + 2", "syntax error")

    def test_unknown_names_and_functions(self) -> None:
        self.assert_error("x", "unknown name")
        self.assert_error("foo(1)", "unknown function")
        self.assert_error("__import__('os')", "unknown function")

    def test_bad_function_calls(self) -> None:
        self.assert_error("sin()", "exactly one argument")
        self.assert_error("sin(1, 2)", "exactly one argument")
        self.assert_error("sin(x=1)", "keyword arguments")

    def test_division_by_zero(self) -> None:
        self.assert_error("1/0", "division by zero")
        self.assert_error("5%0", "division by zero")

    def test_math_errors(self) -> None:
        self.assert_error("sqrt(-1)", "math error")
        self.assert_error("log(0)", "math error")
        self.assert_error("fact(-2)", "negative numbers")
        self.assert_error("fact(2.5)", "whole number")
        self.assert_error("10.0**400", "number too large")
        self.assert_error("exp(10000)", "math error")

    def test_unsafe_or_non_numeric_syntax_is_rejected(self) -> None:
        for expression in (
            "'hello'",
            "[1, 2]",
            "True",
            "1 < 2",
            "1 if 1 else 2",
            "(1).real",
            "lambda: 1",
        ):
            with self.subTest(expression=expression):
                with self.assertRaises(CalculatorError):
                    evaluate(expression)


class FormatNumberTests(unittest.TestCase):
    def test_integers_have_no_decimal_point(self) -> None:
        self.assertEqual(format_number(5), "5")
        self.assertEqual(format_number(5.0), "5")
        self.assertEqual(format_number(-0.0), "0")

    def test_float_noise_is_trimmed(self) -> None:
        self.assertEqual(format_number(0.1 + 0.2), "0.3")
        self.assertEqual(format_number(1 / 3), "0.333333333333")
        self.assertEqual(format_number(math.pi), "3.14159265359")

    def test_special_values(self) -> None:
        self.assertEqual(format_number(float("nan")), "nan")
        self.assertEqual(format_number(float("inf")), "inf")
        self.assertEqual(format_number(float("-inf")), "-inf")

    def test_large_numbers(self) -> None:
        self.assertEqual(format_number(10**15), "1000000000000000")
        self.assertEqual(format_number(1e16), "1e+16")


if __name__ == "__main__":
    unittest.main()
