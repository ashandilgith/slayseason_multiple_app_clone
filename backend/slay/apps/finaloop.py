"""Ecommerce accounting (reference app: Finaloop).

Real-time accrual P&L with the ecommerce breakdown, balance sheet, cash flow, FIFO COGS and SKU margins, inventory
and purchase orders, payout reconciliation, and a bank feed with a categorisation review queue.
"""
import csv
import io
from datetime import date, timedelta

from .. import db, metrics
from ..registry import tool, window, prev_window, div, pct, money, today

OPEX = ["Payroll", "Software", "Rent", "Other operating"]
RULES = [("AMZN", "Other operating"), ("FIVERR", "Contractors"), ("UPWORK", "Contractors"), ("UBER", "Travel"),
         ("DELTA", "Travel"), ("CANVA", "Software"), ("ADOBE", "Software"), ("NOTION", "Software"),
         ("ALIBABA", "Inventory"), ("USPS", "Fulfilment"), ("FEDEX", "Fulfilment"), ("STRIPE", "Sales clearing"),
         ("TRADESHOW", "Marketing other")]
CATEGORIES = ["Sales clearing", "Advertising", "Inventory", "Fulfilment", "Payroll", "Software", "Rent",
              "Contractors", "Travel", "Marketing other", "Other operating", "Loan repayment", "Card payment",
              "Owner draw"]


def _months(s, e):
    out, d = [], date.fromisoformat(s).replace(day=1)
    while d.isoformat() <= e:
        nxt = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
        out.append((d.isoformat()[:7], max(s, d.isoformat()), min(e, (nxt - timedelta(days=1)).isoformat())))
        d = nxt
    return out


def _pnl(s, e, channel=None):
    o = metrics.orders_sum(s, e, "channel=?" if channel else "1=1", (channel,) if channel else ())
    spend = {k: round(v["spend"], 2) for k, v in metrics.ad_spend(s, e).items()} if channel != "amazon" else {}
    ads = round(sum(spend.values()), 2)
    opex = {r["category"]: round(-r["t"], 2) for r in db.q(
        """SELECT COALESCE(category,'Uncategorised') category, SUM(amount) t FROM bank_txn
           WHERE date BETWEEN ? AND ? AND (category IS NULL OR category IN
             ('Payroll','Software','Rent','Contractors','Travel','Marketing other','Other operating'))
             AND amount<0 GROUP BY 1""", (s, e))} if not channel else {}
    gp = o["net_revenue"] - o["cogs"]
    cm2 = gp - o["fulfilment"] - o["fees"]
    cm3 = cm2 - ads
    op = cm3 - sum(opex.values())
    return {"orders": o["orders"], "gross_sales": o["gross"], "discounts": -o["discounts"], "refunds": -o["refunds"],
            "shipping_income": o["shipping_income"], "net_revenue": round(o["net_revenue"], 2), "cogs": -o["cogs"],
            "gross_profit": round(gp, 2), "gross_margin_pct": pct(gp, o["net_revenue"]),
            "fulfilment": -o["fulfilment"], "merchant_fees": -o["fees"], "contribution_after_fulfilment": round(cm2, 2),
            "ad_spend": -ads, "ad_spend_by_platform": spend, "contribution_margin": round(cm3, 2),
            "contribution_margin_pct": pct(cm3, o["net_revenue"]), "operating_expenses": {k: -v for k, v in opex.items()},
            "operating_expenses_total": -round(sum(opex.values()), 2), "operating_profit": round(op, 2),
            "operating_margin_pct": pct(op, o["net_revenue"])}


@tool("finaloop.pnl", "Accrual profit and loss with the ecommerce ladder: gross sales, discounts, refunds, net "
      "revenue, FIFO COGS, gross profit, fulfilment, merchant fees, ad spend by platform, contribution margin, "
      "operating expenses, operating profit. by='month' gives a column per month; by='channel' splits Shopify and "
      "Amazon.", {"by": {"type": "string", "description": "total, month or channel"}}, dates=True)
