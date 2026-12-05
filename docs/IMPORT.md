# Import path: load a store packet into a clean workspace

No database editing. Three ways, all doing the same thing:

| Way | How |
|---|---|
| In the app | **Workspace** (on `main`) or **Data & sources > Workspace** (on `slayseason-ui`): choose the packet .zip. "Reset to demo store" goes back to Doodle Den. |
| HTTP | `POST /api/workspace/import?name=Optional%20Name` with the zip as the request body. `POST /api/workspace/reset`. `GET /api/workspace` shows what is loaded and the last import report. |
| Command line | From `backend/`: `python -m slay.importer path/to/packet-folder-or.zip` and `python -m slay.importer --reset`. |

On the hosted test site these sit behind the site password. They are not agent tools: Jarvis cannot import or reset.

Importing **replaces** the whole workspace: orders, ads, briefs, approvals, saved questions and pixel events are cleared
first, so answers from one store can never mix with another. A packet that cannot be read restores the demo store.
On the free host the workspace also returns to the demo store whenever the server restarts.

## The packet

A folder or .zip, the same layout the research build takes. Files are found by name anywhere in the zip.

| File | Needed | Read from it |
|---|---|---|
| `shopify_orders_export.csv` | yes | Name, Created at, Financial Status, Cancelled at, Lineitem quantity / price / sku, Discount Code, Discount Amount, Shipping, Taxes, Refunded Amount, Source, Customer ID or Email |
| `shopify_products_export.csv` | yes | Handle, Title, Option1 Value, Variant SKU, Variant Price, Cost per item, Variant Inventory Qty |
| `shopify_sales_over_time.csv` | no | Used only to check the import against Shopify's own daily totals |
| `meta_ads_export*.csv` | no | Day, Campaign name, Ad name, Ad ID, Delivery status, Amount spent (USD), Impressions, Link clicks, Purchases, Purchases conversion value, video plays |
| `google_ads_campaign_report.csv` | no | Day, Campaign, Campaign type, Cost, Impr., Clicks, Conversions, Conv. value (title lines above the header are skipped) |
| `meta_ad_library_competitors.csv` | no | Library ID, Page name, delivery start and stop, body, link title |
| `ad_copy.csv` | no | Ad ID, Headline, Primary text, Format, Video length (s), Made by, Product, Launched |
| `shipping_invoices.csv` | no | month, orders_shipped, amount_usd, pick_pack_per_order, payment_fee_pct, payment_fee_fixed |
| `suppliers.csv` | no | sku, lead_time_days, open_po_qty, open_po_eta |
| `brand_kit.json`, `goals.json` | no | name, tone, banned_words; target_meta_cpa, max_weekly_budget_shift_pct |

`GET /api/workspace/sample-packet.zip` downloads the current workspace in this format, as a template.
Other files (for example `questions.json`, `export_log.json`) are listed in the report as ignored and never read.

## How each figure is derived

- **Orders:** one per `Name`. Voided, pending and cancelled-without-refund orders are left out. Gross = sum of line
  price x quantity; discount = Discount Amount; refund = Refunded Amount; day = the date in `Created at` as written.
- **Product cost:** `Cost per item` x quantity (one cost per SKU; a packet has no purchase history for FIFO layers).
- **Fulfilment:** that month's invoice amount / orders shipped + pick and pack, per order. **Payment fees:** the
  invoice file's percentage and fixed fee on the order total.
- **New customer:** the first order seen for a Customer ID (or Email) in the packet. Customers who bought before the
  packet starts look new.
- **Break-even ROAS:** 1 / (1 - variable cost share of net revenue), from the imported orders.

## The import report

Returned by the import and shown in the app: rows loaded, files used and ignored, warnings, and the Shopify check
(days where orders, gross sales and discounts match Shopify's own report; refund totals side by side).

## What a packet cannot give, and how the app says so

- **No ad tags on orders.** Per-ad, per-campaign and per-channel "store" figures fall back to platform-reported
  purchases and the store's average cost ratio. Every affected result carries `attribution_basis`, the headline is
  marked, and Jarvis prints it as a limit. Attribution and tracking questions answer "Unknown" first.
- **No hook or angle tags.** Imported ads are `untagged` on those; format, offer, maker and product come from
  `ad_copy.csv`.
- **No TikTok, email, bank or pixel files in this format.** Those screens are empty; reconciliation says there is no
  bank feed.
- **Time zones.** Ad accounts may report in a different zone from the store; days are joined as written.

## Checked

- A demo-store round trip (export as packet, import, compare): order count, gross sales and discounts identical, all
  90 days match, every read tool answers. In `tests/test_all.py`.
- A research-format fictional packet (not stored in this repository): 3,301 orders loaded in under a second; all 92
  days matched Shopify's daily report on orders, gross sales and discounts; refunds differed by $129 in total
  ($8,605.60 imported against $8,476.60 reported), cause not yet traced.
