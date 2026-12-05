# Architecture

## What is different from `slayseason_research_v2`

| | research_v2 | this repo |
|---|---|---|
| Control flow | LangGraph: overseer routes to five specialists, fixed stages (intake, reconcile, recommend, critic) | One loop. The model sees every tool and decides what to call next; no router, no stages, no specialists |
| Where features live | Agent tools on one side, official screens on another | **Every feature is one tool.** Screens call tools over HTTP; the agent calls the same tools. One implementation per number |
| Adding a feature | New tool, routing entry, agent prompt, screen binding | Write one decorated function; it appears in the manifest, the API and the agent |
| Guardrails | Rules in graph nodes and validators | Structural: owner-only tools are absent from the agent's manifest; platform changes only ever become rows in the approvals queue |

## The pieces

```
Shopify pixel + theme script ──► /api/signal/collect ──┐
                                                       ▼
        invented store (seed.py) ──► SQLite: orders, lines, FIFO layers, ads, ad_daily, bank, competitor ads, events
                                                       ▲
                                  metrics.py (one definition of ROAS, contribution, ...)
                                                       ▲
  apps/motion  apps/finaloop  apps/foreplay  apps/cuttable  apps/marketer  apps/signal     ← @tool functions
                                                       ▲
                                   registry.py: manifest + call()
                                 ▲                                ▲
              POST /api/tools/{name}  (screens)          agent.py loop (model picks tools)
```

## Rules the code keeps

1. **Tools return facts and a one-line `headline`.** The agent may only state numbers found in tool results.
2. **Three access levels:** reads; "prepares" (writes inside SlaySeason: swipes, briefs, drafts, queued suggestions);
   owner only (approve, categorise, change rules, share or revoke the pixel). The agent never gets owner-only tools.
3. **Nothing reaches an ad platform.** Suggestions and publish packages wait in `actions`; approving records the
   decision only.
4. **Two columns for attribution, always:** what the platform claims and what the store saw by UTM. Neither is truth.
5. **The same join everywhere:** ad name = `utm_content` = pixel tag. That is what lets creative, margin and landing
   behaviour sit in one row.

## The simulated model

Until a key is connected, `sim.py` plays the model's part in the same loop: `understand()` extracts what the
question names, `rank()` scores every tool against the question (rarer words count more), `plan()` picks up to three
and fills their arguments, `followups()` reads the results and adds up to two more calls, `compose()` writes the
answer from the results only. Its vocabulary is a fixed synonym list, so it is the one hard-coded part of the
stack and exists to be deleted: a real model replaces all five functions.

## What "agentic" means here, and what it does not yet

The loop removes hard-coded routing. It does not yet have: memory across questions, scheduled runs (the weekly
recap is a tool, not a job), evaluation against a graded test set, or a check that drops numbers not present in
tool results (the research repo has one; port it before trusting model answers).

## Going from invented to real data

Each seed table maps to one connector. Replace the seeder with importers, keep the schema:

| Table | Source |
|---|---|
| orders, order_lines, products | Shopify Admin API (read) |
| ads, ad_daily, campaigns | Meta, Google, TikTok reporting APIs (read) |
| email_daily | Klaviyo |
| bank_txn | Bank feed or accounting export |
| purchase_orders, fifo_layers | PO sheet or inventory system |
| comp_ads, brands | An approved ad-library source (Meta Ad Library terms apply) |
| signal_events | Already real: the pixel |

Tags (hook, angle, offer, format) are seeded columns here. On real ads they must come from a tagging step (model
reads the creative and copy), which is the first model-dependent feature to build.
