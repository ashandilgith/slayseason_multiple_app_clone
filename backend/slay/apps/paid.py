"""Paid Media V1 (Leo's 9 Dec decision): for a month, the store's own sales beside what Meta, Google and TikTok each
report, kept apart and never added together as store sales; the store's channel credit under a named attribution
model; coverage marked wherever a platform did not report; and any campaign traced day by day.

A day with spend but no purchase report is "not reported", not zero. Any period that contains one withholds CPA and
ROAS for that platform or campaign and says how many days are missing.
"""
from datetime import date, timedelta

from .. import db, journeys
from ..registry import tool, div, pct, money, today

PLATFORMS = ("meta", "google", "tiktok")


def _months():
    rows = db.q("SELECT DISTINCT substr(date,1,7) m FROM orders ORDER BY 1")
    return [r["m"] for r in rows]


def _bounds(month):
    y, m = map(int, month.split("-"))
    s = date(y, m, 1)
    e = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1))
    first = db.one("SELECT MIN(date) d FROM orders")["d"]
    last = today().isoformat()
    return max(s.isoformat(), first), min(e.isoformat(), last), (s.isoformat() < first or e.isoformat() > last)


def _gaps(s, e):
    return {(g["ad_id"], g["date"]): g["reason"] for g in db.q("SELECT * FROM report_gaps WHERE date BETWEEN ? AND ?", (s, e))} \
        if db.one("SELECT name FROM sqlite_master WHERE name='report_gaps'") else {}


def _coverage(rows, gaps):
    """rows: ad_daily rows with ad_id, date, spend, purchases, revenue. Returns reported totals and coverage."""
    spend_days, missing_days, purchases, value, spend = set(), set(), 0, 0.0, 0.0
    for r in rows:
        spend += r["spend"]
        if r["spend"] > 0:
            spend_days.add(r["date"])
        if (r["ad_id"], r["date"]) in gaps:
            if r["spend"] > 0:
                missing_days.add(r["date"])
        else:
            purchases += r["purchases"]
            value += r["revenue"]
    complete = not missing_days
    return {"spend": round(spend, 2), "days_with_spend": len(spend_days), "days_not_reported": len(missing_days),
            "missing_dates": sorted(missing_days), "coverage_pct": pct(len(spend_days) - len(missing_days), len(spend_days)),
            "reported_purchases": purchases, "reported_value": round(value, 2), "complete": complete,
            "cpa": div(spend, purchases) if complete and purchases else None,
            "roas": div(value, spend) if complete and spend else None,
            "withheld": None if complete else f"CPA and ROAS withheld: {len(missing_days)} day(s) with spend have no purchase report"}


@tool("paid.monthly", "Paid Media for one month: Shopify store sales and orders; Meta, Google and TikTok each with spend, "
      "their own reported purchases and value, and coverage (days with spend but no report are marked, and CPA and "
      "ROAS withheld); the sum of platform claims shown apart from store sales, never added to them; and the store's "
      "channel credit under a named attribution model.",
      {"month": {"type": "string", "description": "YYYY-MM"}, "model": {"type": "string"}})
def monthly(month=None, model="last_click"):
    months = _months()
    month = month if month in months else months[-1]
    s, e, partial = _bounds(month)
    gaps = _gaps(s, e)
    shop = db.one("""SELECT COUNT(*) n, COALESCE(SUM(gross-discount-refund+shipping_charged),0) ns FROM orders
                     WHERE channel='shopify' AND date BETWEEN ? AND ?""", (s, e))
    allch = db.one("SELECT COALESCE(SUM(gross-discount-refund+shipping_charged),0) ns FROM orders WHERE date BETWEEN ? AND ?", (s, e))
    plats = []
    for p in PLATFORMS:
        rows = db.q("""SELECT d.ad_id, d.date, d.spend, d.purchases, d.revenue FROM ad_daily d JOIN ads a ON a.id=d.ad_id
                       WHERE a.platform=? AND d.date BETWEEN ? AND ?""", (p, s, e))
        if rows:
            plats.append({"platform": p} | _coverage(rows, gaps))
    claims = round(sum(x["reported_value"] for x in plats), 2)
    credit, cov, model_name = [], None, None
    from . import measure
    if journeys.available():
        model = model if model in measure.MODELS and model != "platform" else "last_click"
        cr, un, touched, n = measure._credit(model, s, e, "channel", 7)
        credit = sorted([{"channel": k, "orders": round(v["orders"], 1), "revenue": round(v["revenue"], 2)} for k, v in cr.items()],
                        key=lambda r: -r["revenue"])
        cov = {"orders": n, "with_a_tracked_visit": touched, "unattributed_orders": un["orders"]}
        model_name = measure.MODELS[model]
    else:
        model = "last_click"
        model_name = "Last click from the order's own UTM source (no visit journeys in this workspace)"
        credit = [{"channel": r["source"] or "unknown", "orders": r["n"], "revenue": round(r["rev"], 2)} for r in db.q(
            """SELECT source, COUNT(*) n, SUM(gross-discount-refund+shipping_charged) rev FROM orders
               WHERE channel='shopify' AND date BETWEEN ? AND ? GROUP BY 1 ORDER BY rev DESC""", (s, e))]
    incomplete = [x["platform"] for x in plats if not x["complete"]]
    return {"month": month, "months": months, "window": [s, e], "partial_month": partial,
            "store": {"shopify_net_sales": round(shop["ns"], 2), "shopify_orders": shop["n"], "all_channels_net_sales": round(allch["ns"], 2)},
            "platforms": plats,
            "platform_claims": {"sum_of_reported_value": claims, "times_store_sales": div(claims, shop["ns"]),
                                "note": "Each platform counts the same orders as its own, so these claims overlap. They are shown for "
                                        "comparison and are never added to store sales."},
            "credit": {"model": model, "model_name": model_name, "rows": credit, "coverage": cov},
            "models": {k: v for k, v in measure.MODELS.items() if k != "platform"},
            "headline": f"{month}: Shopify net sales {money(shop['ns'])} from {shop['n']} orders. Platforms claim {money(claims)} between them "
                        f"({div(claims, shop['ns'])}x store sales, overlapping)."
                        + (f" Coverage incomplete for {', '.join(incomplete)}: CPA and ROAS withheld there." if incomplete else " Every spend day reported.")
                        + (" Partial month." if partial else "")}


