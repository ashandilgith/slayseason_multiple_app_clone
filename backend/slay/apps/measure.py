"""Measurement (reference apps: Triple Whale and Northbeam).

Triple Whale: a summary board of pinned metric tiles, first-party pixel journeys, multi-touch attribution with new-
customer ROAS, cohorts and LTV, product analytics, a post-purchase survey, KPI alerts and scheduled reports.
Northbeam: attribution models side by side (including clicks plus one-day views), a metrics explorer that charts two
metrics and explains their correlation, product analytics in ads, profit benchmarks, and a marketing-mix estimate.

Journeys, customers and survey answers exist only for the invented demo store (see journeys.py); on an imported packet
these tools say so rather than invent them.
"""
import json
import math
from datetime import date, timedelta

from .. import db, journeys, metrics
from ..registry import tool, window, prev_window, div, pct, money, today

# ---------------------------------------------------------------------------------------------------------------------
# Daily metric catalogue: one definition, used by the board, the explorer and the alerts
# ---------------------------------------------------------------------------------------------------------------------
CATALOGUE = [  # key, label, kind (money/num/x/pct), how the period value is formed
    ("net_sales", "Net sales (all channels)", "money", "sum"), ("orders", "Orders", "num", "sum"),
    ("new_customers", "New customers", "num", "sum"), ("aov", "Average order value", "money", "net_sales/orders"),
    ("ad_spend", "Ad spend (all platforms)", "money", "sum"), ("meta_spend", "Meta spend", "money", "sum"),
    ("google_spend", "Google spend", "money", "sum"), ("tiktok_spend", "TikTok spend", "money", "sum"),
    ("mer", "MER (net sales ÷ ad spend)", "x", "net_sales/ad_spend"),
    ("ncpa", "Cost per new customer", "money", "ad_spend/new_customers"),
    ("platform_roas", "Platform-reported ROAS", "x", "platform_revenue/ad_spend"),
    ("platform_purchases", "Platform-reported purchases", "num", "sum"),
    ("sessions", "Sessions (pixel)", "num", "sum"), ("add_to_carts", "Add to carts (pixel)", "num", "sum"),
    ("conversion_rate", "Conversion rate (pixel)", "pct", "pixel_purchases/sessions*100"),
    ("refunds", "Refunds", "money", "sum"), ("email_revenue", "Email revenue (as Klaviyo claims it)", "money", "sum"),
    ("contribution", "Contribution after ads", "money", "sum"),
]
CAT = {c[0]: {"key": c[0], "label": c[1], "kind": c[2], "agg": c[3]} for c in CATALOGUE}
DEFAULT_PINS = ["net_sales", "orders", "ad_spend", "mer", "new_customers", "ncpa", "aov", "contribution"]


def _daily(s, e):
    days = {}
    d = date.fromisoformat(s)
    while d.isoformat() <= e:
        days[d.isoformat()] = {k: 0.0 for k in ("net_sales", "orders", "new_customers", "refunds", "meta_spend", "google_spend",
                                                "tiktok_spend", "ad_spend", "platform_purchases", "platform_revenue", "sessions",
                                                "add_to_carts", "pixel_purchases", "email_revenue", "costs")}
        d += timedelta(days=1)

    def put(rows, mapping):
        for r in rows:
            if r["date"] in days:
                for src, dst in mapping.items():
                    days[r["date"]][dst] += r[src] or 0
    put(db.q("""SELECT date, SUM(gross-discount-refund+shipping_charged) ns, COUNT(*) n, SUM(new_customer) nc, SUM(refund) rf,
                       SUM(cogs+shipping_cost+fees) c FROM orders WHERE date BETWEEN ? AND ? GROUP BY date""", (s, e)),
        {"ns": "net_sales", "n": "orders", "nc": "new_customers", "rf": "refunds", "c": "costs"})
    for p in ("meta", "google", "tiktok"):
        put(db.q("""SELECT d.date, SUM(d.spend) sp, SUM(d.purchases) pu, SUM(d.revenue) rv FROM ad_daily d JOIN ads a ON a.id=d.ad_id
                    WHERE a.platform=? AND d.date BETWEEN ? AND ? GROUP BY d.date""", (p, s, e)),
            {"sp": f"{p}_spend", "pu": "platform_purchases", "rv": "platform_revenue"})
        put(db.q("""SELECT d.date, SUM(d.spend) sp FROM ad_daily d JOIN ads a ON a.id=d.ad_id
                    WHERE a.platform=? AND d.date BETWEEN ? AND ? GROUP BY d.date""", (p, s, e)), {"sp": "ad_spend"})
    put(db.q("""SELECT date, COUNT(DISTINCT CASE WHEN type='page_view' THEN session END) se,
                       SUM(type='add_to_cart') atc, SUM(type='purchase') pu FROM signal_events WHERE date BETWEEN ? AND ? GROUP BY date""", (s, e)),
        {"se": "sessions", "atc": "add_to_carts", "pu": "pixel_purchases"})
    put(db.q("SELECT date, SUM(revenue_claimed) v FROM email_daily WHERE date BETWEEN ? AND ? GROUP BY date", (s, e)), {"v": "email_revenue"})
    for v in days.values():
        v["contribution"] = v["net_sales"] - v["costs"] - v["ad_spend"]
    return days


def _value(key, rows):
    """A metric's value over a set of daily rows, using its own formula."""
    agg = CAT[key]["agg"]
    tot = {k: sum(r[k] for r in rows) for k in rows[0]} if rows else {}
    if agg == "sum":
        return round(tot.get(key, 0), 2) if rows else None
    num, den = agg.replace("*100", "").split("/")
    v = div(tot.get(num, 0), tot.get(den, 0), 4)
    return None if v is None else round(v * (100 if "*100" in agg else 1), 2)


def _series(key, days):
    return [{"date": d, "value": _value(key, [r])} for d, r in days.items()]


# ---------------------------------------------------------------------------------------------------------------------
# Summary board (Triple Whale)
# ---------------------------------------------------------------------------------------------------------------------
def _boards():
    b = db.kv_get("boards")
    if not b:
        b = {"Main": db.kv_get("board_pins") or DEFAULT_PINS,
             "Paid media": ["ad_spend", "meta_spend", "google_spend", "tiktok_spend", "platform_roas", "mer", "ncpa"],
             "Storefront": ["sessions", "add_to_carts", "conversion_rate", "orders", "aov"]}
    return b


