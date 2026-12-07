"use strict";

const num = (label) => ({ type: "insert", text: label });

const ROWS = [
  [
    { label: "CALC", cap: "SOLVE", variant: "calc", action: { type: "calc" } },
    { label: "\u222bdx", action: { type: "off", reason: "integration is not supported" } },
    { label: "x\u207b\u00b9", cap: "x!", action: { type: "insert", text: "^-1" },
      shift: { type: "insert", text: "fact(" } },
    { label: "log", cap: "10\u02e3", action: { type: "insert", text: "log(" },
      shift: { type: "insert", text: "10^(" } },
    { label: "x\u00b2", cap: "\u221a", action: { type: "insert", text: "^2" },
      shift: { type: "insert", text: "sqrt(" } },
  ],
  [
    { label: "a b/c", variant: "fn", action: { type: "insert", text: "/" },
      title: "Fraction bar" },
    { label: "\u221a", cap: "\u221b", action: { type: "insert", text: "sqrt(" },
      shift: { type: "insert", text: "cbrt(" } },
    { label: "x\u00b3", action: { type: "insert", text: "^3" } },
    { label: "x^\u25a1", cap: "\u02e3\u221a", action: { type: "insert", text: "^(" } },
    { label: "ln", cap: "e\u02e3", action: { type: "insert", text: "ln(" },
      shift: { type: "insert", text: "exp(" } },
  ],
  [
    { label: "(-)", variant: "util", action: { type: "insert", text: "-" } },
    { label: "hyp", variant: "util", action: { type: "hyp" } },
    { label: "sin", cap: "sin\u207b\u00b9", action: { type: "trig", name: "sin" },
      shift: { type: "trig", name: "asin" } },
    { label: "cos", cap: "cos\u207b\u00b9", action: { type: "trig", name: "cos" },
      shift: { type: "trig", name: "acos" } },
    { label: "tan", cap: "tan\u207b\u00b9", action: { type: "trig", name: "tan" },
      shift: { type: "trig", name: "atan" } },
  ],
  [
    { label: "RCL", action: { type: "off", reason: "memory is not supported" } },
    { label: "ENG", action: { type: "off", reason: "engineering notation is not supported" } },
    { label: "(", action: { type: "insert", text: "(" } },
    { label: ")", action: { type: "insert", text: ")" } },
    { label: "S\u21d4D", action: { type: "off", reason: "fraction/decimal toggle is not supported" } },
  ],
  [
    { label: "7", cap: "CONST", capTone: "muted", variant: "num", action: num("7") },
    { label: "8", cap: "CONV", capTone: "muted", variant: "num", action: num("8") },
    { label: "9", cap: "CLR", capTone: "muted", variant: "num", action: num("9") },
    { label: "DEL", cap: "INS", capTone: "muted", variant: "del", action: { type: "del" } },
    { label: "AC", cap: "OFF", capTone: "muted", variant: "ac", action: { type: "clear" } },
  ],
  [
    { label: "4", cap: "MATRIX", capTone: "muted", variant: "num", action: num("4") },
    { label: "5", cap: "VECTOR", capTone: "muted", variant: "num", action: num("5") },
    { label: "6", variant: "num", action: num("6") },
    { label: "\u00d7", variant: "op", action: num("\u00d7") },
    { label: "\u00f7", variant: "op", action: num("\u00f7") },
  ],
  [
    { label: "1", cap: "STAT", capTone: "muted", variant: "num", action: num("1") },
    { label: "2", cap: "CMPLX", capTone: "muted", variant: "num", action: num("2") },
    { label: "3", cap: "BASE", capTone: "muted", variant: "num", action: num("3") },
    { label: "+", variant: "op", action: num("+") },
    { label: "\u2212", variant: "op", action: num("-") },
  ],
  [
    { label: "0", cap: "Rnd", capTone: "muted", variant: "num", action: num("0") },
    { label: ".", cap: "Ran#", capTone: "muted", variant: "num", action: num(".") },
    { label: "\u00d710\u02e3", cap: "\u03c0", variant: "num", action: { type: "insert", text: "\u00d710^(" },
      shift: { type: "insert", text: "pi" } },
    { label: "Ans", cap: "e", variant: "num", action: { type: "insert", text: "ans" },
      shift: { type: "insert", text: "e" } },
    { label: "=", variant: "equals", action: { type: "calc" } },
  ],
];

const MAX_HISTORY = 8;

const state = {
  ans: 0,
  mode: "deg",
  shift: false,
  alpha: false,
  hyp: false,
  busy: false,
  justEvaluated: false,
  history: [],
};

