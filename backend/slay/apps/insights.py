"""Insights: the SlaySeason view. One overview and one ranked feed built from the five app modules.

Nothing is computed here that the modules do not already compute; this reads their results and orders them by
what matters to the owner (money at stake first).
"""
from .. import db, metrics
from ..registry import tool, window, prev_window, div, pct, money
from . import finaloop, foreplay, marketer, motion, signal


def _series(sql, p):
    return [round(r["v"] or 0, 2) for r in db.q(sql, p)]


@tool("insights.business_overview", "Business overview cards with a daily series each: Shopify net sales, orders, "
      "total sales, ad spend per platform as each platform reports it, and derived figures (net sales per order, "
      "blended ad spend, MER, contribution after ads), each against the previous period.", dates=True)
def business_overview(start=None, end=None):
    s, e = window(start, end)
    ps, pe = prev_window(s, e)
    w = "channel='shopify' AND date BETWEEN ? AND ?"
    cur, prev = metrics.orders_sum(s, e, "channel='shopify'"), metrics.orders_sum(ps, pe, "channel='shopify'")
    allc, allp = metrics.orders_sum(s, e), metrics.orders_sum(ps, pe)
    sp, spp = metrics.ad_spend(s, e), metrics.ad_spend(ps, pe)
    tot, totp = sum(v["spend"] for v in sp.values()), sum(v["spend"] for v in spp.values())
    ch = lambda a, b: pct(a - b, abs(b)) if b else None
    card = lambda key, label, value, previous, kind, note, series=None, low_good=False: {
        "key": key, "label": label, "value": value, "previous": previous, "change_pct": ch(value, previous) if value is not None and previous else None,
        "kind": kind, "note": note, "series": series or [], "low_good": low_good}
    sales = [
        card("net_sales", "Net sales", cur["net_revenue"], prev["net_revenue"], "money", "After discounts and refunds · Shopify",
             _series(f"SELECT SUM(gross-discount-refund+shipping_charged) v FROM orders WHERE {w} GROUP BY date ORDER BY date", (s, e))),
        card("orders", "Orders", cur["orders"], prev["orders"], "num", "Reported by Shopify",
             _series(f"SELECT COUNT(*) v FROM orders WHERE {w} GROUP BY date ORDER BY date", (s, e))),
        card("total_sales", "Total sales, all channels", allc["net_revenue"], allp["net_revenue"], "money", "Shopify and Amazon",
             _series("SELECT SUM(gross-discount-refund+shipping_charged) v FROM orders WHERE date BETWEEN ? AND ? GROUP BY date ORDER BY date", (s, e))),
    ]
    spend = [card(f"{p}_spend", f"{p.title()} spend", round(sp.get(p, {}).get("spend", 0), 2), round(spp.get(p, {}).get("spend", 0), 2),
                  "money", "Amount spent, as the platform reports it",
                  _series("SELECT SUM(d.spend) v FROM ad_daily d JOIN ads a ON a.id=d.ad_id WHERE a.platform=? AND d.date BETWEEN ? AND ? GROUP BY d.date ORDER BY d.date", (p, s, e)),
                  low_good=True) for p in ("meta", "google", "tiktok")]
    contrib = lambda o, t: round(o["net_revenue"] - o["cogs"] - o["fulfilment"] - o["fees"] - t, 2)
    derived = [
        card("aov", "Net sales per order", div(cur["net_revenue"], cur["orders"]), div(prev["net_revenue"], prev["orders"]), "money", "Net sales ÷ orders"),
        card("ad_spend", "Blended ad spend", round(tot, 2), round(totp, 2), "money", "Meta + Google + TikTok", low_good=True),
        card("mer", "MER", div(allc["net_revenue"], tot), div(allp["net_revenue"], totp), "x", "Total sales ÷ ad spend"),
        card("contribution", "Contribution after ads", contrib(allc, tot), contrib(allp, totp), "money", "After product costs, fulfilment, fees and ads"),
        card("contribution_pct", "Contribution margin", pct(contrib(allc, tot), allc["net_revenue"]), pct(contrib(allp, totp), allp["net_revenue"]), "pct", "Contribution ÷ total sales"),
        card("new_customers", "New customers", cur["new_customers"], prev["new_customers"], "num", "First-time Shopify buyers"),
    ]
    return {"window": [s, e], "previous_window": [ps, pe], "store": db.kv_get("store"), "sales": sales, "spend": spend,
            "derived": derived, "sources": sources()["rows"],
            "headline": f"Net sales {money(cur['net_revenue'])} ({ch(cur['net_revenue'], prev['net_revenue']):+}% vs previous period), "
                        f"MER {div(allc['net_revenue'], tot)}, contribution margin {pct(contrib(allc, tot), allc['net_revenue'])}%"}