@tool("measure.board", "Summary board: the pinned metric tiles of one named board for the period, each with its value, "
      "the previous period, the change and a daily series; plus every other metric that can be pinned and the list of "
      "boards.", {"board": {"type": "string", "description": "Board name; default Main"}}, dates=True)
def board(board="Main", start=None, end=None):
    name = board
    s, e = window(start, end)
    ps, pe = prev_window(s, e)
    cur, prev = _daily(s, e), _daily(ps, pe)
    boards = _boards()
    name = name if name in boards else next(iter(boards))
    pins = boards[name]
    tiles = []
    for k in CAT:
        v, p = _value(k, list(cur.values())), _value(k, list(prev.values()))
        tiles.append(CAT[k] | {"value": v, "previous": p, "change_pct": pct(v - p, abs(p)) if v is not None and p else None,
                               "series": [x["value"] for x in _series(k, cur)], "pinned": k in pins})
    pinned = sorted([t for t in tiles if t["pinned"]], key=lambda t: pins.index(t["key"]))
    lead = pinned[0] if pinned else tiles[0]
    return {"window": [s, e], "previous_window": [ps, pe], "board": name, "boards": list(boards), "pinned": pinned,
            "available": [t for t in tiles if not t["pinned"]],
            "headline": f"{lead['label']} {money(lead['value']) if lead['kind'] == 'money' else lead['value']}"
                        + (f" ({lead['change_pct']:+}% vs previous)" if lead["change_pct"] is not None else "")}


@tool("measure.board_save", "Create or change a named board: which tiles it shows and in what order ('pins' is a JSON "
      "list of metric keys). delete=true removes the board (the last board cannot be removed).",
      {"board": {"type": "string"}, "pins": {"type": "string"}, "delete": {"type": "boolean"}}, writes=True)
def board_save(board="Main", pins="[]", delete=False):
    boards = _boards()
    name = (board or "Main").strip()[:40]
    if delete:
        if name not in boards or len(boards) == 1:
            return {"ok": False, "headline": "That board cannot be removed"}
        boards.pop(name)
        db.kv_set("boards", boards)
        return {"ok": True, "boards": list(boards), "headline": f"Board '{name}' removed"}
    p = json.loads(pins) if isinstance(pins, str) else pins
    p = [k for k in p if k in CAT]
    if not p:
        return {"ok": False, "headline": "Pick at least one metric: " + ", ".join(CAT)}
    boards[name] = p
    db.kv_set("boards", boards)
    return {"ok": True, "name": name, "pins": p, "boards": list(boards), "headline": f"Board '{name}' shows {len(p)} tiles"}


# ---------------------------------------------------------------------------------------------------------------------
# Metrics explorer (Northbeam)
# ---------------------------------------------------------------------------------------------------------------------
def _corr(a, b):
    n = len(a)
    if n < 3:
        return None
    ma, mb = sum(a) / n, sum(b) / n
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    if va == 0 or vb == 0:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb)


def _strength(r):
    a = abs(r)
    return "very strong" if a >= 0.8 else "strong" if a >= 0.6 else "moderate" if a >= 0.4 else "weak" if a >= 0.2 else "no real"


@tool("measure.metrics_explorer", "Metrics explorer: chart two daily metrics over the period and explain how they move "
      "together: correlation, the delay (0 to 7 days) at which the link is strongest, how much the second metric moves "
      "per unit of the first, and what that does and does not mean. Metric keys are in the catalogue it returns.",
      {"x": {"type": "string", "description": "First metric key, e.g. meta_spend"},
       "y": {"type": "string", "description": "Second metric key, e.g. net_sales"}}, dates=True)
def metrics_explorer(x="meta_spend", y="net_sales", start=None, end=None):
    s, e = window(start, end, 60)
    catalogue = [{"key": k, "label": v["label"], "kind": v["kind"]} for k, v in CAT.items()]
    if x not in CAT or y not in CAT:
        return {"catalogue": catalogue, "headline": f"Unknown metric. Pick from: {', '.join(CAT)}"}
    days = _daily(s, (date.fromisoformat(e)).isoformat())
    xs = [v["value"] for v in _series(x, days)]
    ys = [v["value"] for v in _series(y, days)]
    dates_ = list(days)
    pts = [(a, b) for a, b in zip(xs, ys) if a is not None and b is not None]
    r = _corr([p[0] for p in pts], [p[1] for p in pts])
    lags = []
    for lag in range(0, 8):
        pa = [(xs[i], ys[i + lag]) for i in range(len(xs) - lag) if xs[i] is not None and ys[i + lag] is not None]
        lr = _corr([p[0] for p in pa], [p[1] for p in pa])
        if lr is not None:
            lags.append({"lag_days": lag, "r": round(lr, 3)})
    best = max(lags, key=lambda l: abs(l["r"])) if lags else None
    slope = None
    if pts and r is not None:
        mx, my = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        vx = sum((p[0] - mx) ** 2 for p in pts)
        slope = round(sum((p[0] - mx) * (p[1] - my) for p in pts) / vx, 3) if vx else None
    lx, ly = CAT[x]["label"], CAT[y]["label"]
    if r is None:
        expl = f"{lx} or {ly} does not change over these days, so there is nothing to compare."
    else:
        direction = "rise and fall together" if r > 0 else "move in opposite directions"
        expl = (f"Over {len(pts)} days, {lx} and {ly} {direction}: a {_strength(r)} link (correlation {r:.2f}, where 1 is "
                f"lock-step and 0 is none; it explains about {round(100 * r * r)}% of the day-to-day movement).")
        if slope is not None and abs(r) >= 0.2:
            expl += f" On a typical day, each extra {'$1' if CAT[x]['kind'] == 'money' else 'unit'} of {lx} comes with " \
                    f"{'$' if CAT[y]['kind'] == 'money' else ''}{slope:,.2f} more {ly}."
        if best and best["lag_days"] and abs(best["r"]) > abs(r) + 0.05:
            expl += f" The link is strongest when {ly} is read {best['lag_days']} day(s) later (correlation {best['r']:.2f}), " \
                    f"so the effect may arrive with a delay."
        expl += (" This shows the two move together, not that one causes the other: both can follow the season, weekends "
                 "or a promotion. Use an incrementality test or the mix model to estimate cause.")
    return {"window": [s, e], "x": CAT[x], "y": CAT[y], "catalogue": catalogue,
            "series": [{"date": d, "x": a, "y": b} for d, a, b in zip(dates_, xs, ys)],
            "correlation": None if r is None else round(r, 3), "r_squared": None if r is None else round(r * r, 3),
            "strength": None if r is None else _strength(r), "slope": slope, "lags": lags, "best_lag": best,
            "explanation": expl,
            "headline": f"{lx} vs {ly}: " + ("no variation to compare" if r is None else f"{_strength(r)} link, correlation {r:.2f} over {len(pts)} days")}