const exprEl = document.getElementById("expr");
const resultEl = document.getElementById("result");
const errorEl = document.getElementById("error");
const padEl = document.getElementById("pad");
const modeEl = document.getElementById("mode");
const shiftEl = document.getElementById("shift");
const alphaEl = document.getElementById("alpha");
const onEl = document.getElementById("on");
const indShift = document.getElementById("ind-shift");
const indAlpha = document.getElementById("ind-alpha");
const indHyp = document.getElementById("ind-hyp");
const indMode = document.getElementById("ind-mode");
const historyEl = document.getElementById("history-list");
const historyEmptyEl = document.getElementById("history-empty");
const clearHistoryEl = document.getElementById("clear-history");

let caret = 0;
let restoring = true;
const STORAGE_KEY = "scientific-calculator:v1";

function clampCaret() {
  caret = Math.max(0, Math.min(caret, exprEl.value.length));
}

function updateCaret() {
  caret = exprEl.selectionStart ?? exprEl.value.length;
}

function setSelection(pos) {
  caret = pos;
  exprEl.focus();
  exprEl.setSelectionRange(caret, caret);
}

function clearError() {
  errorEl.textContent = "";
}

function showError(message) {
  errorEl.textContent = message;
}

// Only names that exist in the math engine may contain letters.
const ALLOWED_WORDS = new Set([
  "sin", "cos", "tan", "asin", "acos", "atan", "sinh", "cosh", "tanh",
  "sqrt", "cbrt", "ln", "log", "log2", "exp", "abs", "fact", "factorial",
  "floor", "ceil", "round", "deg", "rad", "pi", "e", "tau", "ans", "m",
]);
const LETTER_RE = /[A-Za-z]/;
const ALLOWED_CHAR_RE = /[0-9+\-*/%^().\u00d7\u00f7\s]/;

function isWordPrefix(word) {
  const lower = word.toLowerCase();
  for (const name of ALLOWED_WORDS) {
    if (name.startsWith(lower)) return true;
  }
  return false;
}

// Keeps numbers/operators and only the letters that build a math name.
function sanitizeExpression(raw) {
  let out = "";
  let removed = false;
  let i = 0;

  while (i < raw.length) {
    if (LETTER_RE.test(raw[i])) {
      let j = i;
      while (j < raw.length && LETTER_RE.test(raw[j])) j += 1;
      const word = raw.slice(i, j).toLowerCase();
      if (ALLOWED_WORDS.has(word) || isWordPrefix(word)) out += word;
      else removed = true;
      i = j;
    } else if (ALLOWED_CHAR_RE.test(raw[i])) {
      out += raw[i];
      i += 1;
    } else {
      removed = true;
      i += 1;
    }
  }

  return { text: out, removed };
}

function sanitizeInput() {
  const raw = exprEl.value;
  const before = exprEl.selectionStart ?? raw.length;
  const result = sanitizeExpression(raw);
  if (result.text === raw) return false;

  const caretBefore = sanitizeExpression(raw.slice(0, before)).text.length;
  exprEl.value = result.text;
  setSelection(Math.min(caretBefore, result.text.length));
  if (result.removed) showError("letters are limited to math names (sin, sqrt, pi…)");
  return true;
}

function insert(text) {
  clampCaret();
  exprEl.value = exprEl.value.slice(0, caret) + text + exprEl.value.slice(caret);
  setSelection(caret + text.length);
  clearError();
  persistState();
}

// After "=", an operator chains onto the result, anything else starts fresh.
const OPERATOR_START = /^[+\-\u00d7\u00f7^%]/;

function startInput(text) {
  if (state.justEvaluated) {
    // Chaining an operator reuses the last result, like a real calculator.
    exprEl.value = OPERATOR_START.test(text) ? "ans" : "";
    caret = exprEl.value.length;
  }
  state.justEvaluated = false;
  insert(text);
}

function backspace() {
  state.justEvaluated = false;
  clampCaret();
  if (caret === 0) return;
  exprEl.value = exprEl.value.slice(0, caret - 1) + exprEl.value.slice(caret);
  setSelection(caret - 1);
  clearError();
  persistState();
}

function clearAll() {
  state.justEvaluated = false;
  exprEl.value = "";
  setSelection(0);
  clearError();
  persistState();
}

function updateIndicators() {
  shiftEl.classList.toggle("is-on", state.shift);
  shiftEl.setAttribute("aria-pressed", String(state.shift));
  alphaEl.classList.toggle("is-on", state.alpha);
  alphaEl.setAttribute("aria-pressed", String(state.alpha));
  indShift.classList.toggle("is-on", state.shift);
  indAlpha.classList.toggle("is-on", state.alpha);
  indHyp.classList.toggle("is-on", state.hyp);
}

function setMode(mode) {
  state.mode = mode;
  indMode.textContent = mode.toUpperCase();
  indMode.classList.add("is-on");
  persistState();
}