@tool("insights.sources", "Data sources and their state: which feeds are present, how fresh, and how many rows.")
def sources():
    t = db.kv_get("today")
    rows = []
    for name, sql, kind in (
            ("Shopify orders", "SELECT COUNT(*) n, MAX(date) d FROM orders WHERE channel='shopify'", "invented"),
            ("Amazon orders", "SELECT COUNT(*) n, MAX(date) d FROM orders WHERE channel='amazon'", "invented"),
            ("Meta ads", "SELECT COUNT(*) n, MAX(d.date) d FROM ad_daily d JOIN ads a ON a.id=d.ad_id WHERE a.platform='meta'", "invented"),
            ("Google ads", "SELECT COUNT(*) n, MAX(d.date) d FROM ad_daily d JOIN ads a ON a.id=d.ad_id WHERE a.platform='google'", "invented"),
            ("TikTok ads", "SELECT COUNT(*) n, MAX(d.date) d FROM ad_daily d JOIN ads a ON a.id=d.ad_id WHERE a.platform='tiktok'", "invented"),
            ("Email (Klaviyo-style)", "SELECT COUNT(*) n, MAX(date) d FROM email_daily", "invented"),
            ("Bank and card feed", "SELECT COUNT(*) n, MAX(date) d FROM bank_txn", "invented"),
            ("Stock layers and purchase orders", "SELECT COUNT(*) n, MAX(received) d FROM fifo_layers", "invented"),
            ("Competitor ad library", "SELECT COUNT(*) n, MAX(last_seen) d FROM comp_ads", "invented"),
            ("Signal pixel", "SELECT COUNT(*) n, MAX(date) d FROM signal_events", "pixel (seeded visits plus any live events)")):
        r = db.one(sql)
        rows.append({"source": name, "rows": r["n"], "latest": r["d"], "state": "available" if r["n"] else "missing", "kind": kind})
    return {"as_of": t, "rows": rows, "headline": f"{sum(1 for r in rows if r['state'] == 'available')}/{len(rows)} sources available; "
            + ("loaded from an imported packet, no live connections" if (db.kv_get("workspace") or {}).get("source") == "import" else "all are invented test data, no live connections")}


@tool("insights.feed", "The ranked insight feed across the whole business: risks and opportunities from finance, "
      "products, stock, paid media, attribution, creatives, competitors and the storefront, each with the evidence, "
      "the money at stake where known, the suggested action and the tool it came from. Optional area filter: "
      "finance, products, paid_media, creatives, competitors, storefront.", {"area": {"type": "string"}}, dates=True)