# ---------------------------------------------------------------------------------------------------------------------
# Multi-touch attribution (Triple Whale and Northbeam)
# ---------------------------------------------------------------------------------------------------------------------
MODELS = {
    "platform": "Platform-reported: what Meta, Google and TikTok each claim (they overlap and over-count)",
    "last_click": "Last click: all credit to the last click before the order (the store's own UTM tag)",
    "first_click": "First click: all credit to the first click in the window",
    "linear": "Linear (clicks only): credit split evenly across every click in the window",
    "position": "Position-based: 40% first click, 40% last click, 20% shared by the clicks between",
    "time_decay": "Time decay: clicks closer to the order get more credit (half-life 7 days)",
    "clicks_views": "Clicks + 1-day views: linear across clicks in the window and ad views in the last day",
}


def _key(tp, level):
    if tp["channel"] != "paid":
        return tp["channel"]
    if level == "campaign":
        return f"{tp['platform']} · {tp['campaign']}"
    if level == "ad":
        return tp["ad_name"]
    return tp["platform"]


def _weights(model, ts, od):
    if not ts:
        return []
    n = len(ts)
    if model == "last_click":
        return [0] * (n - 1) + [1]
    if model == "first_click":
        return [1] + [0] * (n - 1)
    if model == "position":
        if n == 1:
            return [1]
        if n == 2:
            return [0.5, 0.5]
        return [0.4] + [0.2 / (n - 2)] * (n - 2) + [0.4]
    if model == "time_decay":
        w = [2 ** (-(od - date.fromisoformat(t["date"])).days / 7) for t in ts]
        tot = sum(w)
        return [x / tot for x in w]
    return [1 / n] * n


def _credit(model, s, e, level, window_days):
    orders = db.q("""SELECT id, date, gross-discount-refund+shipping_charged rev, new_customer FROM orders
                     WHERE channel='shopify' AND date BETWEEN ? AND ?""", (s, e))
    tps = {}
    for t in db.q("""SELECT t.* FROM touchpoints t JOIN orders o ON o.id=t.order_id
                     WHERE o.channel='shopify' AND o.date BETWEEN ? AND ? ORDER BY t.order_id, t.seq""", (s, e)):
        tps.setdefault(t["order_id"], []).append(t)
    out, unattributed, touched = {}, {"orders": 0, "revenue": 0.0}, 0
    for o in orders:
        od = date.fromisoformat(o["date"])
        ts = [t for t in tps.get(o["id"], []) if (od - date.fromisoformat(t["date"])).days <= window_days]
        if model == "clicks_views":
            ts = [t for t in ts if t["kind"] == "click" or (od - date.fromisoformat(t["date"])).days <= 1]
        else:
            ts = [t for t in ts if t["kind"] == "click"]
        if not ts:
            unattributed["orders"] += 1
            unattributed["revenue"] += o["rev"]
            continue
        touched += 1
        for t, w in zip(ts, _weights(model, ts, od)):
            k = _key(t, level)
            g = out.setdefault(k, {"key": k, "orders": 0.0, "revenue": 0.0, "new_customer_orders": 0.0, "new_customer_revenue": 0.0})
            g["orders"] += w
            g["revenue"] += w * o["rev"]
            g["new_customer_orders"] += w * o["new_customer"]
            g["new_customer_revenue"] += w * o["rev"] * o["new_customer"]
    return out, unattributed, touched, len(orders)


def _spend(s, e, level):
    rows = db.q("""SELECT a.platform, c.name campaign, a.name ad, SUM(d.spend) spend, SUM(d.purchases) pu, SUM(d.revenue) rv
                   FROM ad_daily d JOIN ads a ON a.id=d.ad_id JOIN campaigns c ON c.id=a.campaign_id
                   WHERE d.date BETWEEN ? AND ? GROUP BY a.id""", (s, e))
    out = {}
    for r in rows:
        k = r["platform"] if level == "channel" else f"{r['platform']} · {r['campaign']}" if level == "campaign" else r["ad"]
        g = out.setdefault(k, {"spend": 0.0, "platform_purchases": 0, "platform_revenue": 0.0})
        g["spend"] += r["spend"]
        g["platform_purchases"] += r["pu"]
        g["platform_revenue"] += r["rv"]
    return out


@tool("measure.attribution", "Multi-touch attribution from the store's own pixel journeys: credit for each order split "
      "by the chosen model (platform, last_click, first_click, linear, position, time_decay, clicks_views) at channel, "
      "campaign or ad level, with spend, ROAS, CPA, new-customer ROAS and what each platform claims. compare=true adds "
      "every model side by side at channel level.",
      {"model": {"type": "string"}, "level": {"type": "string", "description": "channel, campaign or ad"},
       "window_days": {"type": "integer", "description": "Lookback for clicks: 1, 7, 14 or 28"},
       "compare": {"type": "boolean"}}, dates=True)
