# Scientific Calculator

A browser-based scientific calculator inspired by Casio's fx-991ES layout, with a
3D-styled body, a Python expression engine, and a command-line mode. It runs
locally against a Python API and is deployed to Cloudflare Workers, so the same
UI works in both environments.

**Live demo:** <https://scientific-calculator-xzj703-preview.freebuff.site>

## Screenshots

![Calculator running in the browser](artifacts/deployed-calculator.png)
*Live deployment: expression entry, degree/radian mode, history, and Ans chaining.*

![3D-styled calculator body](artifacts/calculator-3d.png)
*Tapered silhouette, layered depth, beveled keys, inset LCD and solar panel.*

## Features

- **Scientific expressions** — arithmetic, powers, roots, logarithms,
  trigonometry, hyperbolic functions, factorials, constants (`pi`, `e`, `tau`)
- **Degree and radian modes** — switchable from the interface, applied per
  request on the server
- **Precision formatting** — hides floating-point noise while keeping 12
  significant digits
- **Safe evaluation** — expressions are parsed with Python's `ast` and only a
  whitelist of numeric nodes, operators and functions is allowed; no `eval()`
- **Strict input filtering** — only numbers, operators and real math names are
  accepted, on both the client and the server
- **Calculator UX** — SHIFT labels for inverse trig, `Ans` chaining, history,
  keyboard support, and a tapered body with layered shadow depth
- **Three ways to run** — web app, interactive CLI, and an optional Tkinter GUI

## Tech stack

| Layer | Technology |
| --- | --- |
| Web UI | HTML, CSS, vanilla JavaScript (no framework, no build step) |
| Local API | Python 3 standard library (`http.server`) |
| Expression engine | Python `ast` + a small recursive evaluator |
| Hosted API | Cloudflare Worker + a JavaScript port of the evaluator |
| Tests | Python `unittest` (57 tests) |
| Hosting | Freebuff Sites (Workers + static assets) |

## Project structure

```
calculator.py        evaluator, CLI, and optional Tkinter GUI
server.py            local web server and POST /api/calc
worker.js            Cloudflare Worker: static assets + JS /api/calc
deploy.json          Freebuff Sites deployment manifest
wrangler.toml        local Worker preview configuration
web/
  index.html         calculator markup
  styles.css         layout, 3D body, keys, responsive styling
  app.js             keypad, input filtering, history, API calls
tests/
  test_evaluator.py  evaluator, angle modes, errors, formatting
  test_api.py        HTTP routes, validation, and API responses
artifacts/           screenshots used in this README
```

## Run locally

Requires Python 3.8+.

```bash
# Web app at http://127.0.0.1:3000
PORT=3000 python3 server.py

# Interactive CLI
python3 calculator.py

# One-shot evaluation
python3 calculator.py "sin(30) + 2^3"

# Optional desktop GUI (needs tkinter)
python3 calculator.py --gui
```

## Tests

```bash
python3 -m unittest discover -s tests -t . -v
```

The suite covers the evaluator (arithmetic, angle modes including concurrent
per-request modes, errors, unsafe syntax, formatting), the HTTP API against a
real server instance (static routes, validation, status codes, and JSON
responses), and a cross-engine conformance suite that evaluates the same
expressions in `calculator.py` and `worker.js` and fails on any difference.

## Deployment

The hosted version runs on Cloudflare Workers because Python cannot execute
there. `worker.js` serves the same `web/` files and implements `/api/calc` with
a JavaScript port of the evaluator; the browser code is unchanged between the
local Python server and the hosted Worker.

The site is published through Freebuff Sites: `deploy.json` registers
`worker.js` as the Worker module and `web/` as static assets. To run the exact
hosted bundle locally:

```bash
npx wrangler dev --config wrangler.toml
```

> When changing calculation behavior, update both `calculator.py` and the
> evaluator in `worker.js` so local and hosted results stay in sync.