@tool("paid.campaigns", "Campaigns that ran in a month, by platform, with spend, reported purchases and coverage, to pick "
      "one for a daily trace.", {"month": {"type": "string"}, "platform": {"type": "string"}})
def campaigns(month=None, platform=None):
    months = _months()
    month = month if month in months else months[-1]
    s, e, _ = _bounds(month)
    gaps = _gaps(s, e)
    out = []
    for c in db.q("SELECT * FROM campaigns WHERE (? IS NULL OR platform=?) ORDER BY platform, name", (platform, platform)):
        rows = db.q("""SELECT d.ad_id, d.date, d.spend, d.purchases, d.revenue FROM ad_daily d JOIN ads a ON a.id=d.ad_id
                       WHERE a.campaign_id=? AND d.date BETWEEN ? AND ?""", (c["id"], s, e))
        if rows and sum(r["spend"] for r in rows) > 0:
            out.append({"id": c["id"], "platform": c["platform"], "name": c["name"], "objective": c["objective"]} | _coverage(rows, gaps))
    out.sort(key=lambda r: -r["spend"])
    return {"month": month, "rows": out, "headline": f"{len(out)} campaigns ran in {month}; "
            f"{sum(1 for r in out if not r['complete'])} with days not reported"}


@tool("paid.campaign_trace", "One campaign day by day for a month: spend, impressions, clicks, the platform's reported "
      "purchases and value (blank and marked on days it did not report), and the store orders tagged to the campaign; "
      "period CPA and ROAS only when every spend day was reported.",
      {"campaign_id": {"type": "integer"}, "month": {"type": "string"}})
def campaign_trace(campaign_id=None, month=None):
    months = _months()
    month = month if month in months else months[-1]
    c = db.one("SELECT * FROM campaigns WHERE id=?", (campaign_id,)) if campaign_id else None
    if not c:
        return {"headline": "Pick a campaign (paid.campaigns lists them)", "rows": []}
    s, e, _ = _bounds(month)
    gaps = _gaps(s, e)
    raw = db.q("""SELECT d.ad_id, d.date, d.spend, d.impressions, d.clicks, d.purchases, d.revenue FROM ad_daily d
                  JOIN ads a ON a.id=d.ad_id WHERE a.campaign_id=? AND d.date BETWEEN ? AND ?""", (c["id"], s, e))
    store = {r["date"]: r for r in db.q("""SELECT date, COUNT(*) n, SUM(gross-discount-refund+shipping_charged) rev FROM orders
                                           WHERE utm_campaign=? AND date BETWEEN ? AND ? GROUP BY date""", (c["name"], s, e))}
    days = {}
    for r in raw:
        d = days.setdefault(r["date"], {"date": r["date"], "spend": 0.0, "impressions": 0, "clicks": 0, "purchases": 0,
                                        "value": 0.0, "not_reported": False, "reason": None})
        d["spend"] += r["spend"]
        d["impressions"] += r["impressions"]
        d["clicks"] += r["clicks"]
        g = gaps.get((r["ad_id"], r["date"]))
        if g and r["spend"] > 0:
            d["not_reported"], d["reason"] = True, g
        elif not g:
            d["purchases"] += r["purchases"]
            d["value"] += r["revenue"]
    rows = []
    for dte in sorted(days):
        d = days[dte]
        st = store.get(dte, {})
        rows.append({"date": dte, "spend": round(d["spend"], 2), "impressions": d["impressions"], "clicks": d["clicks"],
                     "reported_purchases": None if d["not_reported"] else d["purchases"],
                     "reported_value": None if d["not_reported"] else round(d["value"], 2),
                     "cpa": None if d["not_reported"] else div(d["spend"], d["purchases"]),
                     "store_tagged_orders": st.get("n", 0), "store_tagged_revenue": round(st.get("rev", 0) or 0, 2),
                     "status": "not reported" if d["not_reported"] else "reported", "reason": d["reason"]})
    tot = _coverage(raw, gaps)
    return {"campaign": c, "month": month, "rows": rows, "totals": tot,
            "store_tagged": {"orders": sum(r["store_tagged_orders"] for r in rows), "revenue": round(sum(r["store_tagged_revenue"] for r in rows), 2)},
            "headline": f"{c['platform']} · {c['name']}, {month}: {money(tot['spend'])} spend, {tot['reported_purchases']} purchases reported"
                        + (f" ({tot['withheld']})" if tot["withheld"] else f", CPA {money(tot['cpa']) if tot['cpa'] else 'n/a'}")
                        + f"; the store tagged {sum(r['store_tagged_orders'] for r in rows)} orders to it"}