def pnl(by="month", start=None, end=None):
    s, e = window(start, end, 90)
    total = _pnl(s, e)
    cols = {}
    if by == "month":
        cols = {m: _pnl(a, b) for m, a, b in _months(s, e)}
    elif by == "channel":
        cols = {c: _pnl(s, e, c) for c in ("shopify", "amazon")}
    uncat = total["operating_expenses"].get("Uncategorised")
    return {"window": [s, e], "by": by, "total": total, "columns": cols,
            "note": "Accrual view from orders, FIFO stock layers, ad platforms and the bank feed. Depreciation, tax "
                    "and interest are not modelled." + (f" {money(-uncat)} of bank lines are still uncategorised." if uncat else ""),
            "headline": f"Net revenue {money(total['net_revenue'])}, gross margin {total['gross_margin_pct']}%, "
                        f"contribution margin {money(total['contribution_margin'])} ({total['contribution_margin_pct']}%), "
                        f"operating profit {money(total['operating_profit'])} ({total['operating_margin_pct']}%)"}


def _inventory():
    t = today()
    since = (t - timedelta(days=27)).isoformat()
    sold = {r["sku"]: r["u"] for r in db.q(
        """SELECT l.sku, SUM(l.qty) u FROM order_lines l JOIN orders o ON o.id=l.order_id
           WHERE o.date>=? AND o.refund=0 GROUP BY l.sku""", (since,))}
    stock = {r["sku"]: r for r in db.q("SELECT sku, SUM(remaining) units, SUM(remaining*unit_cost) value FROM fifo_layers GROUP BY sku")}
    incoming = {}
    for po in db.q("SELECT * FROM purchase_orders WHERE status='in_transit'"):
        incoming.setdefault(po["sku"], []).append(po)
    rows = []
    for p in db.q("SELECT * FROM products"):
        st = stock.get(p["sku"], {"units": 0, "value": 0})
        per_day = sold.get(p["sku"], 0) / 28
        cover = div(st["units"], per_day, 0)
        pos = incoming.get(p["sku"], [])
        eta = min((po["eta"] for po in pos), default=None)
        days_to_eta = (date.fromisoformat(eta) - t).days if eta else None
        if cover is not None and cover < (days_to_eta if days_to_eta is not None else p["lead_days"]):
            status = "stockout before next delivery" if eta else "reorder now"
        elif cover is not None and cover > 150:
            status = "overstocked"
        elif st["units"] <= p["reorder_point"] and not eta:
            status = "reorder now"
        else:
            status = "ok"
        rows.append({"sku": p["sku"], "title": p["title"], "variant": p["variant"], "on_hand": st["units"],
                     "inventory_value": round(st["value"], 2), "avg_unit_cost": div(st["value"], st["units"]),
                     "sold_per_day_28d": round(per_day, 1), "days_of_cover": cover, "reorder_point": p["reorder_point"],
                     "lead_days": p["lead_days"], "incoming_units": sum(po["qty"] for po in pos), "next_eta": eta,
                     "status": status, "cash_tied_up_over_90d": round(max(0, st["units"] - per_day * 90) * (div(st["value"], st["units"]) or 0), 2)})
    return rows


@tool("finaloop.inventory", "Inventory: units on hand per SKU from FIFO layers, stock value, sell-through, days of "
      "cover, open purchase orders and a status (ok, reorder now, stockout before next delivery, overstocked).")
def inventory():
    rows = _inventory()
    bad = [r for r in rows if r["status"] not in ("ok",)]
    return {"rows": rows, "total_value": round(sum(r["inventory_value"] for r in rows), 2),
            "purchase_orders": db.q("SELECT * FROM purchase_orders ORDER BY eta DESC"),
            "headline": f"Stock worth {money(sum(r['inventory_value'] for r in rows))}; "
                        + ("; ".join(f"{r['sku']}: {r['status']} ({r['days_of_cover']:.0f} days cover)" for r in bad if r['days_of_cover'] is not None) or "no stock warnings")}