def attribution(model="linear", level="channel", window_days=7, compare=False, start=None, end=None):
    s, e = window(start, end)
    model = model if model in MODELS else "linear"
    level = level if level in ("channel", "campaign", "ad") else "channel"
    if not journeys.available():
        return {"window": [s, e], "rows": [], "models": MODELS, "unknown": journeys.UNAVAILABLE, "headline": journeys.UNAVAILABLE}
    spend = _spend(s, e, level)
    if model == "platform":
        credit = {k: {"key": k, "orders": v["platform_purchases"], "revenue": v["platform_revenue"], "new_customer_orders": None,
                      "new_customer_revenue": None} for k, v in spend.items()}
        un, touched, n = {"orders": None, "revenue": None}, None, None
    else:
        credit, un, touched, n = _credit(model, s, e, level, int(window_days))
    rows = []
    for k in sorted(set(credit) | set(spend)):
        c = credit.get(k, {"orders": 0, "revenue": 0, "new_customer_orders": 0, "new_customer_revenue": 0})
        sp = spend.get(k, {})
        spd = round(sp.get("spend", 0), 2)
        rows.append({"key": k, "orders": round(c["orders"], 1) if c["orders"] is not None else None,
                     "revenue": round(c["revenue"], 2), "spend": spd or None,
                     "roas": div(c["revenue"], spd), "cpa": div(spd, c["orders"]) if spd and c["orders"] else None,
                     "new_customer_orders": None if c["new_customer_orders"] is None else round(c["new_customer_orders"], 1),
                     "nc_roas": div(c["new_customer_revenue"], spd) if spd and c["new_customer_revenue"] is not None else None,
                     "platform_claimed_orders": sp.get("platform_purchases"),
                     "platform_roas": div(sp.get("platform_revenue", 0), spd) if spd else None})
    rows.sort(key=lambda r: -(r["revenue"] or 0))
    res = {"window": [s, e], "model": model, "model_description": MODELS[model], "level": level, "window_days": int(window_days),
           "rows": rows, "models": MODELS,
           "coverage": None if n is None else {"orders": n, "with_a_touch_in_window": touched,
                                                "pct": pct(touched, n), "unattributed_orders": un["orders"],
                                                "unattributed_revenue": round(un["revenue"], 2)},
           "note": "Shopify orders only (Amazon has no visit data). Journeys are invented for the demo store."}
    if compare:
        comp = {}
        for m in MODELS:
            if m == "platform":
                sp = _spend(s, e, "channel")
                for k, v in sp.items():
                    comp.setdefault(k, {"key": k})[m] = round(v["platform_revenue"], 2)
            else:
                cr, *_ = _credit(m, s, e, "channel", int(window_days))
                for k, v in cr.items():
                    comp.setdefault(k, {"key": k})[m] = round(v["revenue"], 2)
        res["comparison"] = sorted(comp.values(), key=lambda r: -(r.get("linear") or 0))
    paid = [r for r in rows if r["spend"]]
    best = max(paid, key=lambda r: r["roas"] or 0) if paid else None
    res["headline"] = (f"{MODELS[model].split(':')[0]}, {level} level: " +
                       (f"best paid {best['key']} at {best['roas']}x ROAS on {money(best['spend'])}" if best else "no paid spend")
                       + (f"; {res['coverage']['pct']}% of orders had a click in the {window_days}-day window" if n else ""))
    return res


@tool("measure.journeys", "Customer journeys from the pixel: how many touches before an order, days from first touch to "
      "purchase, the most common paths, how often the first and last channel differ, and recent orders with their path. "
      "order_id returns one order's journey.", {"order_id": {"type": "integer"}}, dates=True)
def journeys_(order_id=None, start=None, end=None):
    s, e = window(start, end)
    if not journeys.available():
        return {"window": [s, e], "unknown": journeys.UNAVAILABLE, "headline": journeys.UNAVAILABLE}
    if order_id:
        o = db.one("SELECT id, date, source, gross-discount-refund+shipping_charged rev, new_customer FROM orders WHERE id=?", (order_id,))
        if not o:
            return {"headline": f"No order {order_id}"}
        tp = db.q("SELECT * FROM touchpoints WHERE order_id=? ORDER BY seq", (order_id,))
        c = db.one("SELECT customer_id FROM order_customer WHERE order_id=?", (order_id,))
        return {"order": o, "customer_id": c and c["customer_id"], "touchpoints": tp,
                "headline": f"Order {order_id}: {len(tp)} touch(es): " + " → ".join(_key(t, 'channel') + (" (view)" if t["kind"] == "view" else "") for t in tp)}
    tps = {}
    for t in db.q("""SELECT t.* FROM touchpoints t JOIN orders o ON o.id=t.order_id
                     WHERE o.channel='shopify' AND o.date BETWEEN ? AND ? ORDER BY t.order_id, t.seq""", (s, e)):
        tps.setdefault(t["order_id"], []).append(t)
    odate = {r["id"]: r for r in db.q("""SELECT id, date, gross-discount-refund+shipping_charged rev FROM orders
                                          WHERE channel='shopify' AND date BETWEEN ? AND ?""", (s, e))}
    lengths, lag, paths, switch = {}, {}, {}, 0
    for oid, ts in tps.items():
        n = len(ts)
        lengths[min(n, 5)] = lengths.get(min(n, 5), 0) + 1
        d = (date.fromisoformat(odate[oid]["date"]) - date.fromisoformat(ts[0]["date"])).days
        b = "same day" if d == 0 else "1-3 days" if d <= 3 else "4-7 days" if d <= 7 else "8-14 days" if d <= 14 else "15+ days"
        lag[b] = lag.get(b, 0) + 1
        keys = []
        for t in ts:
            k = _key(t, "channel") + (" view" if t["kind"] == "view" else "")
            if not keys or keys[-1] != k:
                keys.append(k)
        p = " → ".join(keys)
        g = paths.setdefault(p, {"path": p, "orders": 0, "revenue": 0.0})
        g["orders"] += 1
        g["revenue"] += odate[oid]["rev"]
        if _key(ts[0], "channel") != _key(ts[-1], "channel"):
            switch += 1
    total = len(tps)
    recent = sorted(tps, key=lambda i: odate[i]["date"], reverse=True)[:25]
    return {"window": [s, e], "orders": total,
            "touches": [{"touches": f"{k}{'+' if k == 5 else ''}", "orders": v, "pct": pct(v, total)} for k, v in sorted(lengths.items())],
            "days_to_convert": [{"bucket": b, "orders": lag.get(b, 0), "pct": pct(lag.get(b, 0), total)}
                                for b in ("same day", "1-3 days", "4-7 days", "8-14 days", "15+ days")],
            "top_paths": [p | {"revenue": round(p["revenue"], 2)} for p in sorted(paths.values(), key=lambda p: -p["orders"])[:15]],
            "first_last_differ_pct": pct(switch, total),
            "recent": [{"order_id": i, "date": odate[i]["date"], "revenue": round(odate[i]["rev"], 2),
                        "path": " → ".join(_key(t, "channel") + (" (view)" if t["kind"] == "view" else "") for t in tps[i])} for i in recent],
            "headline": f"{total} orders; {pct(sum(v for k, v in lengths.items() if k > 1), total)}% had more than one touch and "
                        f"{pct(switch, total)}% started on a different channel than they ended"}


