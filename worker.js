/**
 * Cloudflare Worker entrypoint for the calculator.
 *
 * Workers cannot run Python, so this module serves the existing web/ assets
 * and implements POST /api/calc with a JavaScript port of calculator.evaluate()
 * so web/app.js stays unchanged. Keep the two evaluators in sync when changing
 * math behavior.
 */

const MAX_BODY_BYTES = 16_384;
const MAX_EXPRESSION_CHARS = 500;
const MAX_DISPLAY_CHARS = 2000;

const ALLOWED_WORDS = new Set([
  "sin", "cos", "tan", "asin", "acos", "atan", "sinh", "cosh", "tanh",
  "sqrt", "cbrt", "ln", "log", "log2", "exp", "abs", "fact", "factorial",
  "floor", "ceil", "round", "deg", "rad", "pi", "e", "tau", "ans", "m",
]);

const ALLOWED_TEXT_RE = /^[0-9A-Za-z+\-*/%^().×÷\s]+$/;
const PI = Math.PI;

export class CalculatorError extends Error {}

function jsonResponse(status, payload) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
    },
  });
}

/** Reject stray letters and lowercase known math names; null if invalid. */
export function normalizeExpression(expression) {
  if (!ALLOWED_TEXT_RE.test(expression)) return null;
  const words = expression.match(/[A-Za-z]+/g) || [];
  for (const word of words) {
    if (!ALLOWED_WORDS.has(word.toLowerCase())) return null;
  }
  return expression.replace(/[A-Za-z]+/g, (word) => word.toLowerCase());
}

function pyRound(value) {
  const floor = Math.floor(value);
  const fraction = value - floor;
  if (fraction > 0.5) return floor + 1;
  if (fraction < 0.5) return floor;
  return floor % 2 === 0 ? floor : floor + 1;
}

function factorial(value) {
  if (!Number.isInteger(value)) {
    throw new CalculatorError("math error: factorial() needs a whole number");
  }
  if (value < 0) {
    throw new CalculatorError("math error: factorial() is undefined for negative numbers");
  }
  let result = 1;
  for (let index = 2; index <= value; index += 1) {
    result *= index;
    if (!Number.isFinite(result)) throw new CalculatorError("number too large");
  }
  return result;
}

function makeFunctions(mode) {
  const domainError = () => new CalculatorError("math error: math domain error");
  const finite = (value) => {
    if (Number.isNaN(value)) throw domainError();
    if (!Number.isFinite(value)) throw new CalculatorError("math error: math range error");
    return value;
  };
  const toRadians = (value) => (mode === "deg" ? (value * PI) / 180 : value);
  const fromRadians = (value) => (mode === "deg" ? (value * 180) / PI : value);

  return {
    sin: (x) => finite(Math.sin(toRadians(x))),
    cos: (x) => finite(Math.cos(toRadians(x))),
    tan: (x) => finite(Math.tan(toRadians(x))),
    asin: (x) => {
      if (x < -1 || x > 1) throw domainError();
      return fromRadians(Math.asin(x));
    },
    acos: (x) => {
      if (x < -1 || x > 1) throw domainError();
      return fromRadians(Math.acos(x));
    },
    atan: (x) => fromRadians(Math.atan(x)),
    sinh: (x) => finite(Math.sinh(x)),
    cosh: (x) => finite(Math.cosh(x)),
    tanh: (x) => Math.tanh(x),
    sqrt: (x) => {
      if (x < 0) throw domainError();
      return Math.sqrt(x);
    },
    cbrt: (x) => Math.cbrt(x),
    ln: (x) => {
      if (x <= 0) throw domainError();
      return Math.log(x);
    },
    log: (x) => {
      if (x <= 0) throw domainError();
      return Math.log10(x);
    },
    log2: (x) => {
      if (x <= 0) throw domainError();
      return Math.log2(x);
    },
    log2: (x) => {
      if (x <= 0) throw domainError();
      return Math.log2(x);
    },
    exp: (x) => finite(Math.exp(x)),
    abs: (x) => Math.abs(x),
    fact: factorial,
    factorial,
    floor: (x) => Math.floor(x),
    ceil: (x) => Math.ceil(x),
    round: pyRound,
    deg: (x) => (x * 180) / PI,
    rad: (x) => (x * PI) / 180,
  };
}

