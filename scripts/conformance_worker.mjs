import { readFileSync } from "node:fs";
import { evaluateExpression, formatNumber, CalculatorError } from "../worker.js";

const input = readFileSync(0, "utf8");
const cases = JSON.parse(input || "[]");

const results = cases.map((testCase) => {
  const expression = String(testCase.expression ?? "");
  const mode = testCase.mode === "rad" ? "rad" : "deg";
  const variables = { ...(testCase.variables || {}) };
  if (testCase.ans !== undefined) variables.ans = testCase.ans;

  try {
    const value = evaluateExpression(expression, variables, mode);
    return {
      ok: true,
      display: formatNumber(value),
      value: Number.isFinite(value) ? value : null,
    };
  } catch (error) {
    return {
      ok: false,
      error: error instanceof CalculatorError ? error.message : String(error),
    };
  }
});

process.stdout.write(JSON.stringify(results));