# ---------------------------------------------------------------------------------------------------------------------
# Cohorts and LTV, product analytics (Triple Whale / Northbeam)
# ---------------------------------------------------------------------------------------------------------------------
@tool("measure.cohorts", "Customer cohorts and lifetime value: customers grouped by the month (or channel) of their "
      "first order, with cumulative net revenue per customer and the share who ordered again after 30, 60 and 90 days.",
      {"by": {"type": "string", "description": "month or channel"}})
def cohorts(by="month"):
    if not journeys.available():
        return {"rows": [], "unknown": journeys.UNAVAILABLE, "headline": journeys.UNAVAILABLE}
    last = today()
    custs = db.q("SELECT * FROM customers WHERE pre_period=0")
    orders = {}
    for r in db.q("""SELECT oc.customer_id c, o.date, gross-discount-refund+shipping_charged rev FROM orders o
                     JOIN order_customer oc ON oc.order_id=o.id ORDER BY o.date"""):
        orders.setdefault(r["c"], []).append(r)
    groups = {}
    for c in custs:
        k = c["first_date"][:7] if by != "channel" else c["first_channel"]
        g = groups.setdefault(k, {"cohort": k, "customers": 0, "rev": {0: 0.0, 30: 0.0, 60: 0.0, 89: 0.0},
                                  "repeat": {30: 0, 60: 0, 89: 0}, "eligible": {30: 0, 60: 0, 89: 0}, "orders": 0})
        g["customers"] += 1
        first = date.fromisoformat(c["first_date"])
        os_ = orders.get(c["id"], [])
        g["orders"] += len(os_)
        for h in (0, 30, 60, 89):
            g["rev"][h] += sum(o["rev"] for o in os_ if (date.fromisoformat(o["date"]) - first).days <= h)
        for h in (30, 60, 89):
            if (last - first).days >= h:
                g["eligible"][h] += 1
                if sum(1 for o in os_ if (date.fromisoformat(o["date"]) - first).days <= h) > 1:
                    g["repeat"][h] += 1
    rows = []
    for k in sorted(groups):
        g = groups[k]
        n = g["customers"]
        rows.append({"cohort": k, "customers": n, "orders_per_customer": div(g["orders"], n),
                     "ltv_first_order": div(g["rev"][0], n), "ltv_30d": div(g["rev"][30], n) if g["eligible"][30] else None,
                     "ltv_60d": div(g["rev"][60], n) if g["eligible"][60] else None, "ltv_90d": div(g["rev"][89], n) if g["eligible"][89] else None,
                     "repeat_30d_pct": pct(g["repeat"][30], g["eligible"][30]), "repeat_60d_pct": pct(g["repeat"][60], g["eligible"][60]),
                     "repeat_90d_pct": pct(g["repeat"][89], g["eligible"][89])})
    rows.sort(key=lambda r: -r["customers"] if by == "channel" else 0)
    best = max((r for r in rows if r["repeat_30d_pct"] is not None), key=lambda r: r["repeat_30d_pct"], default=None)
    return {"by": by, "rows": rows,
            "note": "Customers who first bought before the data starts are left out. A figure is blank until every customer in "
                    "the cohort has had that many days. Customer IDs are invented for the demo store.",
            "headline": f"{sum(r['customers'] for r in rows)} new customers in {len(rows)} cohorts"
                        + (f"; {best['cohort']} repeats most ({best['repeat_30d_pct']}% within 30 days)" if best else "")}


@tool("measure.product_analytics", "Product analytics: per product family (or SKU) orders, net revenue, the share bought "
      "by new customers, the repeat rate of its buyers, ad spend on ads that feature it and the store ROAS of those ads.",
      {"level": {"type": "string", "description": "family or sku"}}, dates=True)
def product_analytics(level="family", start=None, end=None):
    s, e = window(start, end)
    col = "p.family" if level != "sku" else "p.sku"
    rows = db.q(f"""SELECT {col} k, COUNT(DISTINCT o.id) orders, SUM(l.revenue) revenue, SUM(l.qty) units,
                           SUM(o.new_customer) new_lines, COUNT(*) lines
                    FROM order_lines l JOIN orders o ON o.id=l.order_id JOIN products p ON p.sku=l.sku
                    WHERE o.date BETWEEN ? AND ? GROUP BY 1""", (s, e))
    fam_ads = {g["group"]: g for g in metrics.group(metrics.ads_perf(s, e), "family")} if level != "sku" else {}
    repeat = {}
    if journeys.available():
        last_order = {r["c"]: r["d"] for r in db.q("""SELECT oc.customer_id c, MAX(o.date) d FROM orders o
                                                     JOIN order_customer oc ON oc.order_id=o.id GROUP BY 1""")}
        for r in db.q(f"""SELECT {col} k, oc.customer_id c, MIN(o.date) first FROM order_lines l JOIN orders o ON o.id=l.order_id
                          JOIN products p ON p.sku=l.sku JOIN order_customer oc ON oc.order_id=o.id
                          WHERE o.date BETWEEN ? AND ? GROUP BY 1,2""", (s, e)):
            g = repeat.setdefault(r["k"], [0, 0])
            g[0] += 1
            g[1] += 1 if last_order.get(r["c"], "") > r["first"] else 0
    out = []
    for r in rows:
        a = fam_ads.get(r["k"], {})
        out.append({"key": r["k"], "orders": r["orders"], "units": r["units"], "revenue": round(r["revenue"], 2),
                    "new_customer_pct": pct(r["new_lines"], r["lines"]),
                    "repeat_rate_pct": pct(repeat[r["k"]][1], repeat[r["k"]][0]) if r["k"] in repeat else None,
                    "ad_spend": round(a.get("spend", 0), 2) or None, "ads": a.get("ads"), "ad_store_roas": a.get("store_roas"),
                    "ad_store_cpa": a.get("store_cpa")})
    out.sort(key=lambda r: -r["revenue"])
    adv = [r for r in out if r["ad_spend"]]
    best = max(adv, key=lambda r: r["ad_store_roas"] or 0) if adv else None
    return {"window": [s, e], "level": level, "rows": out,
            "headline": (f"{out[0]['key']} sells most ({money(out[0]['revenue'])})" if out else "No product sales")
                        + (f"; ads featuring {best['key']} return {best['ad_store_roas']}x in store revenue" if best else "")}


