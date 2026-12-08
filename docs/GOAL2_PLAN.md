# Goal 2 plan: feature parity with the original tools

Owner: the multi-app clone thread (Claude), assigned by Ashan on 8 Dec 2026. Goal 1 (make everything already built
work on the deployed site) stays with the research thread.

**Goal 2, as set by Leo on 8 Dec:** clone every feature that the original tools have and the hybrid app lacks.
Copy first, refine later ("same house first, then paint"). The tools are:
- Finaloop for finance
- Motion for creative analysis
- Foreplay for research boards
- Marketer for context and decisions
- Triple Whale for measurement and AI
- Semrush for how the toolkits are organised
- Northbeam for attribution
- anything from Multiapp

Creation tools (Cuttable) are out of scope.

**Method (Leo's four steps):**
1. Inventory each tool.
2. Map every item to its dashboard destination and mark it built, partial or missing.
3. Build the missing items in that order, with fictional fixtures.
4. Correct the data only after that.

## What "the hybrid app" means here

The hybrid app is read from `ashandilgith/slayseason_research_v2`, `prd/full-build` at `bc801d4`:
- `frontend/src/private/product/productRoutes.js`: its 42 screens and each screen's delivery stage;
- its 137 `/api/*` routes (122 distinct paths);
- `docs/TOOL_MAP.md`: the agent tools.

I have not clicked through www.slayseason.com, so a screen marked built here can still be broken there (that is
Goal 1).

The delivery stages used by `productRoutes.js`:

| Stage | Meaning |
|---|---|
| **A** | Real-wired, on exports |
| **B** | Real-wired but dormant |
| **C** | Local flow on fixtures; no backend wave assigned for several of these |
| **D** | Fictional local flow, backend not connected |

The status words used in this plan:

| Status | Meaning |
|---|---|
| **Built** | A screen and its backend both exist |
| **Partial** | One side exists. Often the backend tool exists and no screen calls it, or a stage C/D screen exists with no backend |
| **Missing** | Neither exists |

The biggest finding is how much of the backend has no screen. A grep for the tool name in `frontend/src` finds no
reference to these tools:
- `creative.launch_report`, `creative.creator_comparison`, `creative.video_retention`, `creative.next_actions`,
  `creative.share_report`, `creative.momentum`, `creative.similarity`, `creative.big_bet`;
- `research.discover`, `research.track_competitors`, `research.transcripts`;
- `finance.categorise`, `finance.demand_plan`, `finance.reconcile_bank`, `finance.founder_snapshot`;
- `performance.budget_reallocation`, `performance.audience_research`, `performance.cpa_trend`;
- `/api/finance/cash-forecast` and `/api/finance/statements/ledger`.

Wiring these is the cheapest part of Goal 2.

## Inventory and map

### Finaloop → Finance

| Feature | Destination | Status | Have | Needs |
|---|---|---|---|---|
| Monthly P&L with ecommerce lines, by channel | Finance | Partial | `PnlLadder.jsx`, `/api/contracts/pnl-close`, `finance.contribution_ladder`; Finance route is stage C | Wire screen to backend; by-channel split |
| Balance sheet | Finance | Partial | `/api/finance/statements/ledger` | Statement screen; `BalanceSheet.v1` |
| Cash flow statement and forecast | Finance | Partial | `/api/finance/statements/cash`, `/api/finance/cash-forecast` (no screen) | Cash screen with forecast chart |
| Inventory, FIFO COGS, SKU margins | Products / Finance | Partial | `finance.sku_margins`, `finance.inventory`, `/api/stock` | SKU margin table and stock cover screen |
| Purchase orders and demand plan | Products | Partial | `finance.demand_plan` (no screen) | PO list and reorder screen |
| Payout and bank reconciliation | Finance | Partial | `finance.reconcile_bank`, bank statement and payouts readers (prd) | Match/unmatched queue screen |
| Transaction feed with categories and review queue | Finance | Partial | `finance.categorise` (no screen, no write endpoint) | `CategoriseQueue.v1` with accept and override writes |
| Founder money dashboard | Finance | Partial | `finance.founder_snapshot` (no screen) | Founder card row |
| Break-even | Products | Partial | `/api/finance/break-even`, stage D screen | Wire |
| Export | Finance | Built | `/api/export`, `finance.export_csv` | — |
| Multi-channel sales (Shopify + WooCommerce, Amazon) | Finance | Partial | WooCommerce reader (prd) | Amazon settlements |
| General ledger, chart of accounts, journals | Finance | Missing | ledger statements only | Out of scope for parity unless Leo wants bookkeeping |
| QuickBooks/Xero sync, tax | — | Missing | — | Out of scope (Finaloop's service side) |

### Motion → Creatives

| Feature | Destination | Status | Have | Needs |
|---|---|---|---|---|
| Creative library, sort, filter, columns, saved views | Creatives | Partial | `CreativeExplorer.jsx`, `ColumnControls`, `ViewPresets`; route stage C; `/api/creatives/groups` | Real reads (B7) |
| Group by tag (hook, format, angle, creator) | Creatives | Partial | `creative.group_patterns`, `GroupCharts.jsx` | Wire |
| Comparative report | Creatives | Partial | `creative-compare` stage C, `creative.compare` | Wire |
| Launch report (new launches, top spend, verdict) | Creatives | Partial | `creative.launch_report` (no screen) | Screen |
| Leaderboard (agency vs in-house vs creators) | Creatives | Partial | `creative.creator_comparison` (no screen) | Screen |
| Video hook and hold rate, drop-off | Creative detail | Partial | `creative.video_retention` (no screen) | Retention chart |
| Placement and demographic breakdowns | Creative detail | Partial | `creative.breakdowns` | Wire |
| Fatigue | Creatives / Alerts | Partial | `creative.fatigue`, alerts route stage D | Wire alerts |
| Momentum (gaining or losing week to week) | Creatives | Partial | `creative.momentum` (no screen) | Screen |
| What to make next | Creatives | Partial | `creative.next_actions` (no screen) | Screen |
| Shareable snapshot with figures hidden | Creatives | Partial | `creative.share_report` (no screen) | Share link and view-only page |
| Tag glossary and AI tags | Creatives | Partial | `creative.auto_tag` | Glossary screen |
| Similar-ad check, big-bet test, pre-launch check | Creatives | Partial | `creative.similarity`, `creative.big_bet`, `creative.prelaunch_check` | Screens |

### Foreplay → Competitors & research

| Feature | Destination | Status | Have | Needs |
|---|---|---|---|---|
| Discovery: search an ad library with filters | Competitors | Partial | `research.discover` (no screen), `/api/competitors/observations` | Search screen; `Discovery.v1` filters |
| Spyder: track brands, new launches, long-runners, top hooks | Competitors | Partial | `research.track_competitors` (no screen), competitors route stage C | Brand tracker screen |
| Swipe file: save, tag, rate, note | Inspiration | Partial | `/api/boards/{bid}/items` | Rating, notes, tags in UI |
| Boards, shared view-only | Inspiration | Partial | `/api/boards` | Share link |
| Transcripts | Inspiration | Partial | `research.transcripts` (no screen) | Show on saved ad |
| Lens (our themes vs the field) | Competitors | Partial | `research.lens` | Screen |
| Briefs to production | Inspiration | Built | `/api/briefs/*` incl. production and package (2cc3db3) | — |

### Marketer → Overview, Paid media, Reviews

| Feature | Destination | Status | Have | Needs |
|---|---|---|---|---|
| One view of store and ad accounts | Overview | Built | stage A | (Goal 1 fixes) |
| Platform claims vs store | Paid media / Sources | Built | `/api/paid-media/basis`, reconciliation | — |
| Campaign → ad set → ad tree | Paid media | Partial | `campaigns` stage C, `/api/paid-media/entity-days`, `performance.campaign_tree` | Wire |
| Monitoring and anomalies with alerts | Reviews | Partial | `/api/alerts`, alerts stage D | Wire, plus a scheduler |
| Suggestions within owner rules | Reviews | Partial | `performance.budget_reallocation` (no screen) | Suggestions list feeding the decision inbox |
| Approvals, audit | Reviews | Built | `/api/reviews/*`, `/api/decision`, `/api/audit` | (Goal 1: inbox empty) |
| Weekly recap | Reviews | Partial | `/api/digest/weekly`, digest stage D | Wire |
| Business context, goals, rules | Settings | Partial | `/api/context`, stage C | Edit and save |
| Audience research, CPA trend | Paid media | Partial | `performance.audience_research`, `performance.cpa_trend` (no screens) | Screens |
| Launch campaigns, auto-budget | — | Missing | read-only by design | Not cloned (keeps "never applied") |

### Triple Whale → Overview, Attribution, Jarvis

| Feature | Destination | Status | Have | Needs |
|---|---|---|---|---|
| Summary board blending store and channels, pinned and custom tiles | Overview | Partial | `PinnedMetrics.jsx`, `ViewPresets` | Add/remove tiles, saved boards |
| First-party pixel | Sources / Signal | Partial | Signal collect, Shopify web pixel source (prd) | Install on a real store |
| Multi-touch attribution models (first, last, linear) | Attribution (new) | Missing | — | `AttributionModels.v1`: per-order touchpoints from Signal, model switch, coverage |
| Creative cockpit | Creatives | Partial | = Motion rows | — |
| AI chat on Summary and Attribution | Jarvis | Partial | Ask (dormant), Jarvis handoff | Ask from any screen with its data |
| Automations: scheduled reports and KPI alerts | Reviews | Partial | digest, alerts | Schedule settings |
| Post-purchase survey ("how did you hear") | Attribution | Missing | — | `SurveyResponses.v1` and a Shopify thank-you block |
| Cohorts / LTV, product analytics, web funnels | Products / Signal | Partial | `/api/customers/cohorts`, `/api/funnels`, products daily | Wire screens |
| MMM and incrementality | Attribution | Partial | `/api/experiments/analyse` (tests); no MMM | Incrementality screen now; MMM later |

### Northbeam → Attribution

| Feature | Destination | Status | Have | Needs |
|---|---|---|---|---|
| Sales attribution: channels, campaigns, ads in one view | Attribution | Partial | paid-media daily and entity-days | One table across channels with model switch |
| Attribution models (Linear, Clicks-Only, Clicks + Modeled Views, Clicks + Deterministic Views, First Touch) | Attribution | Missing | — | Clicks-only and linear from Signal first. Views need platform view data and stay unavailable |
| Metrics explorer (correlation between two metrics) | Overview | Built, broken | Goal 1 item | (Goal 1) |
| Product analytics in ads | Products | Partial | `/api/products/daily` | Ad-to-product view |
| Creative cards across channels | Creatives | Partial | creative library | Card view |
| Profit benchmarks against targets | Paid media | Partial | `/api/paid-media/pacing` | Target per channel, ad colouring |
| MMM+ | — | Missing | — | Later |

### Semrush → how the toolkits are organised

Semrush now sells purpose-built toolkits that a customer picks and pays for one by one, each with its own focused
navigation. Toolkits: SEO, Content, AI Visibility, Social, Advertising, Local, Traffic & Market, PR.

For the hybrid app this means:
- **Toolkit-style navigation:** group the 42 screens into toolkits: Measurement, Creative, Research, Finance,
  Decisions, Data & settings.
- **A toolkit switcher** in the top bar, so each toolkit has its own left navigation.
- **Toolkits on or off per plan,** using the existing `/api/entitlements`.

Status: **Missing** (the app groups screens, but not into switchable toolkits). Needs a
`toolkit` field on each route and entitlements per toolkit.

### Multiapp → what the hybrid app lacks

| Multiapp feature | Hybrid status | Action |
|---|---|---|
| Overview cards with sparklines, ranked insight feed | Partial (`BusinessIntelligenceHome`, `/api/feed/issues`) | Port sparklines and ranking |
| Click and scroll heat maps per page and per ad | Partial (`/api/signal/view`) | Port `signal.heatmap` screen |
| Finaloop transaction categorise UI, SKU margins with ad cost per SKU | Partial | Port UI and logic |
| Motion leaderboard, launch verdicts, snapshots | Partial (tools exist) | Port screens |
| Foreplay discovery, Spyder, swipe ratings | Partial | Port screens |
| MCP endpoint for Claude | Partial (external AI, prd MCP simulation) | Keep research's |
| Stand-in writer number check | Built (Jarvis return check) | — |
| Store packet import | Built (imports, manual data) | — |

## Build order for tomorrow (9 Dec)

Each step ships with fictional fixtures and tests. Steps 1–2 reuse backend that already exists.

1. **Wire backend that has no screen:**
   - Finance: cash and forecast, statements, break-even, founder snapshot, SKU margins.
   - Reviews: alerts, digest, suggestions into the decision inbox.
   - Products: cohorts, funnels.
2. **Motion parity screens:** launch report, leaderboard, retention, breakdowns, momentum, what to make next, share
   snapshot, tag glossary.
3. **Attribution screen (Triple Whale + Northbeam):**
   - Sales attribution table across channels, campaigns and ads.
   - Model switch: last click (platform), first touch, linear and clicks-only from Signal touchpoints. View-based
     models shown as unavailable.
   - Profit benchmark colouring.
4. **Foreplay parity:** discovery search, brand tracker (Spyder), swipe ratings and notes, share boards, transcripts.
5. **Finaloop gaps:** categorise review queue (with write), balance sheet, bank and payout matching queue, PO and
   demand plan.
6. **Toolkit navigation (Semrush-style)** and per-toolkit entitlements.
7. **Later:** post-purchase survey, scheduled reports, MMM, Amazon settlements.

Data correction starts only after these screens exist.

## Backend contracts needed from the research side

| Contract | For | Source |
|---|---|---|
| `AttributionModels.v1` | Attribution screen | Signal touchpoints per order; model param; coverage and unknowns kept |
| `CategoriseQueue.v1` (+ write) | Finance | `finance.categorise`; accept/override endpoint |
| `BalanceSheet.v1` | Finance | ledger statements |
| `DemandPlan.v1` | Products | `finance.demand_plan` |
| `Discovery.v1`, `CompetitorTracker.v1` | Competitors | `research.discover`, `research.track_competitors` |
| `CreativeReports.v1` (launch, leaderboard, retention, momentum, next) | Creatives | existing `creative.*` tools |
| `Suggestions.v1` | Decision inbox | `performance.budget_reallocation` |
| `Toolkits.v1` | Navigation | `/api/entitlements` extended |
| `SurveyResponses.v1` | Attribution (later) | new |

Thin GET wrappers over the existing tools are enough for most rows.

## Where the work goes and GitHub use

- **Branch:** `goal2/feature-parity` in `slayseason_research_v2`, cut from `release/one-app`. This is pending the
  research thread's yes. The branch stays clear of `goal1/working-screens`.
- **GitHub Actions:** `tests.yml` runs on every push and every pull request, two jobs each. To keep Actions use down:
  - run the suite locally before pushing;
  - push once per finished step, not per commit;
  - mark docs-only pushes `[skip ci]`;
  - open one pull request at the end, not one per step.

  Nothing is skipped that the step needs.
- **Data:** fictional data only on shared demos.

## Sources

- Triple Whale: https://www.triplewhale.com/pricing · https://www.triplewhale.com/whats-new ·
  https://www.triplewhale.com/blog/triple-whale-vs-northbeam.md · https://kb.triplewhale.com/en/collections/4048868-dashboard-guides
- Northbeam: https://docs.northbeam.io/docs/attribution-models · https://northbeam.io/submit-a-support-ticket ·
  https://www.northbeam.io/creative-analytics · https://northbeam.io/mmm-plus
- Semrush: https://www.semrush.com/news/402397-semrush-introduces-toolkits-a-smarter-ai-powered-all-in-one-platform-for-marketers/ ·
  https://www.semrush.com/kb/1011-subscriptions
- Finaloop, Motion, Foreplay, Marketer: the sources at the end of `docs/FEATURE_AUDIT.md` (read 5 Dec 2026)
- Hybrid app: `slayseason_research_v2` `prd/full-build` `bc801d4`: `frontend/src/private/product/productRoutes.js`,
  `docs/TOOL_MAP.md`, the `/api` routes