@tool("finaloop.sku_margins", "Product profitability: per SKU (or per product family or size) units, net revenue, "
      "FIFO COGS, fulfilment, fees, attributed ad spend and contribution margin. Shows which products and sizes "
      "really make money. key keeps one SKU, family or size.",
      {"group_by": {"type": "string", "description": "sku, family or variant"}, "key": {"type": "string"}}, dates=True)
def sku_margins(group_by="sku", start=None, end=None, key=None):
    s, e = window(start, end)
    col = {"sku": "l.sku", "family": "p.family", "variant": "p.variant"}.get(group_by, "l.sku")
    rows = db.q(f"""SELECT {col} k, MAX(p.title) title, MAX(p.variant) variant, SUM(l.qty) units,
        SUM(CASE WHEN o.refund>0 THEN 0 ELSE l.revenue END) revenue,
        SUM(l.cogs*(CASE WHEN o.refund>0 THEN 0.35 ELSE 1 END)) cogs,
        SUM((o.shipping_cost+o.fees)*l.revenue/NULLIF(o.gross-o.discount,0)) variable,
        SUM(CASE WHEN o.refund>0 THEN l.qty ELSE 0 END) refunded_units
        FROM order_lines l JOIN orders o ON o.id=l.order_id JOIN products p ON p.sku=l.sku
        WHERE o.date BETWEEN ? AND ? GROUP BY 1""", (s, e))
    # ad spend follows the ad's own store-tracked sales mix, so a SKU only carries spend from ads that sold it
    spend = {}
    perf = {a["name"]: a for a in metrics.ads_perf(s, e)}
    mix = db.q(f"""SELECT o.utm_content ad, {col} k, SUM(l.revenue) rev FROM order_lines l
        JOIN orders o ON o.id=l.order_id JOIN products p ON p.sku=l.sku
        WHERE o.date BETWEEN ? AND ? AND o.utm_content IS NOT NULL GROUP BY 1,2""", (s, e))
    tot = {}
    for m in mix:
        tot[m["ad"]] = tot.get(m["ad"], 0) + m["rev"]
    for m in mix:
        if m["ad"] in perf and tot[m["ad"]]:
            spend[m["k"]] = spend.get(m["k"], 0) + perf[m["ad"]]["spend"] * m["rev"] / tot[m["ad"]]
    unallocated = sum(a["spend"] for a in perf.values() if a["name"] not in tot)
    out = []
    for r in rows:
        ads = spend.get(r["k"], 0)
        gp = r["revenue"] - r["cogs"]
        cm = gp - (r["variable"] or 0) - ads
        out.append({"key": r["k"], "title": r["title"] if group_by == "sku" else None,
                    "variant": r["variant"] if group_by == "sku" else None, "units": r["units"],
                    "net_revenue": round(r["revenue"], 2), "cogs": round(r["cogs"], 2),
                    "gross_margin_pct": pct(gp, r["revenue"]), "fulfilment_and_fees": round(r["variable"] or 0, 2),
                    "ad_spend": round(ads, 2), "contribution": round(cm, 2), "contribution_margin_pct": pct(cm, r["revenue"]),
                    "contribution_per_unit": div(cm, r["units"]), "refund_rate_pct": pct(r["refunded_units"], r["units"])})
    out.sort(key=lambda r: -r["contribution"])
    if key:
        one = [r for r in out if str(r["key"]).lower() == str(key).lower()]
        if not one:
            return {"window": [s, e], "group_by": group_by, "rows": [], "unknown": f"No {group_by} called '{key}' sold between {s} and {e}.",
                    "headline": f"No {group_by} called '{key}' sold between {s} and {e}."}
        r = one[0]
        rank = out.index(r) + 1
        return {"window": [s, e], "group_by": group_by, "rows": one, "rank": rank, "of": len(out),
                "headline": f"{r['key']} ({s} to {e}): {r['units']} units, net revenue {money(r['net_revenue'])}, contribution "
                            f"{money(r['contribution'])} ({r['contribution_margin_pct']}%) after {money(r['ad_spend'])} ad spend; refund rate "
                            f"{r['refund_rate_pct']}%. Ranked {rank} of {len(out)} by contribution."}
    best, worst = out[0], out[-1]
    return {"window": [s, e], "group_by": group_by, "rows": out, "unallocated_ad_spend": round(unallocated, 2),
            "headline": f"Best {group_by}: {best['key']} ({money(best['contribution'])} contribution, "
                        f"{best['contribution_margin_pct']}%). Worst: {worst['key']} ({money(worst['contribution'])}, "
                        f"{worst['contribution_margin_pct']}%)"}