# ---------------------------------------------------------------------------------------------------------------------
# Profit benchmarks (Northbeam)
# ---------------------------------------------------------------------------------------------------------------------
@tool("measure.benchmarks", "Profit benchmarks: every campaign or ad against the owner's targets (break-even ROAS and "
      "target CPA from the goals, or a per-platform override), marked above, near or below target, with the spend at "
      "stake below target.", {"level": {"type": "string", "description": "campaign or ad"}}, dates=True)
def benchmarks(level="campaign", start=None, end=None):
    s, e = window(start, end)
    goals = db.kv_get("goals") or {}
    over = db.kv_get("benchmarks") or {}
    ads = metrics.ads_perf(s, e)
    if level == "campaign":
        camps = {c["id"]: c for c in db.q("SELECT * FROM campaigns")}
        for a in ads:
            a["campaign_name"] = f"{a['platform']} · {camps[a['campaign_id']]['name']}"
        items = metrics.group(ads, "campaign_name")
        for g in items:
            g["platform"] = g["group"].split(" · ")[0]
    else:
        items = [a | {"group": a["name"]} for a in ads]
    rows = []
    for g in items:
        t = over.get(g["platform"], {})
        roas_t, cpa_t = t.get("roas", goals.get("breakeven_roas")), t.get("cpa", goals.get("target_cpa"))
        r = g["store_roas"]
        status = "no orders" if not r else "above target" if r >= roas_t * 1.1 else "near target" if r >= roas_t * 0.9 else "below target"
        rows.append({"key": g["group"], "platform": g["platform"], "spend": g["spend"], "store_roas": r, "target_roas": roas_t,
                     "store_cpa": g["store_cpa"], "target_cpa": cpa_t, "contribution": g["contribution"], "status": status})
    rows.sort(key=lambda r: -r["spend"])
    below = [r for r in rows if r["status"] in ("below target", "no orders")]
    return {"window": [s, e], "level": level, "targets": {"breakeven_roas": goals.get("breakeven_roas"),
                                                          "target_cpa": goals.get("target_cpa"), "per_platform": over},
            "rows": rows, "spend_below_target": round(sum(r["spend"] for r in below), 2),
            "headline": f"{sum(1 for r in rows if r['status'] == 'above target')} of {len(rows)} {level}s above target; "
                        f"{money(sum(r['spend'] for r in below))} spent below it"}


@tool("measure.benchmarks_save", "Set a per-platform target that overrides the goals (owner only). 'targets' is JSON like "
      "{\"meta\": {\"roas\": 1.8, \"cpa\": 28}}.", {"targets": {"type": "string"}}, writes=True, owner_only=True)
def benchmarks_save(targets="{}"):
    t = json.loads(targets) if isinstance(targets, str) else targets
    clean = {p: {k: float(v) for k, v in d.items() if k in ("roas", "cpa")} for p, d in t.items() if p in ("meta", "google", "tiktok")}
    db.kv_set("benchmarks", clean)
    return {"ok": True, "per_platform": clean, "headline": f"Targets saved for {', '.join(clean) or 'no platform'}"}


# ---------------------------------------------------------------------------------------------------------------------
# Post-purchase survey (Triple Whale)
# ---------------------------------------------------------------------------------------------------------------------
SURVEY_TO_CHANNEL = {"Facebook or Instagram": "meta", "TikTok": "tiktok", "Google search": "google or organic search",
                     "Email from you": "email", "Amazon": "amazon"}


@tool("measure.survey", "Post-purchase survey ('How did you hear about us?'): answers and response rate, set against the "
      "first click the pixel saw for the same orders, so the channels that clicks miss (word of mouth, podcasts, "
      "influencers) show up.", dates=True)
def survey(start=None, end=None):
    s, e = window(start, end)
    if not journeys.available():
        return {"window": [s, e], "rows": [], "unknown": journeys.UNAVAILABLE, "headline": journeys.UNAVAILABLE}
    n_orders = db.one("SELECT COUNT(*) n FROM orders WHERE channel='shopify' AND date BETWEEN ? AND ?", (s, e))["n"]
    ans = db.q("""SELECT sv.answer, sv.order_id FROM survey sv JOIN orders o ON o.id=sv.order_id
                  WHERE o.channel='shopify' AND o.date BETWEEN ? AND ?""", (s, e))
    first = {r["order_id"]: (r["platform"] or r["channel"]) for r in db.q(
        """SELECT t.order_id, t.channel, t.platform FROM touchpoints t JOIN survey sv ON sv.order_id=t.order_id
           JOIN orders o ON o.id=t.order_id WHERE t.seq=1 AND o.date BETWEEN ? AND ?""", (s, e))}
    counts, agree = {}, {}
    for a in ans:
        counts[a["answer"]] = counts.get(a["answer"], 0) + 1
        ch = SURVEY_TO_CHANNEL.get(a["answer"])
        f_ = first.get(a["order_id"])
        if ch:
            g = agree.setdefault(a["answer"], [0, 0])
            g[0] += 1
            g[1] += 1 if f_ and f_ in ch else 0
    n = len(ans)
    first_counts = {}
    for a in ans:
        k = first.get(a["order_id"], "unknown")
        first_counts[k] = first_counts.get(k, 0) + 1
    rows = [{"answer": k, "responses": v, "pct": pct(v, n), "trackable": k in SURVEY_TO_CHANNEL,
             "first_click_agrees_pct": pct(agree[k][1], agree[k][0]) if k in agree else None}
            for k, v in sorted(counts.items(), key=lambda x: -x[1])]
    untracked = sum(r["responses"] for r in rows if not r["trackable"])
    return {"window": [s, e], "orders": n_orders, "responses": n, "response_rate_pct": pct(n, n_orders), "rows": rows,
            "first_click": [{"channel": k, "responses": v, "pct": pct(v, n)} for k, v in sorted(first_counts.items(), key=lambda x: -x[1])],
            "untracked_pct": pct(untracked, n),
            "note": "Answers are invented for the demo store. In a real store the question sits on the thank-you page.",
            "headline": f"{n} answers ({pct(n, n_orders)}% of orders); {pct(untracked, n)}% name a source no click can track "
                        f"(friend or family, podcast, influencer, other)"}


