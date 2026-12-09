# SlaySeason: multi-app clone (branch `goal2/v1-evidence`)

**Branch `goal2/v1-evidence`** (off `goal2/parity`): the fictional reference follows Leo's 9 Dec V1 decision and the
evidence rules agreed with the research build:
- a **V1 toolkit** with Leo's five screens: Paid Media, Creative Performance, Products, Competitors, Business
  Intelligence;
- **Paid Media** by month (`backend/slay/apps/paid.py`): Shopify sales beside Meta, Google and TikTok's own reported
  purchases and value, never added together; store channel credit under a named model; coverage marked, with CPA and
  ROAS withheld when a spend day has no purchase report; any campaign traced day by day;
- **spend increases** need the advertised SKU's own link, a fresh dated stock reading, saleable stock and dated
  contribution (`marketer.sku_evidence`). Another SKU never clears the hold, and anything missing is named;
- **Business Intelligence inbox**: up to three decisions per month. It only reads, and is bound to the month and a
  data revision. Saved decisions keep the evidence they were made on; other months and corrected data are labelled.

Paused for V1, as Leo decided: the finance month-close and Creative Studio production traces. 34 tests.

---

## Branch `goal2/parity`


**Branch `goal2/parity`: Goal 2, feature parity with the original tools.** It is built on `slayseason-ui` and is
kept separate from the research build behind www.slayseason.com. It adds what the originals had and this clone did
not:

- **Measurement toolkit (Triple Whale + Northbeam)**, `backend/slay/apps/measure.py`, `frontend/src/pages/Measure.jsx`:
  - Summary board of pinned, re-orderable tiles.
  - Multi-touch attribution with seven models: platform, last click, first click, linear, position-based, time decay,
    and clicks + 1-day views. Works at channel, campaign or ad level, with new-customer ROAS and every model side by side.
  - Customer journeys and paths.
  - Metrics explorer: two metrics charted with the link explained in words, plus a scatter chart and delays.
  - Cohorts and LTV, product analytics in ads, profit benchmarks against targets.
  - Post-purchase survey against the first click.
  - A marketing-mix estimate.
  - KPI alert rules and scheduled reports.
