#!/usr/bin/env python3
"""Scientific calculator.

Usage:
    python calculator.py                 # interactive CLI mode
    python calculator.py "sin(30)+2^3"   # evaluate one expression and exit
    python calculator.py --gui           # open the tkinter window
"""

from __future__ import annotations

import ast
import math
import operator
import sys
import threading
from typing import Callable

# ---------------------------------------------------------------------------
# Angle handling: trig functions respect the current mode (degrees by default,
# like most pocket scientific calculators).
# ---------------------------------------------------------------------------
ANGLE_MODE = "deg"

# Per-thread override so one request (e.g. the web app) can pick its own mode
# without disturbing the CLI/GUI. Falls back to the module-level ANGLE_MODE.
_angle_state = threading.local()


def _current_angle() -> str:
    return getattr(_angle_state, "mode", ANGLE_MODE)


def _to_radians(x: float) -> float:
    return math.radians(x) if _current_angle() == "deg" else x


def _from_radians(x: float) -> float:
    return math.degrees(x) if _current_angle() == "deg" else x


def _factorial(x):
    if isinstance(x, float):
        if not x.is_integer():
            raise ValueError("factorial() needs a whole number")
        x = int(x)
    if x < 0:
        raise ValueError("factorial() is undefined for negative numbers")
    return math.factorial(int(x))


def _cuberoot(x: float) -> float:
    return math.copysign(abs(x) ** (1 / 3), x)


# name -> (callable, takes_angle)
FUNCTIONS: dict[str, Callable[[float], float]] = {
    "sin": lambda x: math.sin(_to_radians(x)),
    "cos": lambda x: math.cos(_to_radians(x)),
    "tan": lambda x: math.tan(_to_radians(x)),
    "asin": lambda x: _from_radians(math.asin(x)),
    "acos": lambda x: _from_radians(math.acos(x)),
    "atan": lambda x: _from_radians(math.atan(x)),
    "sinh": math.sinh,
    "cosh": math.cosh,
    "tanh": math.tanh,
    "sqrt": math.sqrt,
    "cbrt": _cuberoot,
    "ln": math.log,
    "log": math.log10,
    "log2": math.log2,
    "exp": math.exp,
    "abs": abs,
    "fact": _factorial,
    "factorial": _factorial,
    "floor": math.floor,
    "ceil": math.ceil,
    "round": round,
    "deg": math.degrees,
    "rad": math.radians,
}

CONSTANTS = {"pi": math.pi, "e": math.e, "tau": math.tau}

BINARY_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

UNARY_OPERATORS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


class CalculatorError(Exception):
    """Raised for invalid input or math errors, with a friendly message."""


def _eval_node(node: ast.AST, variables: dict[str, float]) -> float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, variables)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise CalculatorError("only numbers are allowed")
        return node.value
    if isinstance(node, ast.Name):
        if node.id in variables:
            return variables[node.id]
        if node.id in CONSTANTS:
            return CONSTANTS[node.id]
        raise CalculatorError(f"unknown name '{node.id}'")
    if isinstance(node, ast.BinOp):
        op = BINARY_OPERATORS.get(type(node.op))
        if op is None:
            raise CalculatorError("that operator is not supported")
        left = _eval_node(node.left, variables)
        right = _eval_node(node.right, variables)
        try:
            return op(left, right)
        except ZeroDivisionError:
            raise CalculatorError("division by zero") from None
        except OverflowError:
            raise CalculatorError("number too large") from None
    if isinstance(node, ast.UnaryOp):
        op = UNARY_OPERATORS.get(type(node.op))
        if op is None:
            raise CalculatorError("that operator is not supported")
        return op(_eval_node(node.operand, variables))
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in FUNCTIONS:
            raise CalculatorError("unknown function")
        if node.keywords:
            raise CalculatorError("keyword arguments are not supported")
        args = [_eval_node(arg, variables) for arg in node.args]
        if len(args) != 1:
            raise CalculatorError(f"{node.func.id}() takes exactly one argument")
        try:
            return FUNCTIONS[node.func.id](args[0])
        except (ValueError, OverflowError) as exc:
            raise CalculatorError(f"math error: {exc}") from None
    raise CalculatorError("invalid expression")