def feed(area=None, start=None, end=None):
    s, e = window(start, end)
    out = []

    def add(area_, kind, title, detail, action, source, impact=None, go=None):
        out.append({"area": area_, "kind": kind, "title": title, "detail": detail, "action": action, "source": source,
                    "impact": round(impact, 2) if impact is not None else None, "go": go or area_})

    # finance: what moved the margin
    p = finaloop.pnl("month")
    cols = list(p["columns"])
    if len(cols) >= 2:
        a, b = p["columns"][cols[-2]], p["columns"][cols[-1]]
        d = b["contribution_margin_pct"] - a["contribution_margin_pct"]
        moves = sorted(((-100 * b[k] / b["net_revenue"] + 100 * a[k] / a["net_revenue"], k) for k in
                        ("discounts", "refunds", "cogs", "fulfilment", "merchant_fees", "ad_spend")), reverse=True)
        top = ", ".join(f"{k.replace('_', ' ')} {v:+.1f} pts" for v, k in moves[:2])
        add("finance", "risk" if d < -1 else "opportunity" if d > 1 else "info",
            f"Contribution margin {'fell' if d < 0 else 'rose'} {abs(d):.1f} points, {cols[-2]} to {cols[-1]}",
            f"{a['contribution_margin_pct']}% to {b['contribution_margin_pct']}% of net revenue. Biggest cost movers as a share of revenue: {top}.",
            "Check the lines that moved in the P&L by month.", "finaloop.pnl", abs(d) / 100 * b["net_revenue"] if d < 0 else None)
    r = finaloop.reconciliation()
    for i in r["issues"]:
        add("finance", "risk", f"Payout {i['status']} for sales on {i['sales_date']}",
            f"Expected {money(i['expected'])}; bank shows {money(i['payout']) if i['payout'] else 'nothing'}.",
            "Raise it with Shopify Payments and check for chargebacks.", "finaloop.reconciliation",
            i["expected"] if i["status"] == "missing" else abs(i["difference"]))
    tx = finaloop.transactions(needs_review=True)
    if tx["to_review"]:
        add("finance", "info", f"{tx['to_review']} bank lines need a category", tx["headline"] + ". They sit outside the P&L until filed.",
            "File them in the bank feed.", "finaloop.transactions")
    # products and stock
    m = finaloop.sku_margins("sku", s, e)
    for row in m["rows"]:
        if row["contribution"] < 0:
            add("products", "risk", f"{row['key']} loses money after ads", f"{money(row['contribution'])} contribution on {money(row['net_revenue'])} "
                f"net revenue ({row['contribution_margin_pct']}%), refund rate {row['refund_rate_pct']}%.",
                "Stop advertising it on its own, raise the price or sell it only as an add-on.", "finaloop.sku_margins", -row["contribution"])
    best = m["rows"][0]
    add("products", "opportunity", f"{best['key']} is the profit engine", f"{money(best['contribution'])} contribution at {best['contribution_margin_pct']}% "
        f"margin, {money(best['contribution_per_unit'])} per unit.", "Protect its stock and give it more creative.", "finaloop.sku_margins", best["contribution"])
    sz = finaloop.sku_margins("variant", s, e)["rows"]
    if len(sz) > 1:
        add("products", "info", f"Best size: {sz[0]['key']}; weakest: {sz[-1]['key']}", f"{sz[0]['key']} earns {money(sz[0]['contribution_per_unit'])} per unit "
            f"against {money(sz[-1]['contribution_per_unit'])} for {sz[-1]['key']}.", "Lead ads and product pages with the best size.", "finaloop.sku_margins")
    for row in finaloop._inventory():
        if row["status"] in ("reorder now", "stockout before next delivery"):
            lost = row["sold_per_day_28d"] * max(0, (row["lead_days"] if not row["next_eta"] else 9) - (row["days_of_cover"] or 0))
            price = db.one("SELECT price FROM products WHERE sku=?", (row["sku"],))["price"]
            add("products", "risk", f"{row['sku']}: {row['status']}", f"{row['on_hand']} units, {row['days_of_cover']:.0f} days of cover at "
                f"{row['sold_per_day_28d']} a day" + (f"; next delivery {row['next_eta']}." if row["next_eta"] else f"; lead time {row['lead_days']} days, nothing on order."),
                "Reorder now and ease ad spend on it until stock lands.", "finaloop.inventory", lost * price)
        elif row["status"] == "overstocked":
            add("products", "info", f"{row['sku']} is overstocked", f"{row['days_of_cover']:.0f} days of cover; {money(row['cash_tied_up_over_90d'])} of cash sits in stock beyond 90 days.",
                "Bundle it or run it as a free-gift offer.", "finaloop.inventory", row["cash_tied_up_over_90d"])
    # paid media
    at = marketer.attribution(start=s, end=e)
    if at.get("unknown"):
        add("paid_media", "risk", "Ad platforms' claims cannot be checked against orders", at["headline"], at["advice"], "marketer.attribution")
    else:
        worst = max(at["rows"][:3], key=lambda x: x["over_claim_pct"] or 0)
        add("paid_media", "risk", f"{worst['source'].title()} claims {worst['over_claim_pct']}% more purchases than the store saw",
            f"Platform ROAS {worst['platform_roas']} against store ROAS {worst['store_roas']}. Together, platforms and email claim "
            f"{at['claims_vs_actual_pct']}% of Shopify revenue; {at['untagged_share_pct']}% arrives untagged.",
            "Judge budgets on store ROAS and contribution, not platform ROAS.", "marketer.attribution")
    for sg in marketer.suggestions()["rows"][:3]:
        add("paid_media", "opportunity" if sg["kind"] == "scale_budget" else "risk", sg["title"], sg["why"],
            "Send to approvals." if sg["kind"] != "refresh_creative" else "Brief a replacement.", "marketer.suggestions", sg["impact_14d"])
    g = marketer.goals()
    if g["budget_used_pct"] and g["budget_used_pct"] > g["month_elapsed_pct"] + 5:
        add("paid_media", "risk", "Ad spend is ahead of the monthly budget", g["headline"] + ".", "Trim the weakest campaigns first.", "marketer.goals",
            g["month_to_date_spend"] - g["goals"]["monthly_ad_budget"] * g["month_elapsed_pct"] / 100)
    for an in [x for x in marketer.anomalies()["rows"] if x["severity"] == "bad"][:2]:
        add("paid_media", "risk", f"{an['where'].title()} {an['metric']} {an['change_pct']:+}% this week", f"{an['last_7d']} against {an['prior_21d_avg']} "
            f"over the prior three weeks. Likely driver: {an['likely_driver']}.", "Open the anomaly watch.", "marketer.anomalies")
    # creatives
    nx = motion.what_to_make_next(s, e)
    for x in nx["make_more"][:2]:
        add("creatives", "opportunity", f"{x['dimension'].title()} '{x['value'].replace('_', ' ')}' beats the account by {x['vs_account_pct']}%",
            f"Store ROAS {x['store_roas']} across {x['ads']} ads and {money(x['spend'])} spend; contribution {money(x['contribution'])}.",
            "Brief more ads with it.", "motion.what_to_make_next", x["contribution"])
    for x in nx["stop"][:2]:
        add("creatives", "risk", f"{x['dimension'].title()} '{x['value'].replace('_', ' ')}' is losing money", f"Contribution {money(x['contribution'])} on "
            f"{money(x['spend'])} spend across {x['ads']} ads (store ROAS {x['store_roas']}).", "Stop making it; move the budget to the winners.",
            "motion.what_to_make_next", -x["contribution"] if x["contribution"] < 0 else None)
    ft = motion.fatigue()
    if ft["rows"]:
        add("creatives", "risk", f"{len(ft['rows'])} live ads are fatiguing", ft["headline"] + f". Worst: {ft['rows'][0]['name']} (CTR down {ft['rows'][0]['drop_pct']}%).",
            "Replace them in the next production batch.", "motion.fatigue", sum(x["spend_last_7d"] for x in ft["rows"]))
    la = motion.launch_analysis(14)
    sc = [x for x in la["rows"] if x["verdict"] == "scale"]
    if sc:
        add("creatives", "opportunity", f"{len(sc)} new ads are ready to scale", f"Best: {sc[0]['name']} at store ROAS {sc[0]['store_roas']} on {money(sc[0]['spend'])}.",
            "Raise their budgets within your step limit.", "motion.launch_analysis")
    # competitors
    ln = foreplay.lens(s, e)
    if ln["gaps"]:
        add("competitors", "opportunity", "Themes the field leans on that we barely run", "; ".join(ln["gaps"][:4]) + f". Based on {ln['field_ads']} competitor ads running 30+ days.",
            "Test the top gap with two ads.", "foreplay.lens")
    sb = foreplay.spyder_brands()
    add("competitors", "info", "Competitor launch activity", sb["headline"] + ".", "Open the brand to see its new tests.", "foreplay.spyder_brands")
    # storefront
    fn = signal.funnel(start=s, end=e)
    add("storefront", "info", "Storefront funnel", fn["headline"] + ".", "Open the heat map for the busiest page.", "signal.funnel")
    dead = [pg for pg in signal.pages(s, e)["rows"] if (pg["dead_click_pct"] or 0) >= 7]
    if dead:
        w = max(dead, key=lambda pg: pg["dead_clicks"])
        add("storefront", "risk", f"{w['dead_click_pct']}% of clicks on {w['page']} hit nothing", f"{w['dead_clicks']} dead clicks from {w['visits']:,} visits: "
            f"people tap things that look clickable and are not. {len(dead)} pages are above 7%.", "Make the tapped images and labels links, or restyle them.", "signal.pages")
    ba = signal.by_ad(start=s, end=e)
    weak = [x for x in ba["rows"] if ba["average_atc_rate"] and (x["atc_rate"] or 0) < ba["average_atc_rate"] * 0.6]
    if weak:
        add("storefront", "risk", f"{len(weak)} ads send visitors who rarely add to cart", f"e.g. {weak[0]['ad']}: {weak[0]['atc_rate']}% add to cart against "
            f"{ba['average_atc_rate']}% average.", "Check that the ad's promise matches its landing page.", "signal.by_ad")
    order = {"risk": 0, "opportunity": 1, "info": 2}
    out.sort(key=lambda x: (order[x["kind"]], -(x["impact"] or 0)))
    if area:
        out = [x for x in out if x["area"] == area]
    n = {k: sum(1 for x in out if x["kind"] == k) for k in order}
    top = out[0] if out else None
    return {"window": [s, e], "rows": out, "counts": n,
            "headline": f"{n['risk']} risks, {n['opportunity']} opportunities. Top: {top['title']}" + (f" ({money(top['impact'])} at stake)" if top and top["impact"] else "") if top else "No insights"}