- **Ledger & books (Finaloop's double-entry core)**, `backend/slay/apps/ledger.py`, `frontend/src/pages/Ledger.jsx`:
  - Chart of accounts, a general journal posted from the orders, stock and bank feed, and account drill-down.
  - A trial balance that must balance; an income statement and balance sheet from the ledger.
  - Manual entries and period close.
  - A 13-week cash forecast and a QuickBooks/Xero-style journal export.
- **Decision inbox** (`backend/slay/apps/decisions.py`, Home toolkit): the few decisions worth making now across
  marketing, finance and product, or a justified hold; do / hold / dismiss, with budget items sent to approvals.
- **Amazon settlement reconciliation**, named **custom boards**, and **Jarvis suggestions** that match the screen.
- **Toolkits (Semrush's organisation)**, `backend/slay/apps/toolkits.py`: every screen belongs to a toolkit; a
  switcher picks the toolkit and the menu shows its screens; the owner switches toolkits on or off.
- **Invented journeys** for the demo store, `backend/slay/journeys.py`:
  - A customer behind each order and the visits before it; the last visit always matches the order's own tag.
  - Survey answers.
  - Imported packets have none of this, and those tools say so.

The original tools are inventoried in `docs/FEATURE_AUDIT.md` and the Goal 2 plan is in `docs/GOAL2_PLAN.md`.
There are 31 backend tests. The Render service is pointed at this branch.

---

## Base: branch `slayseason-ui`

**Two versions live in this repo.** `main` is the cloned app, organised by the five reference apps. This branch,
`slayseason-ui`, is the same backend and tools behind a SlaySeason-style interface built for insights:

- **Business overview**: Shopify sales, ad spend per platform and derived figures as cards with sparklines, then
  the top six things that need attention.
- **Business intelligence**: the full ranked insight feed (risks, opportunities, observations) across finance,
  products and stock, paid media, creatives, competitors and the storefront. Each card shows the evidence, the money
  at stake, what to do, and the tool it is based on.
- **Daily performance**, **Reviews & decisions** (approvals plus every question asked with its evidence),
  **Paid media**, **Creatives** (performance and production board), **Products**, **Finance**, **Competitors**,
  **Data & sources** (source list, pixel and heat maps), and **Jarvis** in a drawer on every screen.

New on this branch: `backend/slay/apps/insights.py` (4 tools: `insights.business_overview`, `insights.feed`,
`insights.daily`, `insights.sources`), `frontend/src/pages/Insights.jsx`, `frontend/src/slay.css`, a new
`frontend/src/main.jsx`. To deploy this version on Render, pick this branch when creating the Blueprint.

**Two versions live in this repo.** `main` (this one) is the cloned app, organised by the five reference apps.
The branch [`slayseason-ui`](../../tree/slayseason-ui) puts the same backend behind a SlaySeason-style interface
built around a business overview and a ranked insight feed.

One product for a Shopify founder that covers the jobs of five reference apps, plus the store pixel and heat maps,
on one shared set of data and one agent.

| Section in the app | Reference app | What it covers |
|---|---|---|
| Marketing | Marketer | Blended performance, attribution gaps, campaign tree, anomaly watch, budget suggestions, approvals, weekly recap |
| Creatives | Motion | Top-performing and comparative reports, launch analysis, tag glossary, creative detail and retention, fatigue, leaderboard, what to make next, share-safe snapshots |
| Research | Foreplay | Discovery search, Spyder competitor tracking, swipe file with boards and share links, transcripts, Lens, briefs |
| Production | Cuttable | Brand kit, production plan from results and stock, batch generation with variations and sizes, brand checks, swap one component, review, publish package, learnings |
| Finance | Finaloop | Accrual P&L by month and channel, FIFO COGS, SKU and size margins, inventory and POs, balance sheet, cash flow, payout reconciliation, bank feed review |
| Pixel and heat maps | (own) | Shopify custom pixel, theme heat-map script, click and scroll maps, funnel, behaviour per ad, read-only pixel sharing |
| Agent | (own) | One tool loop over all 66 tools |

Sign-in, billing, team seats and onboarding screens are left out on purpose in this first stage.

## Status, plainly

- Everything runs on **one invented store** ("Doodle Den", generated from a fixed seed). No real store, ad account,
  bank or ad library is connected, and nothing here can write to any platform.
- **There is no sign-in.** Do not load real data or put this on a public address until owner authentication is added.
- **The agent runs on a simulated model** (`backend/slay/sim.py`), with no cloud call. It reads the question for a
  time window, platform, tag, metric, product, page, brand or ad, picks tools and arguments to match, makes one round
  of follow-up calls when the question asks why or what to do, and writes the answer from the tool results. It is
  text matching over a fixed vocabulary, not reasoning; it says so when a question falls outside it. The cloud loop
  for Anthropic and OpenAI-style tool calling is written but **has not been run against a live model**; setting a
  key switches to it.
- Production composes copy, storyboards, sizes and UTMs. It does **not** render finished images or video.
- Checked: 26 backend tests, a production frontend build, and every screen and tab opened in a headless browser with
  no console errors; the pixel recorded a real page view and click from the demo page.

See `docs/FEATURE_AUDIT.md` for the feature-by-feature comparison and `docs/ARCHITECTURE.md` for how it fits together.

## Run it

```sh
cd backend && pip install -r requirements.txt
cd ../frontend && npm install && npm run build
cd ../backend && uvicorn slay.api:app --port 8000      # open http://127.0.0.1:8000
python -m pytest -q tests                                # from backend/
```

The database is created and seeded on first start (`backend/var/slay.db`; delete it to reseed).
For frontend work: `npm run dev` in `frontend/` (proxies `/api` to port 8000).

### Three ways to give Jarvis a model

1. **Simulated (default, no key):** word matching over the tools. Labelled "simulated model".
2. **Stand-in (no key):** on the Agent screen, "Use your own model instead". SlaySeason writes out exactly what the
   API call would carry (system rules, tool list, question, tool results so far). Paste it into any frontier model,
   paste the reply back, repeat until it answers. "Writer only" has SlaySeason pick and run the tools and the model
   just write. The same thing over HTTP: `POST /api/agent/standin/start` and `/continue`. Saved as
   "stand-in (model name)".
3. **API key:** Anthropic, or OpenAI and anything OpenAI-compatible, set as below.

For 2 and 3, every figure in the final answer is checked against the tool results and any that are missing are
listed under the answer. On an imported workspace every answer also lists the files and fields it used.

### Connect a real model (optional; replaces the simulated one)

Set in the server's environment, never in the repo:

```sh
export ANTHROPIC_API_KEY=...   SLAY_LLM_MODEL=<model id>          # or
export OPENAI_API_KEY=...      SLAY_LLM_MODEL=<model id>  [OPENAI_BASE_URL=...]
```

## Load your own store packet

Open **Workspace** in the app and choose a packet .zip, or run `python -m slay.importer <packet>` from `backend/`.
It replaces the whole workspace; "Reset to demo store" brings Doodle Den back. Format, derivations and limits are in
`docs/IMPORT.md`.

## Put it on a test address (Render)

`render.yaml` and `Dockerfile` describe one free web service. In Render: New > Blueprint > pick this repo > Apply.
Render generates two values under Environment:

- `SLAY_ACCESS_PASSWORD`: the browser asks for it (any user name). It is a shared demo password, not owner sign-in.
- `SLAY_MCP_TOKEN`: the secret part of the connector address below.

The free plan sleeps when idle and keeps no disk, so the invented store is rebuilt on every start. The image has
not been built or run yet (no Docker in the build environment); the same commands were run by hand.

## Let Claude be the model (connector instead of a key)

The server speaks MCP at `https://<your-host>/mcp/<SLAY_MCP_TOKEN>`. Add that address as a custom connector in
Claude and ask your questions there: Claude calls the same tools (owner-only ones excluded) and does the reasoning,
so no model key is stored in SlaySeason. The Agent screen inside the app still uses the simulated model. The
endpoint is tested with direct protocol calls; it has not been tried from Claude yet.

## Layout

```
backend/slay/registry.py   the tool decorator and manifest
backend/slay/apps/*.py     one module per cloned app; every feature is a tool
backend/slay/agent.py      the agent loop
backend/slay/metrics.py    one definition of each metric
backend/slay/seed.py       the invented store
backend/slay/api.py        HTTP: tools, agent, pixel collector, share links, frontend
pixel/                     Shopify custom pixel, theme heat-map script, demo page
frontend/src/pages/*.jsx   one screen set per section
```