def evaluate(
    expression: str,
    variables: dict[str, float] | None = None,
    angle: str | None = None,
) -> float:
    """Evaluate a calculator expression and return a number.

    angle may be "deg" or "rad" to use that unit for this call only
    (thread-safe); when omitted the current global ANGLE_MODE applies.
    """
    variables = variables or {}
    _angle_state.mode = angle if angle in ("deg", "rad") else ANGLE_MODE
    text = expression.strip()
    if not text:
        raise CalculatorError("empty expression")
    # Allow the familiar '^' power operator and unicode multiplication signs.
    text = text.replace("^", "**").replace("×", "*").replace("÷", "/")
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError:
        raise CalculatorError("syntax error") from None
    return _eval_node(tree, variables)


def format_number(value: float) -> str:
    """Show whole numbers without a trailing .0 and avoid float noise."""
    if isinstance(value, int):
        return str(value)
    if math.isnan(value):
        return "nan"
    if math.isinf(value):
        return "inf" if value > 0 else "-inf"
    if value.is_integer() and abs(value) < 1e16:
        return str(int(value))
    rounded = round(value, 12)
    if rounded.is_integer() and abs(rounded) < 1e16:
        return str(int(rounded))
    return f"{rounded:.12g}"


HELP_TEXT = """\
Commands:
  help              show this help
  mode deg|rad      set the angle unit for sin/cos/tan and inverses
  ans               recall the last result
  m+ / m-           add the last result to / subtract it from memory
  mr                recall memory      mc  clear memory
  clear             reset ans and memory
  exit / quit       leave

Start with --gui to open the windowed calculator instead.

Functions: sin cos tan asin acos atan sinh cosh tanh
           sqrt cbrt ln log log2 exp abs fact floor ceil round deg rad
Constants: pi e tau
Operators: + - * / // % ^ ( )   e.g. 2^10, sqrt(2), log(1000), 5! -> fact(5)
"""


def run_interactive() -> None:
    global ANGLE_MODE
    variables: dict[str, float] = {}
    memory = 0.0

    print("Scientific calculator — type 'help' for commands, 'exit' to quit.")
    print(f"Angle mode: {ANGLE_MODE}")

    while True:
        try:
            raw = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        line = raw.strip()
        if not line:
            continue

        command = line.lower()
        if command in ("exit", "quit"):
            break
        if command == "help":
            print(HELP_TEXT)
            continue
        if command == "clear":
            variables.clear()
            memory = 0.0
            print("cleared")
            continue
        if command.startswith("mode"):
            parts = command.split()
            if len(parts) == 2 and parts[1] in ("deg", "rad"):
                ANGLE_MODE = parts[1]
                print(f"angle mode: {ANGLE_MODE}")
            else:
                print("usage: mode deg  |  mode rad")
            continue

        variables["ans"] = variables.get("ans", 0.0)
        variables["m"] = memory

        try:
            if command == "m+":
                memory += variables.get("ans", 0.0)
                print(f"memory: {format_number(memory)}")
                continue
            if command == "m-":
                memory -= variables.get("ans", 0.0)
                print(f"memory: {format_number(memory)}")
                continue
            if command == "mr":
                print(format_number(memory))
                continue
            if command == "mc":
                memory = 0.0
                print("memory cleared")
                continue

            result = evaluate(line, variables)
            variables["ans"] = float(result)
            print(format_number(result))
        except CalculatorError as exc:
            print(f"error: {exc}")


GUI_BUTTONS = [
    ["sin", "cos", "tan", "ln", "log"],
    ["asin", "acos", "atan", "sqrt", "exp"],
    ["fact", "abs", "cbrt", "^", "%"],
    ["7", "8", "9", "/", "e"],
    ["4", "5", "6", "*", "pi"],
    ["1", "2", "3", "-", "ans"],
    ["0", ".", "±", "+", "="],
]