function tokenize(text) {
  const tokens = [];
  let index = 0;
  while (index < text.length) {
    const char = text[index];
    if (/\s/.test(char)) {
      index += 1;
      continue;
    }
    if (/[0-9.]/.test(char)) {
      const match = /^(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?/.exec(text.slice(index));
      if (!match) throw new CalculatorError("syntax error");
      tokens.push({ type: "number", value: Number(match[0]) });
      index += match[0].length;
      continue;
    }
    if (/[A-Za-z]/.test(char)) {
      const match = /^[A-Za-z][A-Za-z0-9]*/.exec(text.slice(index));
      tokens.push({ type: "name", value: match[0].toLowerCase() });
      index += match[0].length;
      continue;
    }
    if (char === "*" && text[index + 1] === "*") {
      tokens.push({ type: "op", value: "**" });
      index += 2;
      continue;
    }
    if (char === "/" && text[index + 1] === "/") {
      tokens.push({ type: "op", value: "//" });
      index += 2;
      continue;
    }
    if ("+-*/%()^".includes(char)) {
      tokens.push({ type: "op", value: char });
      index += 1;
      continue;
    }
    throw new CalculatorError("syntax error");
  }
  return tokens;
}

class Parser {
  constructor(text, variables, mode) {
    this.tokens = tokenize(text);
    this.position = 0;
    this.variables = variables;
    this.functions = makeFunctions(mode);
  }

  peek() {
    return this.tokens[this.position];
  }

  atOperator(value) {
    const token = this.peek();
    return Boolean(token && token.type === "op" && token.value === value);
  }

  takeOperator() {
    return this.tokens[this.position++].value;
  }

  parse() {
    if (this.tokens.length === 0) throw new CalculatorError("empty expression");
    const value = this.expression();
    if (this.peek()) throw new CalculatorError("syntax error");
    return value;
  }

  expression() {
    let value = this.term();
    while (this.atOperator("+") || this.atOperator("-")) {
      const operator = this.takeOperator();
      const right = this.term();
      value = operator === "+" ? value + right : value - right;
    }
    return value;
  }

  term() {
    let value = this.unary();
    while (
      this.atOperator("*") ||
      this.atOperator("/") ||
      this.atOperator("//") ||
      this.atOperator("%")
    ) {
      const operator = this.takeOperator();
      const right = this.unary();
      if ((operator === "/" || operator === "//" || operator === "%") && right === 0) {
        throw new CalculatorError("division by zero");
      }
      if (operator === "*") value *= right;
      else if (operator === "/") value /= right;
      else if (operator === "//") value = Math.floor(value / right);
      else value = ((value % right) + right) % right;
    }
    return value;
  }

  unary() {
    if (this.atOperator("+")) {
      this.takeOperator();
      return this.unary();
    }
    if (this.atOperator("-")) {
      this.takeOperator();
      return -this.unary();
    }
    return this.power();
  }

  power() {
    const base = this.primary();
    if (this.atOperator("**") || this.atOperator("^")) {
      this.takeOperator();
      const exponent = this.unary();
      const result = base ** exponent;
      if (!Number.isFinite(result) && Number.isFinite(base) && Number.isFinite(exponent)) {
        throw new CalculatorError("number too large");
      }
      return result;
    }
    return base;
  }

  primary() {
    const token = this.peek();
    if (!token) throw new CalculatorError("syntax error");

    if (token.type === "number") {
      this.position += 1;
      return token.value;
    }

    if (token.type === "name") {
      this.position += 1;
      if (this.atOperator("(")) {
        const name = token.value;
        const fn = this.functions[name];
        if (!fn) throw new CalculatorError("unknown function");
        this.takeOperator();
        const args = [];
        if (!this.atOperator(")")) {
          args.push(this.expression());
          while (this.atOperator(",")) {
            this.takeOperator();
            args.push(this.expression());
          }
        }
        if (!this.atOperator(")")) throw new CalculatorError("syntax error");
        this.takeOperator();
        if (args.length !== 1) {
          throw new CalculatorError(`${name}() takes exactly one argument`);
        }
        return fn(args[0]);
      }
      if (token.value === "pi") return PI;
      if (token.value === "e") return Math.E;
      if (token.value === "tau") return 2 * PI;
      if (Object.prototype.hasOwnProperty.call(this.variables, token.value)) {
        return this.variables[token.value];
      }
      throw new CalculatorError(`unknown name '${token.value}'`);
    }

    if (token.type === "op" && token.value === "(") {
      this.takeOperator();
      const value = this.expression();
      if (!this.atOperator(")")) throw new CalculatorError("syntax error");
      this.takeOperator();
      return value;
    }

    throw new CalculatorError("syntax error");
  }
}

/** Evaluate a calculator expression, mirroring calculator.evaluate(). */
export function evaluateExpression(expression, variables = {}, angle = "deg") {
  const text = String(expression).trim();
  if (!text) throw new CalculatorError("empty expression");
  const mode = angle === "rad" ? "rad" : "deg";
  const normalized = text
    .replace(/\^/g, "**")
    .replace(/×/g, "*")
    .replace(/÷/g, "/");
  return new Parser(normalized, variables, mode).parse();
}

/** Format like calculator.format_number() so both backends look identical. */
export function formatNumber(value) {
  if (Number.isNaN(value)) return "nan";
  if (!Number.isFinite(value)) return value > 0 ? "inf" : "-inf";
  if (Number.isInteger(value) && Math.abs(value) < 1e16) return String(value);

  const rounded = Math.round(value * 1e12) / 1e12;
  if (Number.isInteger(rounded) && Math.abs(rounded) < 1e16) return String(rounded);

  let text = rounded.toPrecision(12);
  if (text.includes("e")) {
    const [mantissa, exponent] = text.split("e");
    return `${mantissa.replace(/\.?0+$/, "")}e${exponent}`;
  }
  return text.replace(/\.?0+$/, "");
}

async function handleCalculate(request) {
  const declared = Number.parseInt(request.headers.get("Content-Length") || "0", 10);
  if (!Number.isFinite(declared) || declared <= 0) {
    return jsonResponse(400, { ok: false, error: "empty request" });
  }
  if (declared > MAX_BODY_BYTES) {
    return jsonResponse(413, { ok: false, error: "request too large" });
  }

  const raw = await request.text();
  if (new TextEncoder().encode(raw).length > MAX_BODY_BYTES) {
    return jsonResponse(413, { ok: false, error: "request too large" });
  }

  let payload;
  try {
    payload = JSON.parse(raw);
  } catch {
    return jsonResponse(400, { ok: false, error: "invalid JSON" });
  }
  if (payload === null || typeof payload !== "object" || Array.isArray(payload)) {
    return jsonResponse(400, { ok: false, error: "invalid JSON" });
  }

  const expression = payload.expr;
  if (typeof expression !== "string" || !expression.trim()) {
    return jsonResponse(400, { ok: false, error: "empty expression" });
  }
  if (expression.length > MAX_EXPRESSION_CHARS) {
    return jsonResponse(400, { ok: false, error: "expression is too long" });
  }

  const normalized = normalizeExpression(expression);
  if (normalized === null) {
    return jsonResponse(200, {
      ok: false,
      error: "only numbers, operators and math names (sin, sqrt, pi…) are allowed",
    });
  }

  const mode = payload.mode === "rad" ? "rad" : "deg";
  let ans = Number(payload.ans ?? 0);
  if (!Number.isFinite(ans)) ans = 0;

  let value;
  let display;
  try {
    value = evaluateExpression(normalized, { ans }, mode);
    display = formatNumber(value);
  } catch (error) {
    if (error instanceof CalculatorError) {
      return jsonResponse(200, { ok: false, error: error.message });
    }
    return jsonResponse(200, { ok: false, error: "could not evaluate that" });
  }

  if (display.length > MAX_DISPLAY_CHARS) {
    return jsonResponse(200, { ok: false, error: "result is too large to display" });
  }

  return jsonResponse(200, {
    ok: true,
    display,
    value: Number.isFinite(value) ? value : null,
  });
}

async function serveAsset(request, env) {
  const response = await env.ASSETS.fetch(request);
  const headers = new Headers(response.headers);
  headers.set("X-Content-Type-Options", "nosniff");
  return new Response(response.body, { status: response.status, headers });
}

export default {
  async fetch(request, env) {
    const { pathname } = new URL(request.url);

    if (pathname === "/api/calc") {
      if (request.method !== "POST") {
        return new Response("not found", {
          status: 404,
          headers: { "Content-Type": "text/plain; charset=utf-8" },
        });
      }
      return handleCalculate(request);
    }

    if (pathname === "/healthz") {
      return new Response("ok", {
        headers: { "Content-Type": "text/plain; charset=utf-8" },
      });
    }

    return serveAsset(request, env);
  },
};