@tool("finaloop.balance_sheet", "Simplified balance sheet as of the last day of data: cash, payouts receivable, "
      "inventory at FIFO cost, goods in transit, card balance, loan and equity as the balancing figure.")
def balance_sheet():
    t, op = today().isoformat(), db.kv_get("opening")
    cash = op["cash"] + db.one("SELECT COALESCE(SUM(amount),0) v FROM bank_txn WHERE account='Checking'")["v"]
    card = -db.one("SELECT COALESCE(SUM(amount),0) v FROM bank_txn WHERE account='Credit Card'")["v"]
    recv = metrics.orders_sum((today() - timedelta(days=1)).isoformat(), t, "channel='shopify'")
    receivable = recv["net_revenue"] - recv["fees"]
    inv = db.one("SELECT COALESCE(SUM(remaining*unit_cost),0) v FROM fifo_layers")["v"]
    transit = db.one("SELECT COALESCE(SUM(qty*unit_cost),0) v FROM purchase_orders WHERE status='in_transit'")["v"]
    loan = op["loan"] + db.one("SELECT COALESCE(SUM(amount),0) v FROM bank_txn WHERE category='Loan repayment'")["v"]
    assets = cash + receivable + inv + transit
    liab = card + loan
    r = lambda v: round(v, 2)
    return {"as_of": t, "assets": {"cash": r(cash), "payouts_receivable": r(receivable), "inventory": r(inv),
                                   "inventory_in_transit": r(transit), "total": r(assets)},
            "liabilities": {"credit_card": r(card), "loan": r(loan), "total": r(liab)}, "equity": r(assets - liab),
            "note": "Invented opening balances. Equity is the balancing figure, not a ledger.",
            "headline": f"Cash {money(cash)}, inventory {money(inv + transit)}, owed {money(liab)}"}


@tool("finaloop.cash_flow", "Cash flow by month from the bank feed, grouped by category, with opening and closing "
      "cash and a 30-day runway figure.", dates=True)
def cash_flow(start=None, end=None):
    s, e = window(start, end, 90)
    rows = db.q("""SELECT substr(date,1,7) month, COALESCE(category,'Uncategorised') category, ROUND(SUM(amount),2) amount
                   FROM bank_txn WHERE account='Checking' AND date BETWEEN ? AND ? GROUP BY 1,2 ORDER BY 1""", (s, e))
    months = {}
    for r in rows:
        months.setdefault(r["month"], {})[r["category"]] = r["amount"]
    net = {m: round(sum(v.values()), 2) for m, v in months.items()}
    cash = balance_sheet()["assets"]["cash"]
    last30 = db.one("SELECT COALESCE(SUM(amount),0) v FROM bank_txn WHERE account='Checking' AND date>?",
                    ((today() - timedelta(days=30)).isoformat(),))["v"]
    return {"window": [s, e], "months": months, "net_by_month": net, "closing_cash": cash,
            "net_last_30d": round(last30, 2), "runway_months": div(cash, -last30, 1) if last30 < 0 else None,
            "headline": f"Cash {money(cash)}; last 30 days net {money(last30)}"
                        + (f", about {div(cash, -last30, 1)} months of runway at that rate" if last30 < 0 else "")}


@tool("finaloop.reconciliation", "Payout reconciliation: each day's Shopify sales net of fees against the payout "
      "that reached the bank two days later. Flags missing and short payouts.", dates=True)