# ---------------------------------------------------------------------------------------------------------------------
# Marketing-mix estimate (Northbeam MMM+, simplified)
# ---------------------------------------------------------------------------------------------------------------------
def _solve(X, y):
    """Least squares by the normal equations (small, dense)."""
    k = len(X[0])
    A = [[sum(X[r][i] * X[r][j] for r in range(len(X))) for j in range(k)] for i in range(k)]
    b = [sum(X[r][i] * y[r] for r in range(len(X))) for i in range(k)]
    for i in range(k):
        A[i][i] += 1e-6
    for c in range(k):
        p = max(range(c, k), key=lambda r: abs(A[r][c]))
        A[c], A[p], b[c], b[p] = A[p], A[c], b[p], b[c]
        for r in range(c + 1, k):
            f_ = A[r][c] / A[c][c]
            for j in range(c, k):
                A[r][j] -= f_ * A[c][j]
            b[r] -= f_ * b[c]
    x = [0.0] * k
    for i in reversed(range(k)):
        x[i] = (b[i] - sum(A[i][j] * x[j] for j in range(i + 1, k))) / A[i][i]
    return x


@tool("measure.mix", "Marketing-mix estimate: a regression of daily net sales on each platform's spend (with carry-over "
      "from earlier days), a weekend effect and the trend, giving each platform's estimated contribution and return per "
      "dollar, and a budget shift that stays inside the owner's limit. An estimate from a short series, not a measurement.",
      {"carryover": {"type": "number", "description": "Share of a day's ad effect that carries to the next day, 0 to 0.9"}}, dates=True)
def mix(carryover=0.5, start=None, end=None):
    s, e = window(start, end, 90)
    days = _daily(s, e)
    ds = list(days)
    plats = [p for p in ("meta", "google", "tiktok") if sum(days[d][f"{p}_spend"] for d in ds) > 0]
    if len(ds) < 28 or not plats:
        return {"window": [s, e], "headline": "Needs at least 28 days with ad spend"}
    ad = {p: [] for p in plats}
    for p in plats:
        carry = 0.0
        for d in ds:
            carry = days[d][f"{p}_spend"] + float(carryover) * carry
            ad[p].append(carry)
    y = [days[d]["net_sales"] for d in ds]
    active = list(plats)
    for _ in range(len(plats)):
        X = [[1.0, i / len(ds), 1.0 if date.fromisoformat(d).weekday() >= 5 else 0.0] + [ad[p][i] for p in active] for i, d in enumerate(ds)]
        coef = _solve(X, y)
        neg = [p for p, c in zip(active, coef[3:]) if c < 0]
        if not neg:
            break
        active = [p for p in active if p not in neg]
    fit = [sum(c * v for c, v in zip(coef, row)) for row in X]
    my = sum(y) / len(y)
    r2 = 1 - sum((a - b) ** 2 for a, b in zip(y, fit)) / sum((a - my) ** 2 for a in y)
    rows = []
    for p in plats:
        c = coef[3 + active.index(p)] if p in active else 0.0
        contrib = c * sum(ad[p])
        sp = sum(days[d][f"{p}_spend"] for d in ds)
        rows.append({"platform": p, "spend": round(sp, 2), "estimated_sales": round(contrib, 2),
                     "estimated_return_per_dollar": round(contrib / sp, 2) if sp else None,
                     "share_of_sales_pct": pct(contrib, sum(y))})
    base = sum(y) - sum(r["estimated_sales"] for r in rows)
    goals = db.kv_get("goals") or {}
    lim = goals.get("max_daily_budget_change_pct", 20)
    ranked = sorted([r for r in rows if r["estimated_return_per_dollar"] is not None], key=lambda r: r["estimated_return_per_dollar"])
    shift = None
    if len(ranked) >= 2 and ranked[-1]["estimated_return_per_dollar"] > ranked[0]["estimated_return_per_dollar"]:
        lo, hi = ranked[0], ranked[-1]
        move = round(lo["spend"] / len(ds) * lim / 100, 2)
        gain = round(move * (hi["estimated_return_per_dollar"] - lo["estimated_return_per_dollar"]), 2)
        shift = {"from": lo["platform"], "to": hi["platform"], "per_day": move, "limit_pct": lim, "estimated_daily_sales_gain": gain,
                 "text": f"Move about {money(move)} a day ({lim}% of {lo['platform']}'s daily spend, your limit) to {hi['platform']}: "
                         f"an estimated {money(gain)} more sales a day. Prepared only; nothing is changed."}
    return {"window": [s, e], "days": len(ds), "carryover": carryover, "r_squared": round(r2, 3), "rows": rows,
            "baseline_sales": round(base, 2), "baseline_pct": pct(base, sum(y)), "shift": shift,
            "caveats": ["A regression on a short daily series: it finds what moved with sales, and season or promotions "
                        "that line up with spend can inflate a platform's figure.",
                        "Spend that never changes cannot be measured; a platform with a negative estimate is set to zero.",
                        "Check a large shift with an incrementality test before acting."],
            "headline": f"Model explains {round(100 * r2)}% of daily sales; " +
                        ", ".join(f"{r['platform']} {r['estimated_return_per_dollar']}x" for r in rows) +
                        (f"; {shift['text']}" if shift else "")}


# ---------------------------------------------------------------------------------------------------------------------
# KPI alerts and scheduled reports (Triple Whale Lighthouse / Moby automations)
# ---------------------------------------------------------------------------------------------------------------------
DEFAULT_RULES = [
    {"id": 1, "name": "MER below 2.5", "metric": "mer", "op": "below", "threshold": 2.5, "window_days": 7},
    {"id": 2, "name": "Cost per new customer up 20%", "metric": "ncpa", "op": "up_pct", "threshold": 20, "window_days": 7},
    {"id": 3, "name": "Net sales down 15%", "metric": "net_sales", "op": "down_pct", "threshold": 15, "window_days": 7},
    {"id": 4, "name": "Conversion rate below 2%", "metric": "conversion_rate", "op": "below", "threshold": 2, "window_days": 3},
]
OPS = {"below": "falls below", "above": "rises above", "up_pct": "rises by more than (%)", "down_pct": "falls by more than (%)"}


@tool("measure.alerts", "KPI alerts: checks every alert rule against the latest days (and the same number of days before) "
      "and lists which fired, with the values. Also returns the rules.")
