"""Decision inbox (reference apps: Marketer's context and decisions, Triple Whale's Moby recommendations).

One list of the decisions to make across marketing, finance and product, each with the evidence, the money at
stake, how firm the evidence is, and the options. When nothing clears the bar it says so and why, as a justified
hold, rather than inventing work. Deciding records the choice; accepting a budget or pause item puts it in the
approvals queue. Nothing is ever applied to an ad platform, a bank or a supplier.
"""
import hashlib
import json

from .. import db
from ..registry import tool, window, money, today
from . import finaloop, ledger, marketer, measure

MIN_IMPACT = 150  # dollars over the period; smaller items are listed as watch, not decide


def _id(source, title):
    return hashlib.sha1(f"{source}|{title}".encode()).hexdigest()[:10]


def _state():
    return db.kv_get("decision_state") or {}


def _candidates(s, e):
    """Items bound to the window [s, e]. Live items (budgets, stock, cash, alerts) only when the window reaches today."""
    out = []
    current = e >= today().isoformat()

    def add(area, title, why, impact, confidence, options, source, kind, ref=None):
        out.append({"id": _id(source, title), "area": area, "title": title, "why": why,
                    "impact": None if impact is None else round(impact, 2), "confidence": confidence,
                    "options": options, "source": source, "kind": kind, "ref": ref})

    # marketing: budget, pauses, fatigue (inside the owner's rules) - live, so only for the current month
    sug = marketer.suggestions() if current else {"rows": [], "held": []}
    platform_basis = db.kv_get("attribution") == "platform"
    for r in sug["rows"]:
        conf = "low" if platform_basis else "high" if r["kind"] in ("pause_ad", "scale_budget") else "medium"
        add("marketing", r["title"], r["why"], r["impact_14d"], conf,
            ["Do it (adds it to approvals)", "Hold", "Dismiss"], "marketer.suggestions", r["kind"], r)
    for h in sug["held"][:3]:
        add("marketing", f"Hold the increase on {h['name']}", f"It beats break-even (store ROAS {h['store_roas']}) but "
            f"{h['held_because']}.", None, "high", ["Keep holding", "Dismiss"], "marketer.suggestions", "hold", h)
    # measurement: campaigns below the owner's targets
    for b in [r for r in measure.benchmarks(start=s, end=e)["rows"] if r["status"] in ("below target", "no orders")][:3]:
        add("marketing", f"Review {b['key']}: below target", f"Store ROAS {b['store_roas']} against a target of "
            f"{b['target_roas']} on {money(b['spend'])} spend; contribution {money(b['contribution'])}.",
            max(0, -b["contribution"]), "medium", ["Review", "Hold", "Dismiss"], "measure.benchmarks", "review_campaign")
    # finance: payouts, books, cash
    for i in [i for i in finaloop.reconciliation()["issues"] if s <= i["sales_date"] <= e]:
        add("finance", f"Chase the {i['status']} payout for {i['sales_date']}", f"Expected {money(i['expected'])}; the bank "
            f"shows {money(i['payout']) if i['payout'] else 'nothing'}.", i["expected"] if i["status"] == "missing" else abs(i["difference"] or 0),
            "high", ["Raise with Shopify Payments", "Hold", "Dismiss"], "finaloop.reconciliation", "chase_payout")
    for i in [i for i in finaloop.amazon_reconciliation()["issues"] if s <= i["settled"] <= e]:
        add("finance", f"Check the Amazon settlement of {i['settled']}", f"Expected {money(i['expected'])}, received "
            f"{money(i['received'])}.", abs(i["difference"]), "high", ["Open a case with Amazon", "Hold", "Dismiss"],
            "finaloop.amazon_reconciliation", "chase_payout")
    unc = db.one("""SELECT COUNT(*) n, COALESCE(-SUM(CASE WHEN amount<0 THEN amount ELSE 0 END),0) v FROM bank_txn
                    WHERE category IS NULL AND date BETWEEN ? AND ?""", (s, e))
    susp, n = unc["v"], unc["n"]
    if n:
        add("finance", f"Categorise {n} bank lines in suspense", f"{money(susp)} sits in suspense, so the books cannot "
            f"be closed and the P&L understates costs.", susp, "high", ["Open the bank feed", "Hold"], "finaloop.transactions", "categorise")
    fc = ledger.cash_forecast() if current else {}
    if fc.get("lowest") and fc["lowest"]["week"] and fc["lowest"]["closing_cash"] < 50000:
        add("finance", f"Cash falls to {money(fc['lowest']['closing_cash'])} in week {fc['lowest']['week']}",
            fc["headline"], 50000 - fc["lowest"]["closing_cash"], "medium", ["Plan funding or cut spend", "Hold"],
            "ledger.cash_forecast", "cash")
    # product: stock
    for r in (finaloop._inventory() if current else []):
        if r["status"] in ("reorder now", "stockout before next delivery"):
            daily_rev = (r["sold_per_day_28d"] or 0) * (db.one("SELECT price FROM products WHERE sku=?", (r["sku"],))["price"] or 0)
            add("product", f"Reorder {r['sku']} ({r['status']})", f"{r.get('days_of_cover')} days of cover; lead time "
                f"{r.get('lead_days')} days.", daily_rev * 14, "high", ["Raise a purchase order", "Hold", "Dismiss"],
                "finaloop.inventory", "reorder")
    # alerts that fired
    for a in (measure.alerts()["fired"] if current else []):
        add("marketing", f"Alert: {a['name']}", f"{a['label']} is {a['value']} ({a['rule']}).", None, "medium",
            ["Investigate", "Dismiss"], "measure.alerts", "alert")
    return out