def reconciliation(start=None, end=None):
    s, e = window(start, end, 60)
    if not db.one("SELECT COUNT(*) n FROM bank_txn")["n"]:
        msg = "No bank feed in this workspace, so payouts cannot be reconciled."
        return {"window": [s, e], "rows": [], "issues": [], "matched_pct": None, "unknown": msg, "headline": msg}
    exp = db.q("""SELECT date, ROUND(SUM(gross-discount+shipping_charged-refund-fees),2) expected FROM orders
                  WHERE channel='shopify' AND date BETWEEN ? AND ? GROUP BY date ORDER BY date""", (s, e))
    got = {r["source_ref"]: r for r in db.q("SELECT * FROM bank_txn WHERE source_ref LIKE 'shopify:%'")}
    cutoff = (today() - timedelta(days=2)).isoformat()
    rows = []
    for d in exp:
        b = got.get("shopify:" + d["date"])
        diff = round((b["amount"] if b else 0) - d["expected"], 2)
        status = "pending" if not b and d["date"] > cutoff else "missing" if not b else "short" if abs(diff) > 1 else "matched"
        rows.append({"sales_date": d["date"], "expected": d["expected"], "payout": b["amount"] if b else None,
                     "payout_date": b["date"] if b else None, "difference": diff if b else None, "status": status})
    issues = [r for r in rows if r["status"] in ("missing", "short")]
    return {"window": [s, e], "rows": rows, "issues": issues,
            "matched_pct": pct(sum(1 for r in rows if r["status"] == "matched"), len(rows)),
            "headline": f"{sum(1 for r in rows if r['status'] == 'matched')} of {len(rows)} payouts match; "
                        + ("; ".join(f"{r['sales_date']} {r['status']} ({money(r['expected'])} expected)" for r in issues) or "no gaps")}


@tool("finaloop.amazon_reconciliation", "Amazon settlement reconciliation: each settlement that reached the bank against "
      "the Amazon orders it covers (net of Amazon's fees and refunds), with the difference and what is still unsettled.")
def amazon_reconciliation():
    sets = db.q("SELECT * FROM bank_txn WHERE source_ref LIKE 'amazon:%' ORDER BY date")
    if not sets:
        msg = "No Amazon settlements in the bank feed, so Amazon sales cannot be reconciled."
        return {"rows": [], "issues": [], "unsettled": None, "unknown": msg, "headline": msg}
    net = lambda a, b: db.one("""SELECT COALESCE(SUM(gross-discount+shipping_charged-refund-fees),0) v FROM orders
                                 WHERE channel='amazon' AND date > ? AND date <= ?""", (a, b))["v"]
    rows, prev = [], (date.fromisoformat(sets[0]["date"]) - timedelta(days=14)).isoformat()
    for s_ in sets:
        exp = round(net(prev, s_["date"]), 2)
        diff = round(s_["amount"] - exp, 2)
        rows.append({"settled": s_["date"], "covers_from": (date.fromisoformat(prev) + timedelta(days=1)).isoformat(), "covers_to": s_["date"],
                     "expected": exp, "received": s_["amount"], "difference": diff, "status": "matched" if abs(diff) <= 1 else "short" if diff < 0 else "over"})
        prev = s_["date"]
    unsettled = round(net(prev, today().isoformat()), 2)
    issues = [r for r in rows if r["status"] != "matched"]
    return {"rows": rows, "issues": issues, "unsettled": unsettled, "unsettled_since": prev,
            "headline": f"{len(rows) - len(issues)} of {len(rows)} Amazon settlements match the orders they cover; "
                        f"{money(unsettled)} of Amazon sales since {prev} not settled yet"
                        + (f"; {len(issues)} off: " + "; ".join(f"{r['settled']} {money(r['difference'])}" for r in issues) if issues else "")}