def alerts():
    rules = db.kv_get("alert_rules") or DEFAULT_RULES
    t = today()
    out = []
    for r in rules:
        n = int(r["window_days"])
        cur = _daily((t - timedelta(days=n - 1)).isoformat(), t.isoformat())
        prev = _daily((t - timedelta(days=2 * n - 1)).isoformat(), (t - timedelta(days=n)).isoformat())
        v, p = _value(r["metric"], list(cur.values())), _value(r["metric"], list(prev.values()))
        ch = pct(v - p, abs(p)) if v is not None and p else None
        fired = (r["op"] == "below" and v is not None and v < r["threshold"]) or \
                (r["op"] == "above" and v is not None and v > r["threshold"]) or \
                (r["op"] == "up_pct" and ch is not None and ch > r["threshold"]) or \
                (r["op"] == "down_pct" and ch is not None and ch < -r["threshold"])
        out.append(r | {"label": CAT[r["metric"]]["label"], "value": v, "previous": p, "change_pct": ch, "fired": fired,
                        "rule": f"{CAT[r['metric']]['label']} {OPS[r['op']]} {r['threshold']} over {n} days"})
    fired = [o for o in out if o["fired"]]
    return {"as_of": t.isoformat(), "rules": out, "fired": fired, "ops": OPS, "metrics": {k: v["label"] for k, v in CAT.items()},
            "headline": f"{len(fired)} of {len(out)} alerts firing" + (": " + "; ".join(f"{f['name']} ({f['value']})" for f in fired) if fired else "")}


@tool("measure.alert_save", "Add or change an alert rule. Give id to change one; leave it out to add. op is below, above, "
      "up_pct or down_pct.", {"id": {"type": "integer"}, "name": {"type": "string"}, "metric": {"type": "string"},
                               "op": {"type": "string"}, "threshold": {"type": "number"}, "window_days": {"type": "integer"},
                               "delete": {"type": "boolean"}}, writes=True)
def alert_save(id=None, name=None, metric="net_sales", op="below", threshold=0, window_days=7, delete=False):
    rules = db.kv_get("alert_rules") or [dict(r) for r in DEFAULT_RULES]
    if delete:
        rules = [r for r in rules if r["id"] != id]
        db.kv_set("alert_rules", rules)
        return {"ok": True, "headline": f"Rule {id} deleted"}
    if metric not in CAT or op not in OPS:
        return {"ok": False, "headline": f"metric must be one of {', '.join(CAT)}; op one of {', '.join(OPS)}"}
    rule = {"id": id or (max([r["id"] for r in rules], default=0) + 1), "name": name or f"{CAT[metric]['label']} {OPS[op]} {threshold}",
            "metric": metric, "op": op, "threshold": float(threshold), "window_days": max(1, int(window_days))}
    rules = [r for r in rules if r["id"] != rule["id"]] + [rule]
    db.kv_set("alert_rules", sorted(rules, key=lambda r: r["id"]))
    return {"ok": True, "rule": rule, "headline": f"Saved rule '{rule['name']}'"}


REPORTS = {"weekly_recap": "Weekly recap (Marketer)", "alerts": "KPI alerts", "board": "Summary board",
           "attribution": "Attribution by channel", "cash_forecast": "13-week cash forecast", "feed": "Ranked insight feed"}
DEFAULT_AUTOMATIONS = [{"id": 1, "name": "Monday recap", "report": "weekly_recap", "cadence": "weekly", "day": "Monday", "to": "owner"},
                       {"id": 2, "name": "Daily alerts", "report": "alerts", "cadence": "daily", "day": "", "to": "owner"}]


def _next_run(a):
    t = today()
    if a["cadence"] == "daily":
        return (t + timedelta(days=1)).isoformat()
    if a["cadence"] == "monthly":
        return ((t.replace(day=28) + timedelta(days=4)).replace(day=1)).isoformat()
    wd = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"].index(a.get("day") or "Monday")
    return (t + timedelta(days=(wd - t.weekday()) % 7 or 7)).isoformat()


@tool("measure.automations", "Scheduled reports: each saved automation with its report, cadence and next run. This build "
      "has no scheduler or email, so a report runs when asked (automation_run).")
def automations():
    items = db.kv_get("automations") or DEFAULT_AUTOMATIONS
    return {"rows": [a | {"report_name": REPORTS.get(a["report"], a["report"]), "next_run": _next_run(a)} for a in items],
            "reports": REPORTS, "headline": f"{len(items)} scheduled report(s); nothing is sent from this build"}


@tool("measure.automation_save", "Add, change or delete a scheduled report. report is one of weekly_recap, alerts, board, "
      "attribution, cash_forecast, feed; cadence daily, weekly or monthly.",
      {"id": {"type": "integer"}, "name": {"type": "string"}, "report": {"type": "string"}, "cadence": {"type": "string"},
       "day": {"type": "string"}, "delete": {"type": "boolean"}}, writes=True)
def automation_save(id=None, name=None, report="weekly_recap", cadence="weekly", day="Monday", delete=False):
    items = db.kv_get("automations") or [dict(a) for a in DEFAULT_AUTOMATIONS]
    if delete:
        db.kv_set("automations", [a for a in items if a["id"] != id])
        return {"ok": True, "headline": f"Automation {id} deleted"}
    if report not in REPORTS or cadence not in ("daily", "weekly", "monthly"):
        return {"ok": False, "headline": f"report one of {', '.join(REPORTS)}; cadence daily, weekly or monthly"}
    a = {"id": id or (max([x["id"] for x in items], default=0) + 1), "name": name or REPORTS[report], "report": report,
         "cadence": cadence, "day": day if cadence == "weekly" else "", "to": "owner"}
    db.kv_set("automations", sorted([x for x in items if x["id"] != a["id"]] + [a], key=lambda x: x["id"]))
    return {"ok": True, "automation": a | {"next_run": _next_run(a)}, "headline": f"Saved '{a['name']}', next run {_next_run(a)}"}


@tool("measure.automation_run", "Run one scheduled report now and return it.", {"id": {"type": "integer"}})
def automation_run(id=1):
    items = db.kv_get("automations") or DEFAULT_AUTOMATIONS
    a = next((x for x in items if x["id"] == id), None)
    if not a:
        return {"headline": f"No automation {id}"}
    from . import insights, ledger, marketer
    fn = {"weekly_recap": marketer.weekly_recap, "alerts": alerts, "board": board, "attribution": attribution,
          "cash_forecast": ledger.cash_forecast, "feed": insights.feed}[a["report"]]
    res = fn()
    return {"automation": a, "report": res, "headline": f"{a['name']}: {res.get('headline', '')}"}