function dispatch(action) {
  if (!action) return;

  switch (action.type) {
    case "insert":
      startInput(action.text);
      break;
    case "trig": {
      const name = state.hyp ? `${action.name}h` : action.name;
      state.hyp = false;
      startInput(`${name}(`);
      updateIndicators();
      break;
    }
    case "calc":
      calculate();
      break;
    case "clear":
      clearAll();
      break;
    case "del":
      backspace();
      break;
    case "hyp":
      state.hyp = !state.hyp;
      updateIndicators();
      break;
    case "off":
      showError(action.reason);
      break;
    default:
      break;
  }
}

async function calculate() {
  const expression = exprEl.value.trim();
  if (expression === "" || state.busy) return;

  state.busy = true;
  const equalsButton = padEl.querySelector(".key--equals");
  equalsButton?.setAttribute("aria-busy", "true");
  clearError();

  try {
    const response = await fetch("/api/calc", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ expr: expression, ans: state.ans, mode: state.mode }),
    });
    const data = await response.json();

    if (!data.ok) {
      showError(data.error || "could not evaluate that");
      return;
    }

    if (typeof data.value === "number") {
      state.ans = data.value;
    }
    resultEl.textContent = data.display;
    addHistory(expression, data.display);
    state.justEvaluated = true;
    setSelection(exprEl.value.length);
  } catch (error) {
    showError("could not reach the calculator server");
  } finally {
    state.busy = false;
    equalsButton?.removeAttribute("aria-busy");
    persistState();
  }
}

function addHistory(expression, result) {
  state.history.unshift({ expression, result });
  state.history = state.history.slice(0, MAX_HISTORY);
  renderHistory();
  persistState();
}

function renderHistory() {
  historyEl.replaceChildren();
  historyEmptyEl.hidden = state.history.length > 0;

  for (const entry of state.history) {
    const item = document.createElement("li");
    item.className = "history__item";

    const row = document.createElement("button");
    row.type = "button";
    row.className = "history__row";
    row.title = `${entry.expression} = ${entry.result}`;

    const exprSpan = document.createElement("span");
    exprSpan.className = "history__expr";
    exprSpan.textContent = entry.expression;

    const resultSpan = document.createElement("span");
    resultSpan.className = "history__result";
    resultSpan.textContent = entry.result;

    row.append(exprSpan, resultSpan);
    row.addEventListener("click", () => {
      state.justEvaluated = false;
      exprEl.value = entry.expression;
      setSelection(entry.expression.length);
      clearError();
    });

    item.append(row);
    historyEl.append(item);
  }
}

function buildKey(def) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = `key${def.variant ? ` key--${def.variant}` : ""}`;
  if (def.disabled) button.classList.add("key--off");

  if (def.cap) {
    const cap = document.createElement("span");
    cap.className = `key__cap key__cap--${def.capTone || "shift"}`;
    cap.textContent = def.cap;
    button.append(cap);
  }

  const label = document.createElement("span");
  label.className = "key__label";
  label.textContent = def.label;
  button.append(label);

  const description = def.title || def.label;
  button.setAttribute("aria-label", description);
  if (def.action?.type === "off") button.setAttribute("aria-disabled", "true");
  if (def.title) button.title = def.title;

  button.addEventListener("click", () => {
    const action = state.shift && def.shift ? def.shift : def.action;
    state.shift = false;
    state.alpha = false;
    dispatch(action);
    updateIndicators();
  });

  return button;
}

function buildPad() {
  for (const row of ROWS) {
    for (const def of row) {
      padEl.append(buildKey(def));
    }
  }
}

function moveCaret(delta) {
  updateCaret();
  setSelection(Math.max(0, Math.min(exprEl.value.length, caret + delta)));
}

shiftEl.addEventListener("click", () => {
  state.shift = !state.shift;
  if (state.shift) state.alpha = false;
  updateIndicators();
});

alphaEl.addEventListener("click", () => {
  state.alpha = !state.alpha;
  if (state.alpha) state.shift = false;
  updateIndicators();
});

modeEl.addEventListener("click", () => {
  setMode(state.mode === "deg" ? "rad" : "deg");
});

onEl.addEventListener("click", () => {
  state.shift = false;
  state.alpha = false;
  state.hyp = false;
  state.ans = 0;
  resultEl.textContent = "0";
  setMode("deg");
  clearAll();
  updateIndicators();
  persistState();
});

for (const button of document.querySelectorAll("[data-dir]")) {
  button.addEventListener("click", () => {
    const dir = button.dataset.dir;
    if (dir === "left") moveCaret(-1);
    else if (dir === "right") moveCaret(1);
    else if (dir === "up") setSelection(0);
    else if (dir === "down") setSelection(exprEl.value.length);
  });
}

clearHistoryEl.addEventListener("click", () => {
  state.history = [];
  renderHistory();
  persistState();
});