LIMIT = 3  # Leo, 9 Dec: up to three evidence-backed decisions


def data_revision():
    """A fingerprint of the data the decisions rest on; any import or correction changes it."""
    parts = [db.one(q) for q in ("SELECT COUNT(*) n, ROUND(COALESCE(SUM(gross),0),2) v FROM orders",
                                 "SELECT COUNT(*) n, ROUND(COALESCE(SUM(spend),0),2) v, COALESCE(SUM(purchases),0) p FROM ad_daily",
                                 "SELECT COUNT(*) n, ROUND(COALESCE(SUM(amount),0),2) v FROM bank_txn",
                                 "SELECT COUNT(*) n, COALESCE(SUM(remaining),0) v FROM fifo_layers")]
    return hashlib.sha1(json.dumps([dict(p) for p in parts] + [(db.kv_get("workspace") or {}).get("imported_at")], default=str).encode()).hexdigest()[:10]


def _month_window(month):
    from . import paid
    months = paid._months()
    month = month if month in months else months[-1]
    s, e, _ = paid._bounds(month)
    return month, months, s, e


@tool("decisions.inbox", "Decision inbox (Business Intelligence) for one month, across marketing, finance and product: up "
      "to three decisions worth making, ranked by money at stake, each with its evidence, how firm that evidence is and "
      "the options; smaller items as watch items; an explicit, justified hold when nothing clears the bar. Opening it only "
      "reads. Every item is bound to the month and the data revision; decisions saved earlier keep the evidence they were "
      "made on, and ones from other months or an older data revision are labelled as such.",
      {"month": {"type": "string", "description": "YYYY-MM; default the latest month"}, "show_decided": {"type": "boolean"}})