@tool("insights.daily", "Daily performance table: per day net sales, orders, ad spend by platform, MER and "
      "contribution after ads.", dates=True)
def daily(start=None, end=None):
    s, e = window(start, end)
    rows = db.q("""SELECT date, COUNT(*) orders, ROUND(SUM(gross-discount-refund+shipping_charged),2) net_sales,
                   ROUND(SUM(gross-discount-refund+shipping_charged-cogs-shipping_cost-fees),2) before_ads
                   FROM orders WHERE date BETWEEN ? AND ? GROUP BY date ORDER BY date""", (s, e))
    sp = {}
    for r in db.q("""SELECT d.date, a.platform, SUM(d.spend) v FROM ad_daily d JOIN ads a ON a.id=d.ad_id
                     WHERE d.date BETWEEN ? AND ? GROUP BY 1,2""", (s, e)):
        sp.setdefault(r["date"], {})[r["platform"]] = round(r["v"], 2)
    for r in rows:
        d = sp.get(r["date"], {})
        r.update(meta_spend=d.get("meta", 0), google_spend=d.get("google", 0), tiktok_spend=d.get("tiktok", 0))
        r["ad_spend"] = round(sum(d.values()), 2)
        r["mer"] = div(r["net_sales"], r["ad_spend"])
        r["contribution"] = round(r.pop("before_ads") - r["ad_spend"], 2)
    best = max(rows, key=lambda r: r["contribution"])
    worst = min(rows, key=lambda r: r["contribution"])
    return {"window": [s, e], "rows": rows, "headline": f"Best day {best['date']} ({money(best['contribution'])} contribution), "
            f"weakest {worst['date']} ({money(worst['contribution'])})"}