exprEl.addEventListener("keydown", (event) => {
  // Typing a digit/function after "=" starts a new expression; an operator chains ans.
  if (
    state.justEvaluated &&
    event.key.length === 1 &&
    !event.ctrlKey &&
    !event.metaKey &&
    !event.altKey
  ) {
    const chaining = OPERATOR_START.test(event.key);
    state.justEvaluated = false;
    exprEl.value = chaining ? "ans" : "";
    caret = exprEl.value.length;
    exprEl.setSelectionRange(caret, caret);
  }

  if (event.key === "Enter") {
    event.preventDefault();
    calculate();
  } else if (event.key === "Escape") {
    event.preventDefault();
    clearAll();
  }
});

exprEl.addEventListener("beforeinput", (event) => {
  if (event.inputType !== "insertText" || !event.data) return;
  const char = event.data;

  if (LETTER_RE.test(char)) {
    const start = exprEl.selectionStart ?? exprEl.value.length;
    const end = exprEl.selectionEnd ?? start;
    const next = exprEl.value.slice(0, start) + char + exprEl.value.slice(end);
    let left = start + char.length;
    let right = left;
    while (left > 0 && LETTER_RE.test(next[left - 1])) left -= 1;
    while (right < next.length && LETTER_RE.test(next[right])) right += 1;
    if (!isWordPrefix(next.slice(left, right))) {
      event.preventDefault();
      showError("letters are limited to math names (sin, sqrt, pi…)");
    }
    return;
  }

  for (const ch of char) {
    if (!ALLOWED_CHAR_RE.test(ch)) {
      event.preventDefault();
      showError("only numbers, operators and math names are allowed");
      return;
    }
  }
});

exprEl.addEventListener("paste", (event) => {
  const clipboard = event.clipboardData || window.clipboardData;
  if (!clipboard) return;
  event.preventDefault();
  state.justEvaluated = false;
  const pasted = clipboard.getData("text") || "";
  const clean = sanitizeExpression(pasted);
  if (clean.text) insert(clean.text);
  if (clean.text !== pasted) {
    showError("letters are limited to math names (sin, sqrt, pi…)");
  }
});

exprEl.addEventListener("input", () => {
  state.justEvaluated = false;
  sanitizeInput();
  updateCaret();
  persistState();
});
exprEl.addEventListener("click", updateCaret);
exprEl.addEventListener("keyup", updateCaret);
exprEl.addEventListener("select", updateCaret);

function updateUrl() {
  try {
    const params = new URLSearchParams();
    if (exprEl.value.trim() !== "") params.set("expr", exprEl.value);
    params.set("mode", state.mode);
    const query = params.toString();
    const url = query ? `${window.location.pathname}?${query}` : window.location.pathname;
    window.history.replaceState(null, "", url);
  } catch {
    // Ignore environments without history support.
  }
}

function loadState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return;
    const saved = JSON.parse(raw);
    if (!saved || typeof saved !== "object") return;

    if (Array.isArray(saved.history)) {
      state.history = saved.history
        .filter((item) => item && typeof item.expression === "string" && typeof item.result === "string")
        .slice(0, MAX_HISTORY);
    }
    if (typeof saved.ans === "number" && Number.isFinite(saved.ans)) state.ans = saved.ans;
    if (saved.mode === "deg" || saved.mode === "rad") state.mode = saved.mode;
    if (typeof saved.expression === "string") {
      exprEl.value = saved.expression.slice(0, 500);
      caret = exprEl.value.length;
    }
    if (typeof saved.result === "string") resultEl.textContent = saved.result.slice(0, 2000) || "0";
    state.justEvaluated = saved.justEvaluated === true;
  } catch {
    // Ignore corrupt or unavailable storage.
  }
}

function persistState() {
  if (restoring) return;
  try {
    localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({
        history: state.history.slice(0, MAX_HISTORY),
        ans: Number.isFinite(state.ans) ? state.ans : 0,
        mode: state.mode,
        expression: exprEl.value,
        result: resultEl.textContent,
        justEvaluated: state.justEvaluated,
      }),
    );
  } catch {
    // Ignore quota or privacy-mode storage errors.
  }
  updateUrl();
}

loadState();

// A shared link can carry an expression and angle mode; it takes precedence
// over the locally restored draft.
const urlParams = new URLSearchParams(window.location.search);
const urlMode = urlParams.get("mode");
if (urlMode === "deg" || urlMode === "rad") state.mode = urlMode;
const urlExpression = urlParams.get("expr");
if (typeof urlExpression === "string") {
  exprEl.value = urlExpression.slice(0, 500);
  caret = exprEl.value.length;
  state.justEvaluated = false;
}

buildPad();
setMode(state.mode);
updateIndicators();
renderHistory();
restoring = false;
window.addEventListener("beforeunload", persistState);

if (typeof urlExpression === "string" && urlExpression.trim() !== "") {
  void calculate();
}