@tool("finaloop.transactions", "Bank and card feed with categories. needs_review=true returns only uncategorised "
      "lines, each with a suggested category from the description.",
      {"needs_review": {"type": "boolean"}, "category": {"type": "string"}, "limit": {"type": "integer"}})
def transactions(needs_review=False, category=None, limit=200):
    rows = db.q("""SELECT * FROM bank_txn WHERE (?=0 OR category IS NULL) AND (? IS NULL OR category=?)
                   ORDER BY date DESC, id DESC LIMIT ?""", (int(bool(needs_review)), category, category, limit))
    for r in rows:
        if r["category"] is None:
            r["suggested"] = next((c for k, c in RULES if k in r["description"].upper()), None)
    n = db.one("SELECT COUNT(*) n, COALESCE(SUM(ABS(amount)),0) v FROM bank_txn WHERE category IS NULL")
    return {"rows": rows, "categories": CATEGORIES, "to_review": n["n"],
            "headline": f"{n['n']} bank lines worth {money(n['v'])} need a category"}


@tool("finaloop.categorise", "Set the category of one bank line (owner action).",
      {"txn_id": {"type": "integer"}, "category": {"type": "string"}}, writes=True, owner_only=True)
def categorise(txn_id, category):
    if category not in CATEGORIES:
        return {"ok": False, "headline": f"Unknown category {category}"}
    db.x("UPDATE bank_txn SET category=?, reviewed=1 WHERE id=?", (category, txn_id))
    return {"ok": True, "headline": f"Line {txn_id} filed under {category}"}


@tool("finaloop.dashboard", "Founder finance dashboard: this period against the previous one for net revenue, "
      "gross margin, contribution margin, operating profit, cash, inventory value, plus a daily revenue and "
      "contribution series.", dates=True, compare=True)
def dashboard(start=None, end=None, compare_start=None, compare_end=None):
    s, e = window(start, end)
    ps, pe = prev_window(s, e, compare_start, compare_end)
    cur, prev = _pnl(s, e), _pnl(ps, pe)
    keys = ("net_revenue", "gross_profit", "gross_margin_pct", "contribution_margin", "contribution_margin_pct",
            "operating_profit", "orders")
    kpis = [{"key": k, "value": cur[k], "previous": prev[k], "change_pct": pct(cur[k] - prev[k], abs(prev[k]))} for k in keys]
    spend = {r["date"]: r["s"] for r in db.q("SELECT date, SUM(spend) s FROM ad_daily WHERE date BETWEEN ? AND ? GROUP BY date", (s, e))}
    daily = db.q("""SELECT date, ROUND(SUM(gross-discount-refund+shipping_charged),2) net_revenue,
                    ROUND(SUM(gross-discount-refund+shipping_charged-cogs-shipping_cost-fees),2) before_ads
                    FROM orders WHERE date BETWEEN ? AND ? GROUP BY date ORDER BY date""", (s, e))
    for d in daily:
        d["contribution"] = round(d.pop("before_ads") - spend.get(d["date"], 0), 2)
    bs = balance_sheet()
    return {"window": [s, e], "previous_window": [ps, pe], "kpis": kpis, "daily": daily,
            "cash": bs["assets"]["cash"], "inventory": bs["assets"]["inventory"],
            "headline": f"Net revenue {money(cur['net_revenue'])} ({kpis[0]['change_pct']:+}% vs previous period), "
                        f"contribution margin {cur['contribution_margin_pct']}% (was {prev['contribution_margin_pct']}%)"}


@tool("finaloop.export_csv", "Export the monthly P&L as CSV text.", dates=True)
def export_csv(start=None, end=None):
    rep = pnl("month", start, end)
    cols = list(rep["columns"])
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["line"] + cols + ["total"])
    for k, v in rep["total"].items():
        if isinstance(v, dict):
            continue
        w.writerow([k] + [rep["columns"][c][k] for c in cols] + [v])
    return {"filename": f"pnl_{rep['window'][0]}_{rep['window'][1]}.csv", "csv": buf.getvalue(),
            "headline": f"P&L exported for {len(cols)} months"}