def inbox(month=None, show_decided=False):
    month, months, s, e = _month_window(month)
    rev = data_revision()
    st = _state()
    items = []
    for c in _candidates(s, e):
        saved = st.get(c["id"], {})
        same_month = saved.get("month") in (None, month)
        c["status"] = saved.get("status", "open") if same_month else "open"
        c["note"] = saved.get("note") if same_month else None
        c["binding"] = {"month": month, "window": [s, e], "data_revision": rev}
        if show_decided or c["status"] == "open":
            items.append(c)
    rank = {"high": 0, "medium": 1, "low": 2}
    items.sort(key=lambda c: (-(c["impact"] or 0), rank[c["confidence"]]))
    decide = [c for c in items if c["status"] == "open" and (c["impact"] or 0) >= MIN_IMPACT and c["kind"] != "hold"][:LIMIT]
    rest = [c for c in items if c not in decide]
    hold = None
    if not decide:
        reasons = [c["why"] for c in items if c["kind"] == "hold"][:2] or ["no change clears the bar of " + money(MIN_IMPACT) + " at stake"]
        hold = {"title": "Hold: no change is justified right now", "why": "; ".join(reasons),
                "revisit": "Revisit after the next weekly recap or when an alert fires."}
    areas = {a: sum(1 for c in decide if c["area"] == a) for a in ("marketing", "finance", "product")}
    history = []
    for k, v in st.items():
        label = ("this month" if v.get("month") == month else f"from {v.get('month')}") + \
                ("" if v.get("data_revision") == rev else " · data corrected since; evidence shown as it was when decided")
        history.append({"id": k, "title": v.get("title"), "status": v.get("status"), "month": v.get("month"), "decided": v.get("decided"),
                        "label": label, "evidence_when_decided": v.get("evidence"), "current_month": v.get("month") == month})
    history.sort(key=lambda h: (not h["current_month"], h.get("decided") or ""), reverse=False)
    return {"month": month, "months": months, "window": [s, e], "binding": {"month": month, "data_revision": rev},
            "read_only": True, "decide": decide, "watch": rest, "hold": hold, "by_area": areas, "history": history,
            "headline": (f"{len(decide)} decisions worth {money(sum(c['impact'] or 0 for c in decide))}: "
                         + "; ".join(c["title"] for c in decide[:3])) if decide else hold["title"] + " (" + hold["why"] + ")"}


@tool("decisions.decide", "Record a decision on an inbox item (owner only): do, hold or dismiss, with an optional note. "
      "'do' on a budget, pause or refresh item adds it to the approvals queue; nothing is applied to any platform.",
      {"id": {"type": "string"}, "decision": {"type": "string"}, "note": {"type": "string"}, "month": {"type": "string"}}, writes=True, owner_only=True)
def decide(id=None, decision="do", note="", month=None):
    if decision not in ("do", "hold", "dismiss", "reopen"):
        return {"ok": False, "headline": "decision is do, hold, dismiss or reopen"}
    month, _, s_, e_ = _month_window(month)
    item = next((c for c in _candidates(s_, e_) if c["id"] == id), None)
    if not item:
        return {"ok": False, "headline": f"No open item {id}; it may have resolved itself"}
    st = _state()
    if decision == "reopen":
        st.pop(id, None)
        db.kv_set("decision_state", st)
        return {"ok": True, "headline": f"Reopened: {item['title']}"}
    st[id] = {"status": {"do": "accepted", "hold": "held", "dismiss": "dismissed"}[decision], "note": note,
              "decided": today().isoformat(), "title": item["title"], "area": item["area"], "month": month,
              "data_revision": data_revision(),
              "evidence": {"why": item["why"], "impact": item["impact"], "confidence": item["confidence"], "source": item["source"]}}
    db.kv_set("decision_state", st)
    queued = False
    if decision == "do" and item["kind"] in ("scale_budget", "pause_ad", "review_ad", "refresh_creative"):
        if not db.one("SELECT 1 x FROM actions WHERE title=? AND status='pending'", (item["title"],)):
            db.x("INSERT INTO actions(created,app,kind,title,detail,status) VALUES(?,?,?,?,?,?)",
                 (today().isoformat(), "decisions", item["kind"], item["title"], json.dumps(item["ref"] or {}), "pending"))
        queued = True
    return {"ok": True, "queued": queued, "headline": f"{st[id]['status'].title()}: {item['title']}"
                                                      + (" (added to approvals; nothing applied to the platform)" if queued else "")}
