# Feature audit: the five reference apps against this build

Sources: each vendor's own site and help centre, Shopify App Store listing, and G2, read on 5 Dec 2026 (links at
the end). Peripheral features (sign-in, seats, billing, onboarding, mobile apps, browser extensions) are left out
on purpose. Status: **Built** (works on the invented store), **Partial** (the shape is there, a real piece is
missing), **Not built**.

## Motion (creative analytics) → Creatives

| Feature | Status | Notes |
|---|---|---|
| Top-performing report, group, filter, sort by metric | Built | `motion.top_performing`; group by ad or any tag |
| Comparative analysis (hooks, formats, offers, creators) | Built | `motion.comparative` |
| Launch analysis | Built | `motion.launch_analysis`, with scale / test / cut verdicts |
| AI tagging and tag glossary | Partial | Glossary and all reports built; tags are seeded, not read from creatives by a model |
| Creative detail, video hook and hold rate, retention | Built | `motion.creative_detail` |
| Fatigue | Built | `motion.fatigue` |
| Leaderboard | Built | `motion.leaderboard`, hit rate by who made the ad |
| Snapshots / shareable reports with figures hidden | Built | `motion.snapshot_create`, view-only link |
| Insight: what to make next | Built | `motion.what_to_make_next` |
| AI tasks and agent chat | Partial | Covered by the one agent on a simulated model; untested against a live model |
| Real thumbnails and video playback | Not built | No assets on the invented store |
| TikTok, LinkedIn, YouTube connectors; Slack | Not built | Data model holds Meta, Google, TikTok rows |
| Beyond Motion | Built | Store ROAS and contribution after product costs on every creative |

## Finaloop (ecommerce accounting) → Finance

| Feature | Status | Notes |
|---|---|---|
| Real-time P&L with ecommerce breakdown | Built | `finaloop.pnl`, by month and by channel |
| Inventory and COGS, FIFO unit tracking | Built | FIFO layers per PO; `finaloop.inventory`, `finaloop.sku_margins` |
| Founder financial dashboard | Built | `finaloop.dashboard` |
| Payout and bank reconciliation | Built | `finaloop.reconciliation` (Shopify payouts); Amazon settlements not reconciled |
| Multi-channel sales (Shopify, Amazon) | Partial | Two channels modelled; no eBay, TikTok Shop, wholesale/EDI |
| Bank feed with categorisation and review | Built | `finaloop.transactions`, `finaloop.categorise` with keyword suggestions |
| Balance sheet, cash flow | Partial | Simplified; equity is a balancing figure, not a ledger |
| Double-entry general ledger, chart of accounts, journal entries | Not built | Needed before this can replace bookkeeping |
| Tax, sales tax, accountant service, history catch-up | Not built | Finaloop's service side; out of scope |
| QuickBooks / Xero sync | Not built | |
| Beyond Finaloop | Built | Ad spend allocated to SKU and size by each ad's own sales mix |

## Foreplay (ad research) → Research

| Feature | Status | Notes |
|---|---|---|
| Swipe File: save, tag, rate, note, boards | Built | `foreplay.swipe_*`, `foreplay.board_*` |
| Shareable boards | Built | View-only link |
| Discovery: search and filter an ad library | Partial | Full search and filters over an invented library of 236 ads; no real library |
| Spyder: track competitors, timeline, long-runners, top hooks, landing pages | Partial | Built over the invented library; no live scraping |
| Transcripts of video ads | Partial | Stored text; no speech-to-text |
| Lens: creative analytics and comparison | Built | `foreplay.lens` compares our mix to the field (own analytics live under Creatives) |
| Briefs: brand profile, script, storyboard, status, share | Built | `foreplay.brief_create`, hands off to Production |
| Emotional analysis filter | Partial | Seeded emotion tag |
| Chrome extension, mobile save, API, expert boards | Not built | |

## Cuttable (AI ad production) → Production

| Feature | Status | Notes |
|---|---|---|
| Brand setup / brand kit | Built | `cuttable.brand_kit`, editable, with banned and required phrases |
| Plan what to make from performance data | Built | `cuttable.plan`, also reads stock and fatigue |
| Batch generation with variations | Partial | Copy, storyboards, layouts, sizes, UTMs. **No image or video rendering** |
| On-brand check | Built | Every ad checked; approval blocked on issues |
| Edit: swap one piece | Built | `cuttable.edit` |
| Review and approve | Built | Owner only |
| Sizes for every placement | Partial | Size plan only; nothing is rendered |
| Publish to Meta | Partial | Package with names, budgets, URLs is prepared; nothing is published (by design) |
| Performance feedback loop | Built | `cuttable.learnings` |
| Catalogue to video, repurpose existing footage | Not built | Needs a generation model or templates |

## Marketer (marketing agent) → Marketing

| Feature | Status | Notes |
|---|---|---|
| One view of Shopify, Meta, Google (and Klaviyo) | Built | `marketer.overview` on invented data |
| Attribution: platform claims vs store | Built | `marketer.attribution` |
| Campaign and ad tree | Built | `marketer.campaigns` |
| Always-on monitoring / anomalies | Partial | `marketer.anomalies` on demand; no scheduler or alerts |
| Suggestions with data behind them | Built | `marketer.suggestions`, inside owner rules |
| Approvals before anything changes | Built | `marketer.actions`, `marketer.action_decide` |
| Launch and manage campaigns, automatic budget allocation | Not built | Deliberately read-only on platforms |
| AI agent you can talk to | Partial | The one agent on a simulated model; untested on a live model |
| Weekly recap | Built | `marketer.weekly_recap` |
| Ad creative generation (their Ember), financing | Not built here | Creative covered by Production |
| Slack, Snapchat, Microsoft, LinkedIn connectors | Not built | |

## Pixel and heat maps (own)

| Feature | Status | Notes |
|---|---|---|
| Shopify custom pixel (page view, add to cart, checkout, purchase) | Partial | Code written to Shopify's Web Pixels API; **not installed on a real store** |
| Theme heat-map script (clicks, scroll) | Built | Recorded a real view and click from the demo page in a browser |
| Click heat map, scroll reach, dead clicks, per-ad filter | Built | `signal.heatmap` |
| Funnel, pages, behaviour by ad | Built | `signal.funnel`, `signal.pages`, `signal.by_ad` |
| Pixel health and install guide | Built | `signal.health`, `signal.install` |
| Share the pixel read-only, revoke | Built | `signal.share_create` |
| Session recordings, consent-banner integration, server-side events | Not built | |

## Sources

- Motion: https://motionapp.com/llm-info · https://motionapp.com/faq · https://help.motionapp.com/en/collections/6190101-motion-features
- Finaloop: https://apps.shopify.com/finaloop · https://www.g2.com/products/finaloop
- Foreplay: https://help.foreplay.co/articles/9877831-wtf-is-foreplay · https://www.foreplay.co
- Cuttable: https://intercom.help/cuttable/en/articles/12301921-what-is-cuttable · https://martechedge.com/news/cuttable-expands-ai-advertising-platform-to-connect-ad-creation-with-performance-data
- Marketer: https://www.marketer.com/ai-agent · https://www.marketer.com/features/suggestions · https://www.marketer.com/solutions/enterprise
