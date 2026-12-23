# Market Scanner & Paper-Trader

**[Project ecosystem showcase](https://showcase-gallery.replit.app/)** — discover this scanner and paper trader alongside [BotHub](https://github.com/grogon1/BotHub), with its synthetic interactive monitoring demo, and [BotControl MCP](https://github.com/grogon1/BotControl-MCP).

![Synthetic dashboard preview generated from the offline demo](docs/screenshots/demo-dashboard.svg)

*Illustrative dashboard preview generated from the actual offline demo output; not a screenshot of a real account or deployment.*

A local, paper-only market-event scanner with deterministic deduplication, a simulated trader, SQLite persistence, and a compact read-only web dashboard. This portable edition adapts the original URL/title normalization and trade-sizing/price/P&L logic to independent, configurable modules.

## Quick start

Python 3.10+ and the standard library are enough. From the repository directory:

```bash
python3 -m scanner --demo --serve
```

Open [http://localhost:8810](http://localhost:8810). The demo uses a temporary database, fictional stories, synthetic prices, three unique alerts (one official upgrade), one completed simulated trade, and an equity curve. The database is removed when the process exits. There are no API calls in demo mode.

Optional installation in an isolated virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install .
paper-market --demo --serve
```

The example YAML is JSON-compatible and needs no YAML library. For full YAML syntax, install the optional extra with `pip install '.[yaml]'`.

## Architecture

```text
Local JSON events / explicitly enabled RSS
             |
   Validate and normalize -> freshness & score gate
             |
    Atomic SQLite dedup + event outbox
             |
      Paper-only execution model <- local quote JSON
             |
      Read-only local dashboard
```

- `scanner/`: settings, validated event model, source adapters, hashing, atomic dedup pipeline and shared persistence.
- `trader/`: original adapted sizing, stops, fee/slippage, session and P&L rules, transaction-safe paper execution, demo and web interface.
- `tests/`: adapted original paper and normalization regressions, concurrent scanner/trader tests, restart/idempotency and offline HTTP smoke.

No external LLM, broker, wallet, production source, account or credential is required or included.

## Configuration & input

Copy `config.example.yaml` to an ignored local configuration file, then adjust only illustrative values. Options include freshness, impact/credibility thresholds, nominal starting cash, risk and exposure fractions, modeled fees and slippage, stop/take limits, daily drawdown threshold, equity symbol list, maximum hold time and opt-in RSS source URLs. Example symbols and thresholds are deliberately neutral; they are not recommended live settings.

Provide a local JSON array. For example (replace the timestamp with a recent ISO-8601 UTC value):

```json
[
  {
    "url": "https://news.example.test/example",
    "title": "Fictional supplier announcement",
    "topic_key": "sample-supply-update",
    "status": "OFFICIAL",
    "direction": "WATCHLIST",
    "asset": "EXAMPLE",
    "impact": 7,
    "credibility": 8,
    "published_at": "2024-01-08T15:00:00+00:00",
    "source": "synthetic"
  }
]
```

Run a one-pass import using a new local database:

```bash
python3 -m scanner --input ./events.json --config ./config.example.yaml --db ./data/paper.sqlite --serve
```

Keep these files private; the repository contains no event history. Optional `--quotes ./quotes.json` accepts a JSON map such as `{"EXAMPLE": 100.0}`. Paper LONG/SHORT events without a quote are left pending until a later invocation provides a quote or their freshness window expires. Reinvoke the CLI with a dedicated database and an event file (an empty array is allowed) to advance the simulation. The web service displays state, not a live execution loop.

Optional RSS polling is a separate, explicit one-pass mode using only operator-configured credential-free HTTPS URLs. The default list is empty; generic RSS parsing produces unscored/commentary WATCHLIST events, never automatic LONG or SHORT orders. Stock quotes and attributed trade scores must be provided separately as trusted inputs.

```bash
python3 -m scanner --rss --config ./config.local.yaml --db ./data/paper.sqlite
```

## Dedupe and concurrency

The original URL/title normalization strips tracking parameters, normalizes Unicode and computes SHA-256 identifiers. Events are also grouped by a normalized, explicitly supplied topic key. A rumor or leak can yield a distinct official-confirmation upgrade; duplicate URLs, normalized titles and repeated topic statuses do not generate additional alerts. Event IDs are stable and enforced by unique SQLite constraints. The trader consumes events and writes modeled fills and its ledger atomically; repeated or upgrade events do not place a second position for the same topic. The browser independently deduplicates by event ID and replaces its rendered rows on refresh.

Each operation uses a new SQLite connection; writes start with `BEGIN IMMEDIATE` before reading, commit or roll back as a unit, and close in the original thread. WAL mode and a busy timeout permit normal concurrent readers/writers without shared transactions or stale read snapshots. This is a new schema; never point the public edition at an existing real trading database.

## Market hours and risk bounds

The illustrative equity session is weekdays 09:30–16:00 America/New_York (DST aware). It does not account for exchange holidays or early closes. Closed-equity-session entries wait; expired signals are dropped. Other symbols are treated as continuously available for the simulated model. Missing quotes never imply fills.

Only paper positions are supported. Sizing, exposure, cash, score scale, daily drawdown, stop/take and time limits are applied to synthetic or operator-provided prices. A short position reserves the same modeled collateral as a long. Fees and slippage are simple configurable assumptions; gaps, liquidity, funding, borrow, corporate actions, session holidays, taxes and execution conditions are not modeled exhaustively. Results are not evidence of live profitability and not investment advice.

## Security

The dashboard binds to IPv4 loopback only, responds to fixed read-only endpoints, has no manual trade or broker endpoints, and renders imported text as text rather than markup. For remote viewing, use an authenticated SSH forward; do not expose an unauthenticated service. HTTP source access is explicit and operator-controlled; use only sources you trust. Do not feed untrusted configuration.

The public edition deliberately omits original private feeds, broker/LLM credentials, live service deployment, account control, proprietary settings and historical databases. Data remains local. See `LICENSE` (MIT).

## Tests

```bash
python3 -m unittest discover -s tests -v
node --check trader/dashboard.js
node tests/test_dashboard.cjs
```

Python tests need no network or optional dependencies; Node is required only for the frontend dedupe regression.