def run_gui() -> None:
    """Open a small tkinter calculator that reuses evaluate()."""
    import tkinter as tk
    from tkinter import font as tkfont

    state = {"ans": 0.0}

    root = tk.Tk()
    root.title("Scientific Calculator")
    root.minsize(360, 420)

    expression = tk.StringVar(value="")
    display_font = tkfont.Font(family="TkFixedFont", size=16)

    entry = tk.Entry(
        root,
        textvariable=expression,
        font=display_font,
        justify="right",
        relief="sunken",
        bd=4,
    )
    entry.grid(row=0, column=0, columnspan=5, sticky="nsew", padx=8, pady=(8, 4))

    def set_display(text: str) -> None:
        expression.set(text)
        entry.icursor("end")

    def append(text: str) -> None:
        entry.insert("insert", text)
        entry.focus_set()

    def clear() -> None:
        set_display("")

    def backspace() -> None:
        try:
            start = entry.index("insert")
        except tk.TclError:
            return
        if start > 0:
            entry.delete(start - 1, start)
        entry.focus_set()

    def compute(_event=None) -> None:
        try:
            result = evaluate(expression.get(), {"ans": state["ans"]})
        except CalculatorError as exc:
            set_display(f"error: {exc}")
            return
        state["ans"] = float(result)
        set_display(format_number(result))

    def toggle_mode() -> None:
        global ANGLE_MODE
        ANGLE_MODE = "rad" if ANGLE_MODE == "deg" else "deg"
        mode_button.config(text=f"mode: {ANGLE_MODE}")

    top = tk.Frame(root)
    top.grid(row=1, column=0, columnspan=5, sticky="ew", padx=8)
    for col in range(3):
        top.columnconfigure(col, weight=1)

    mode_button = tk.Button(top, text=f"mode: {ANGLE_MODE}", command=toggle_mode)
    clear_button = tk.Button(top, text="C", command=clear)
    back_button = tk.Button(top, text="\u232b", command=backspace)
    paren_a = tk.Button(top, text="(", command=lambda: append("("))
    paren_b = tk.Button(top, text=")", command=lambda: append(")"))
    for col, button in enumerate(
        (mode_button, clear_button, back_button, paren_a, paren_b)
    ):
        button.grid(in_=top, row=0, column=col, sticky="ew", padx=2, pady=2)

    keypad = tk.Frame(root)
    keypad.grid(row=2, column=0, columnspan=5, sticky="nsew", padx=8, pady=(4, 8))
    for col in range(5):
        keypad.columnconfigure(col, weight=1, uniform="col")
    for row_index, row in enumerate(GUI_BUTTONS):
        keypad.rowconfigure(row_index, weight=1, uniform="row")
        for col, label in enumerate(row):
            if label == "=":
                action = compute
            elif label == "±":
                action = lambda: append("-")
            elif label in FUNCTIONS:
                action = lambda name=label: append(f"{name}(")
            else:
                action = lambda text=label: append(text)
            tk.Button(keypad, text=label, command=action, font=("TkDefaultFont", 11)).grid(
                row=row_index, column=col, sticky="nsew", padx=2, pady=2
            )

    root.columnconfigure(0, weight=1)
    root.rowconfigure(2, weight=1)

    entry.bind("<Return>", compute)
    entry.bind("<KP_Enter>", compute)
    entry.bind("<Escape>", lambda _event: clear())
    entry.focus_set()
    root.mainloop()


def main(argv: list[str]) -> int:
    if len(argv) > 1 and argv[1] == "--gui":
        try:
            run_gui()
        except ImportError:
            print(
                "error: tkinter is not available in this Python install "
                "(on Debian/Ubuntu: sudo apt install python3-tk)",
                file=sys.stderr,
            )
            return 1
        return 0
    if len(argv) > 1:
        expression = " ".join(argv[1:])
        try:
            print(format_number(evaluate(expression)))
        except CalculatorError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        return 0
    run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
