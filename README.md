# SlaySeason: multi-app clone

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
| Agent | (own) | One tool loop over all 62 tools |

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
- Checked: 14 backend tests, a production frontend build, and every screen and tab opened in a headless browser with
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

### Connect a real model (optional; replaces the simulated one)

Set in the server's environment, never in the repo:

```sh
export ANTHROPIC_API_KEY=...   SLAY_LLM_MODEL=<model id>          # or
export OPENAI_API_KEY=...      SLAY_LLM_MODEL=<model id>  [OPENAI_BASE_URL=...]
```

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
