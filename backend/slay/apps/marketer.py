"""Marketing command centre (reference app: Marketer).

One view of store, Meta, Google, TikTok and email; attribution gaps between what platforms claim and what the store
saw; campaign tree; anomaly watch; budget suggestions that wait for the owner; an approvals queue; weekly recap.

Suggestions are prepared, never applied: this code has no write access to any ad platform.
"""
import json
from datetime import date, timedelta

from .. import db, metrics
from ..registry import tool, window, prev_window, div, pct, money, today


def _blend(s, e):
    o = metrics.orders_sum(s, e)
    shop = metrics.orders_sum(s, e, "channel='shopify'")
    spend = metrics.ad_spend(s, e)
    total = sum(v["spend"] for v in spend.values())
    new = shop["new_customers"]
    return {"net_revenue": o["net_revenue"], "orders": o["orders"], "ad_spend": round(total, 2),
            "mer": div(o["net_revenue"], total), "new_customers": new, "blended_cac": div(total, new),
            "aov": div(shop["net_revenue"], shop["orders"]),
            "contribution": round(o["net_revenue"] - o["cogs"] - o["fulfilment"] - o["fees"] - total, 2)}


@tool("marketer.overview", "Blended marketing overview: net revenue, ad spend, MER (revenue / ad spend), new "
      "customers, blended CAC, AOV and contribution, against the previous period, with a per-channel table and a "
      "daily series.", dates=True, compare=True)
def overview(start=None, end=None, compare_start=None, compare_end=None):
    s, e = window(start, end)
    ps, pe = prev_window(s, e, compare_start, compare_end)
    cur, prev = _blend(s, e), _blend(ps, pe)
    kpis = [{"key": k, "value": cur[k], "previous": prev[k],
             "change_pct": pct(cur[k] - prev[k], abs(prev[k])) if prev[k] else None} for k in cur]
    spend = metrics.ad_spend(s, e)
    tracked = {r["source"]: r for r in db.q(
        """SELECT source, COUNT(*) orders, ROUND(SUM(gross-discount-refund+shipping_charged),2) revenue,
                  ROUND(SUM(gross-discount-refund+shipping_charged-cogs-shipping_cost-fees),2) margin
           FROM orders WHERE date BETWEEN ? AND ? GROUP BY source""", (s, e))}
    channels = []
    for src in dict.fromkeys(["meta", "google", "tiktok", "email", "organic", "direct", "amazon", *tracked, *spend]):
        if src not in tracked and src not in spend:
            continue
        t, sp = tracked.get(src, {"orders": 0, "revenue": 0, "margin": 0}), spend.get(src, {})
        channels.append({"channel": src, "spend": round(sp.get("spend", 0), 2), "platform_purchases": sp.get("purchases"),
                         "platform_roas": div(sp.get("revenue", 0), sp.get("spend", 0)), "store_orders": t["orders"],
                         "store_revenue": t["revenue"], "store_roas": div(t["revenue"], sp.get("spend", 0)),
                         "contribution": round(t["margin"] - sp.get("spend", 0), 2)})
    sp_d = {r["date"]: r["s"] for r in db.q("SELECT date, SUM(spend) s FROM ad_daily WHERE date BETWEEN ? AND ? GROUP BY date", (s, e))}
    daily = db.q("""SELECT date, ROUND(SUM(gross-discount-refund+shipping_charged),2) revenue, COUNT(*) orders
                    FROM orders WHERE date BETWEEN ? AND ? GROUP BY date ORDER BY date""", (s, e))
    for d in daily:
        d["spend"] = round(sp_d.get(d["date"], 0), 2)
        d["mer"] = div(d["revenue"], d["spend"])
    return {"window": [s, e], "previous_window": [ps, pe], "kpis": kpis, "channels": channels, "daily": daily,
            "headline": f"Revenue {money(cur['net_revenue'])} on {money(cur['ad_spend'])} ad spend: MER {cur['mer']} "
                        f"(was {prev['mer']}), blended CAC {money(cur['blended_cac'])}, contribution {money(cur['contribution'])}"}


@tool("marketer.attribution", "Attribution check: purchases each platform claims against orders the store saw "
      "with that platform's UTM tag, the size of the over-claim, email's claimed revenue against tracked email "
      "orders, and how much revenue arrives with no source at all. platform puts one channel first.",
      {"platform": {"type": "string"}}, dates=True)
def attribution(platform=None, start=None, end=None):
    s, e = window(start, end)
    spend = metrics.ad_spend(s, e)
    if db.kv_get("attribution") == "platform":
        shop = metrics.orders_sum(s, e, "channel='shopify'")
        rows = [{"source": p, "spend": round(v["spend"], 2), "claimed_purchases": round(v["purchases"], 1), "store_orders": None, "over_claim_pct": None,
                 "claimed_revenue": round(v["revenue"], 2), "store_revenue": None, "platform_roas": div(v["revenue"], v["spend"]), "store_roas": None}
                for p, v in spend.items()]
        if platform:
            rows.sort(key=lambda r: r["source"] != platform)
        claimed, orders = sum(r["claimed_revenue"] for r in rows), sum(r["claimed_purchases"] for r in rows)
        unknown = ("Unknown per platform: orders in this workspace carry no ad tags, so no platform's claim can be checked against the orders it "
                   "says it drove. Only the total can be compared.")
        return {"window": [s, e], "rows": rows, "shopify_revenue": shop["net_revenue"], "sum_of_claims": round(claimed, 2),
                "claims_vs_actual_pct": pct(claimed, shop["net_revenue"]), "unknown": unknown,
                "advice": "Add UTM tags to ad links and install the pixel so orders can be tied to ads; until then judge spend on MER.",
                "headline": unknown + f" Together the platforms claim {round(orders):,} purchases and {money(claimed)} of revenue, which is "
                            f"{pct(claimed, shop['net_revenue'])}% of Shopify's {money(shop['net_revenue'])} ({shop['orders']:,} orders)."}
    tr = {r["source"]: r for r in db.q("""SELECT source, COUNT(*) n, SUM(gross-discount-refund+shipping_charged) rev
                                          FROM orders WHERE date BETWEEN ? AND ? AND channel='shopify' GROUP BY source""", (s, e))}
    rows = []
    for p in ("meta", "google", "tiktok"):
        sp, t = spend.get(p, {"spend": 0, "purchases": 0, "revenue": 0}), tr.get(p, {"n": 0, "rev": 0})
        rows.append({"source": p, "spend": round(sp["spend"], 2), "claimed_purchases": sp["purchases"],
                     "store_orders": t["n"], "over_claim_pct": pct(sp["purchases"] - t["n"], t["n"]),
                     "claimed_revenue": round(sp["revenue"], 2), "store_revenue": round(t["rev"] or 0, 2),
                     "platform_roas": div(sp["revenue"], sp["spend"]), "store_roas": div(t["rev"] or 0, sp["spend"])})
    em = db.one("SELECT COALESCE(SUM(revenue_claimed),0) v FROM email_daily WHERE date BETWEEN ? AND ?", (s, e))["v"]
    et = tr.get("email", {"n": 0, "rev": 0})
    rows.append({"source": "email", "spend": 0, "claimed_purchases": None, "store_orders": et["n"],
                 "over_claim_pct": pct(em - (et["rev"] or 0), et["rev"] or 0), "claimed_revenue": round(em, 2),
                 "store_revenue": round(et["rev"] or 0, 2), "platform_roas": None, "store_roas": None})
    total = sum(t["rev"] or 0 for t in tr.values())
    claimed = sum(r["claimed_revenue"] for r in rows)
    direct = tr.get("direct", {"rev": 0})["rev"] or 0
    worst = max(rows[:3], key=lambda r: r["over_claim_pct"] or 0)
    focus = next((r for r in rows if r["source"] == platform), None)
    if focus:
        rows = [focus] + [r for r in rows if r is not focus]
    lead = (f"{focus['source'].title()} claims {focus['claimed_purchases']} purchases; the store saw {focus['store_orders']} with its tag "
            f"({focus['over_claim_pct']}% over-claim; platform ROAS {focus['platform_roas']}, store ROAS {focus['store_roas']}). ") if focus else ""
    return {"window": [s, e], "rows": rows, "shopify_revenue": round(total, 2), "sum_of_claims": round(claimed, 2),
            "claims_vs_actual_pct": pct(claimed, total), "untagged_direct_revenue": round(direct, 2),
            "untagged_share_pct": pct(direct, total),
            "note": "Store orders are last-click by UTM tag, so they undercount; platform claims include view-through "
                    "and overlap, so they overcount. The truth sits between; use both columns, never one.",
            "headline": lead + f"Platforms and email together claim {pct(claimed, total)}% of Shopify revenue. "
                        f"{worst['source']} over-claims most ({worst['over_claim_pct']}% more purchases than the store "
                        f"saw); {pct(direct, total)}% of revenue arrives untagged"}


@tool("marketer.campaigns", "Campaign tree: campaign then ad, with spend, platform ROAS, store ROAS, CPA and "
      "contribution. Optional platform filter.", {"platform": {"type": "string"}}, dates=True)
def campaigns(platform=None, start=None, end=None):
    s, e = window(start, end)
    ads = metrics.ads_perf(s, e, platform)
    camps = {c["id"]: c for c in db.q("SELECT * FROM campaigns")}
    out = []
    for g in metrics.group(ads, "campaign_id"):
        c = camps[g["group"]]
        kids = sorted((a for a in ads if a["campaign_id"] == c["id"]), key=lambda a: -a["spend"])
        out.append({"campaign_id": c["id"], "campaign": c["name"], "platform": c["platform"],
                    "daily_budget": c["daily_budget"], "ads": g["ads"], "spend": g["spend"], "roas": g["roas"],
                    "store_roas": g["store_roas"], "cpa": g["cpa"], "store_cpa": g["store_cpa"],
                    "contribution": g["contribution"],
                    "children": [{k: a[k] for k in ("id", "name", "spend", "roas", "store_roas", "cpa", "contribution", "status")} for a in kids]})
    out.sort(key=lambda r: -r["spend"])
    worst = min(out, key=lambda r: r["contribution"]) if out else None
    return {"window": [s, e], "rows": out,
            "headline": f"{len(out)} campaigns; weakest is '{worst['campaign']}' at {money(worst['contribution'])} "
                        f"contribution on {money(worst['spend'])} spend" if worst else "No campaigns"}


@tool("marketer.anomalies", "Anomaly watch: compares the last 7 days with the 21 before for each channel's spend, "
      "CPA, ROAS and click-through rate, plus store conversion signals (refund rate, discount share, AOV). Returns "
      "what moved more than the threshold, with the likely driver.", {"threshold_pct": {"type": "number"}})
def anomalies(threshold_pct=20):
    t = today()
    a0, a1 = (t - timedelta(days=6)).isoformat(), t.isoformat()
    b0, b1 = (t - timedelta(days=27)).isoformat(), (t - timedelta(days=7)).isoformat()
    out = []

    def cmp(label, metric, now, base, bad_when_up, driver=""):
        if now is None or not base:
            return
        ch = 100 * (now - base) / abs(base)
        if abs(ch) >= threshold_pct:
            out.append({"where": label, "metric": metric, "last_7d": round(now, 2), "prior_21d_avg": round(base, 2),
                        "change_pct": round(ch, 1), "severity": "bad" if (ch > 0) == bad_when_up else "good", "likely_driver": driver})
    for plat in ("meta", "google", "tiktok"):
        now = metrics.group([dict(a, all=1) for a in metrics.ads_perf(a0, a1, plat)], "all")
        base = metrics.group([dict(a, all=1) for a in metrics.ads_perf(b0, b1, plat)], "all")
        if not now or not base:
            continue
        n, b = now[0], base[0]
        fat = [a for a in metrics.ads_perf(a0, a1, plat) if a["ctr"] and a["spend"] > 150]
        top = max(fat, key=lambda a: a["spend"])["name"] if fat else ""
        cmp(plat, "daily spend", n["spend"] / 7, b["spend"] / 21, True, "budget or seasonal CPM change")
        cmp(plat, "store CPA", n["store_cpa"], b["store_cpa"], True, f"largest spender this week: {top}")
        cmp(plat, "store ROAS", n["store_roas"], b["store_roas"], False, f"largest spender this week: {top}")
        cmp(plat, "CTR %", n["ctr"], b["ctr"], False, "creative fatigue; see motion.fatigue")
        cmp(plat, "CPM", n["cpm"], b["cpm"], True, "auction pressure (holiday season)")
    on, ob = metrics.orders_sum(a0, a1), metrics.orders_sum(b0, b1)
    cmp("store", "refund share %", pct(on["refunds"], on["gross"]), pct(ob["refunds"], ob["gross"]), True, "check refunded SKUs in finaloop.sku_margins")
    cmp("store", "discount share %", pct(on["discounts"], on["gross"]), pct(ob["discounts"], ob["gross"]), True, "more spend on discount-led ads")
    cmp("store", "orders per day", on["orders"] / 7, ob["orders"] / 21, False, "seasonal demand")
    cmp("store", "AOV", div(on["net_revenue"], on["orders"]), div(ob["net_revenue"], ob["orders"]), False, "product and offer mix")
    out.sort(key=lambda r: (r["severity"] != "bad", -abs(r["change_pct"])))
    bad = [r for r in out if r["severity"] == "bad"]
    return {"rows": out, "headline": f"{len(bad)} things got worse this week"
            + (": " + "; ".join(f"{r['where']} {r['metric']} {r['change_pct']:+}%" for r in bad[:3]) if bad else "")
            + f"; {len(out) - len(bad)} improved"}


def spend_holds():
    """Reasons no budget increase may be proposed right now, from the owner's rules and what can be verified."""
    from . import finaloop
    g, holds = db.kv_get("goals"), []
    if db.kv_get("attribution") == "platform":
        holds.append("per-ad contribution is unverified, because orders carry no ad tags and the figures are platform-reported")
    floor = g.get("min_contribution_margin_pct")
    if floor:
        s, e = window(None, None, 30)
        m = finaloop._pnl(s, e)["contribution_margin_pct"]
        if m is not None and m < float(floor):
            holds.append(f"contribution margin over {s} to {e} is {m}%, below the owner's floor of {floor}%")
    return holds


def sku_evidence(ad_id, s, e):
    """The advertised SKU's own evidence for a spend increase: the ad-to-SKU link, a fresh dated stock reading with
    saleable units and cover beyond the next delivery, and a dated contribution for the same dates. Another SKU's
    evidence never counts. Anything missing is named."""
    from . import finaloop
    out = {"sku": None, "missing": None, "summary": None}
    has = db.one("SELECT name FROM sqlite_master WHERE name='ad_sku'")
    link = db.one("SELECT * FROM ad_sku WHERE ad_id=?", (ad_id,)) if has else None
    if not link:
        out["missing"] = "no ad-to-SKU link for this ad, so its own stock and margin cannot be checked (needed: which SKU it advertises)"
        return out
    sku = out["sku"] = link["sku"]
    snap = db.one("SELECT * FROM stock_snapshots WHERE sku=?", (sku,))
    t = today()
    if not snap:
        out["missing"] = f"no dated stock reading for {sku} (needed: a stock count for {sku})"
        return out
    age = (t - date.fromisoformat(snap["as_of"])).days
    if age > 2:
        out["missing"] = f"the stock reading for {sku} is {age} days old ({snap['as_of']}); needed: a reading from the last 2 days"
        return out
    if (snap["units"] or 0) <= 0:
        out["missing"] = f"{sku} has no saleable stock"
        return out
    inv = next((r for r in finaloop._inventory() if r["sku"] == sku), None)
    if inv and inv["status"] in ("reorder now", "stockout before next delivery"):
        out["missing"] = f"{sku} is short ({inv['status']}, {inv['days_of_cover']} days of cover)"
        return out
    m = finaloop.sku_margins(key=sku, start=s, end=e)
    if not m["rows"]:
        out["missing"] = f"no dated sales or costs for {sku} between {s} and {e} (needed: its contribution for the same dates)"
        return out
    r = m["rows"][0]
    if r["cogs"] <= 0:
        out["missing"] = f"no dated cost for {sku} in {s} to {e} (needed: its unit cost for those dates)"
        return out
    if r["contribution"] <= 0:
        out["missing"] = f"{sku} lost {money(-r['contribution'])} after ads in {s} to {e}"
        return out
    out["summary"] = (f"stock {snap['units']} units counted {snap['as_of']}, {inv['days_of_cover'] if inv else '?'} days of cover; "
                      f"contribution {money(r['contribution'])} ({r['contribution_margin_pct']}%) {s} to {e}")
    out["stock_as_of"], out["units"], out["contribution"] = snap["as_of"], snap["units"], r["contribution"]
    return out


@tool("marketer.suggestions", "Budget and creative suggestions inside the owner's rules (break-even ROAS, maximum "
      "daily budget change): scale ads that beat break-even on store ROAS with positive contribution, cut ads that "
      "lose money after product costs, refresh fatigued ads. queue=true adds them to the approvals queue. Nothing "
      "is ever applied to an ad platform.", {"queue": {"type": "boolean"}}, writes=True)
def suggestions(queue=False):
    from . import finaloop, motion
    g = db.kv_get("goals")
    s, e = window(None, None, 14)
    ads = [a for a in metrics.ads_perf(s, e) if a["status"] == "active" and a["spend"] >= 200]
    step = float(g["max_daily_budget_change_pct"])
    w0 = window(None, None, 7)
    week_spend = sum(v["spend"] for v in metrics.ad_spend(*w0).values())
    cap = round(week_spend / 7 * step / 100, 2)  # the most daily budget the owner allows to be added in a week
    holds = spend_holds()
    short = {}
    for r in finaloop._inventory():
        if r["status"] in ("reorder now", "stockout before next delivery"):
            fam = db.one("SELECT family FROM products WHERE sku=?", (r["sku"],))["family"]
            short.setdefault(fam, []).append(r["sku"])
    out, held, added = [], [], 0.0
    for a in sorted(ads, key=lambda a: -a["contribution"]):
        daily = a["spend"] / 14
        if (a["store_roas"] or 0) >= g["breakeven_roas"] * 1.2 and a["contribution"] > 0:
            raise_by = round(min(daily * step / 100, cap - added), 2)
            ev = sku_evidence(a["id"], s, e)
            why_not = (holds[0] if holds else ev["missing"] if ev["missing"]
                       else "the owner's weekly limit is already used by the increases above" if raise_by <= 0.5 else None)
            if why_not:
                held.append({"ad_id": a["id"], "name": a["name"], "store_roas": a["store_roas"], "contribution": a["contribution"],
                             "held_because": why_not, "sku": ev["sku"], "evidence": ev})
                continue
            added += raise_by
            out.append({"kind": "scale_budget", "ad_id": a["id"], "title": f"Raise daily budget by {money(raise_by)} ({pct(raise_by, daily)}%) on {a['name']}",
                        "why": f"Store ROAS {a['store_roas']} vs break-even {g['breakeven_roas']}; contribution "
                               f"{money(a['contribution'])} in 14 days; advertised SKU {ev['sku']}: {ev['summary']}", "sku_evidence": ev,
                        "from_daily": round(daily, 2),
                        "to_daily": round(daily + raise_by, 2), "impact_14d": round(a["contribution"] * raise_by / daily, 2) if daily else None})
        elif a["contribution"] < -150:
            out.append({"kind": "pause_ad", "ad_id": a["id"], "title": f"Pause {a['name']}",
                        "why": f"Lost {money(-a['contribution'])} after product costs in 14 days (store ROAS "
                               f"{a['store_roas']}, platform claims {a['roas']})", "from_daily": round(daily, 2),
                        "to_daily": 0, "impact_14d": round(-a["contribution"], 2)})
    if db.kv_get("attribution") == "platform":  # a pause on unverified figures is a review, not an instruction
        for r in out:
            if r["kind"] == "pause_ad":
                r["kind"], r["title"] = "review_ad", r["title"].replace("Pause", "Review before pausing")
    for f in motion.fatigue()["rows"][:4]:
        out.append({"kind": "refresh_creative", "ad_id": f["id"], "title": f"Replace fatigued ad {f['name']}",
                    "why": f"CTR fell {f['drop_pct']}% since launch ({f['ctr_first_14d']}% to {f['ctr_last_7d']}%)",
                    "from_daily": None, "to_daily": None, "impact_14d": None})
    out.sort(key=lambda r: (r["kind"] != "scale_budget", -(r["impact_14d"] or 0)))  # increases that passed every check stay visible
    out = out[:12]
    added = sum(r["to_daily"] - r["from_daily"] for r in out if r["kind"] == "scale_budget")
    if queue:
        open_titles = {r["title"] for r in db.q("SELECT title FROM actions WHERE status='pending'")}
        for r in out:
            if r["title"] not in open_titles:
                db.x("INSERT INTO actions(created,app,kind,title,detail,status) VALUES(?,?,?,?,?,?)",
                     (today().isoformat(), "marketer", r["kind"], r["title"], json.dumps(r), "pending"))
    n = {k: sum(1 for r in out if r["kind"] == k) for k in ("scale_budget", "pause_ad", "review_ad", "refresh_creative")}
    limit = {"max_budget_shift_pct_per_week": step, "ad_spend_last_7_days": round(week_spend, 2), "most_daily_budget_that_may_be_added": cap,
             "daily_budget_added_by_these_suggestions": round(added, 2), "within_limit": added <= cap + 0.01}
    lead = (f"No budget increase is proposed: {'; '.join(holds)}. " if holds else
            f"Increases add {money(added)} a day, inside the owner's limit of {step:g}% a week ({money(cap)} a day on {money(week_spend)} spent in the last 7 days). ")
    return {"rules": g, "rows": out, "held": held, "holds": holds, "limit": limit, "queued": bool(queue),
            "advice": ("Hold spend increases until " + "; and ".join(h.split(",")[0] for h in holds) + " is resolved.") if holds else None,
            "headline": lead + f"{len(out)} suggestions: {n['scale_budget']} to scale, {n['pause_ad']} to pause, {n['review_ad']} to review, "
                        f"{n['refresh_creative']} to refresh; {len(held)} increases held back"}


@tool("marketer.actions", "The approvals queue: everything any module has prepared for the owner (budget changes, "
      "pauses, ads to publish) with its status.", {"status": {"type": "string"}})
def actions(status=None):
    rows = db.q("SELECT * FROM actions WHERE (? IS NULL OR status=?) ORDER BY id DESC", (status, status))
    for r in rows:
        r["detail"] = json.loads(r["detail"])
    return {"rows": rows, "headline": f"{sum(1 for r in rows if r['status'] == 'pending')} actions waiting for the owner"}


@tool("marketer.action_decide", "Approve or reject a queued action (owner only). Approval records the decision; "
      "the owner still makes the change in the ad platform, because this build is read-only there.",
      {"action_id": {"type": "integer"}, "decision": {"type": "string"}}, writes=True, owner_only=True)
def action_decide(action_id, decision="approve"):
    st = "approved" if decision == "approve" else "rejected"
    db.x("UPDATE actions SET status=?, decided=? WHERE id=? AND status='pending'", (st, today().isoformat(), action_id))
    return {"ok": True, "headline": f"Action {action_id} {st}. No platform was changed."}


@tool("marketer.goals", "The owner's rules the suggestions must respect: break-even ROAS, target CPA, maximum "
      "daily budget change, monthly ad budget, and month-to-date pacing against it.")
def goals():
    g = db.kv_get("goals")
    t = today()
    mtd = sum(v["spend"] for v in metrics.ad_spend(t.replace(day=1).isoformat(), t.isoformat()).values())
    return {"goals": g, "month_to_date_spend": round(mtd, 2), "budget_used_pct": pct(mtd, g["monthly_ad_budget"]),
            "month_elapsed_pct": pct(t.day, 30),
            "headline": f"{money(mtd)} of the {money(g['monthly_ad_budget'])} monthly budget used "
                        f"({pct(mtd, g['monthly_ad_budget'])}%) with {pct(t.day, 30)}% of the month gone"}


@tool("marketer.goals_update", "Change the owner's rules (owner only). Pass a JSON object in 'changes'.",
      {"changes": {"type": "string"}}, writes=True, owner_only=True)
def goals_update(changes="{}"):
    g = db.kv_get("goals")
    g.update(json.loads(changes) if isinstance(changes, str) else changes)
    db.kv_set("goals", g)
    return {"goals": g, "headline": "Rules updated"}


@tool("marketer.weekly_recap", "Weekly recap: the week's numbers against the week before, the three biggest "
      "changes, the best and worst ad by contribution, stock risks, and the one decision to make.")
def weekly_recap():
    from . import finaloop
    t = today()
    s, e = (t - timedelta(days=6)).isoformat(), t.isoformat()
    ps, pe = prev_window(s, e)
    cur, prev = _blend(s, e), _blend(ps, pe)
    ads = [a for a in metrics.ads_perf(s, e) if a["spend"] > 100]
    best, worst = max(ads, key=lambda a: a["contribution"]), min(ads, key=lambda a: a["contribution"])
    an = anomalies()["rows"][:3]
    risks = [r for r in finaloop._inventory() if r["status"] in ("reorder now", "stockout before next delivery")]
    sug = suggestions()["rows"]
    decision = sug[0] if sug else None
    return {"window": [s, e], "this_week": cur, "last_week": prev, "biggest_changes": an,
            "best_ad": {k: best[k] for k in ("id", "name", "spend", "store_roas", "contribution")},
            "worst_ad": {k: worst[k] for k in ("id", "name", "spend", "store_roas", "contribution")},
            "stock_risks": [{"sku": r["sku"], "days_of_cover": r["days_of_cover"], "status": r["status"]} for r in risks],
            "decision": decision,
            "headline": f"Week to {e}: revenue {money(cur['net_revenue'])} ({pct(cur['net_revenue'] - prev['net_revenue'], prev['net_revenue']):+}%), "
                        f"MER {cur['mer']} (was {prev['mer']}), contribution {money(cur['contribution'])}. "
                        f"Decision: {decision['title'] if decision else 'none'}"}


@tool("marketer.where_to_invest", "Where to put more money and where to pull it back, across every level at once: "
      "channel, campaign, product, creative pattern (format, hook, offer) and individual ad. Judged on store ROAS "
      "against the owner's break-even and on contribution after product costs, with stock checked for products.", dates=True)
def where_to_invest(start=None, end=None):
    from . import finaloop, motion
    s, e = window(start, end)
    be = db.kv_get("goals")["breakeven_roas"]
    ads = metrics.ads_perf(s, e)
    more, less = [], []

    def judge(level, name, g, extra=""):
        row = {"level": level, "name": name, "spend": g["spend"], "store_roas": g["store_roas"], "platform_roas": g.get("roas"),
               "contribution": g["contribution"]}
        if (g["store_roas"] or 0) >= be * 1.15 and g["contribution"] > 0 and g["spend"] >= 500:
            more.append(dict(row, why=f"Store ROAS {g['store_roas']} against break-even {be}; {money(g['contribution'])} contribution on {money(g['spend'])} spend{extra}"))
        elif g["contribution"] < 0 and g["spend"] >= 500:
            less.append(dict(row, why=f"Loses {money(-g['contribution'])} after product costs on {money(g['spend'])} spend (store ROAS {g['store_roas']}, platform claims {g.get('roas')}){extra}"))
    for g in metrics.group(ads, "platform"):
        judge("channel", g["group"], g)
    camps = {c["id"]: c["name"] for c in db.q("SELECT id, name FROM campaigns")}
    for g in metrics.group(ads, "campaign_id"):
        judge("campaign", camps[g["group"]], g)
    for dim in ("format", "hook", "offer"):
        for g in metrics.group([a for a in ads if a["platform"] != "google"], dim):
            judge("creative " + dim, g["group"], g, f" across {g['ads']} ads")
    for a in sorted(ads, key=lambda a: -abs(a["contribution"]))[:14]:
        if a["status"] == "active":
            judge("ad", a["name"], a)
    inv = {}
    for r in finaloop._inventory():
        fam = db.one("SELECT family FROM products WHERE sku=?", (r["sku"],))["family"]
        if r["status"] in ("reorder now", "stockout before next delivery"):
            inv.setdefault(fam, []).append(f"{r['sku']} {r['status']}")
    for r in finaloop.sku_margins("family", s, e)["rows"]:
        row = {"level": "product", "name": r["key"], "spend": r["ad_spend"], "store_roas": None, "platform_roas": None, "contribution": r["contribution"]}
        warn = "; ".join(inv.get(r["key"], []))
        if r["key"] == "addon":
            continue
        if (r["contribution_margin_pct"] or 0) >= 15 and not warn:
            more.append(dict(row, why=f"{r['contribution_margin_pct']}% contribution margin after ads ({money(r['contribution'])}); stock is fine"))
        elif (r["contribution_margin_pct"] or 0) >= 15:
            less.append(dict(row, why=f"Profitable ({r['contribution_margin_pct']}%) but stock is short: {warn}. Hold spend until it lands"))
        elif (r["contribution_margin_pct"] or 0) < 6:
            less.append(dict(row, why=f"Only {r['contribution_margin_pct']}% contribution margin after ads ({money(r['contribution'])} on {money(r['net_revenue'])} revenue)"))
    more.sort(key=lambda r: -r["contribution"])
    less.sort(key=lambda r: r["contribution"])
    lost = sum(-r["contribution"] for r in less if r["level"] == "ad" and r["contribution"] < 0)
    top, bot = (more or [None])[0], (less or [None])[0]
    holds = spend_holds()
    if holds:
        g = db.kv_get("goals")
        return {"window": [s, e], "breakeven_roas": be, "rows": [], "candidates_once_resolved": more, "invest_more": [], "pull_back": less,
                "holds": holds, "unknown": "No spend increase can be recommended yet: " + "; ".join(holds) + ".",
                "advice": "Resolve that first. Any later increase must also stay inside the owner's limit of "
                          f"{g['max_daily_budget_change_pct']:g}% a week.",
                "note": "Levels overlap (an ad sits inside a campaign inside a channel); do not add the figures across levels.",
                "headline": "No spend increase can be recommended yet: " + "; ".join(holds) + "."
                            + (f" Strongest candidate once resolved: {top['level']} '{top['name']}'." if top else "")
                            + (f" Weakest: {bot['level']} '{bot['name']}' ({bot['why']})." if bot else "")}
    return {"window": [s, e], "breakeven_roas": be, "rows": more, "invest_more": more, "pull_back": less, "losing_ads_total": round(lost, 2),
            "note": "Levels overlap (an ad sits inside a campaign inside a channel); do not add the figures across levels.",
            "headline": (f"Invest more in {top['level']} '{top['name']}' ({top['why']}). " if top else "Nothing clearly earns more budget. ")
                        + (f"Pull back from {bot['level']} '{bot['name']}' ({bot['why']})." if bot else "")}


@tool("marketer.movers", "What is improving and what is deteriorating: compares the chosen period with the equal-length "
      "period before it for the store, each channel, campaign, product, creative pattern (format, hook, offer) and ad, "
      "and lists the biggest gains and losses in contribution after product costs and ad spend, with store ROAS and "
      "spend beside each. Optional platform filter.", {"platform": {"type": "string"}}, dates=True, compare=True)
def movers(platform=None, start=None, end=None, compare_start=None, compare_end=None):
    from . import finaloop
    s, e = window(start, end)
    ps, pe = prev_window(s, e, compare_start, compare_end)
    cur, prev = metrics.ads_perf(s, e, platform), metrics.ads_perf(ps, pe, platform)
    rows = []

    def add(level, name, c, p, min_spend=300):
        if not c or not p or max(c["spend"], p["spend"]) < min_spend:
            return
        rows.append({"level": level, "name": name, "contribution_before": p["contribution"], "contribution_now": c["contribution"],
                     "change": round(c["contribution"] - p["contribution"], 2), "store_roas_before": p["store_roas"],
                     "store_roas_now": c["store_roas"], "spend_before": p["spend"], "spend_now": c["spend"],
                     "spend_change_pct": pct(c["spend"] - p["spend"], p["spend"])})
    camps = {c["id"]: c["name"] for c in db.q("SELECT id, name FROM campaigns")}
    for level, key, label in (("channel", "platform", str), ("campaign", "campaign_id", lambda k: camps[k]), ("creative format", "format", str),
                              ("creative hook", "hook", str), ("creative offer", "offer", str)):
        c, p = {g["group"]: g for g in metrics.group(cur, key)}, {g["group"]: g for g in metrics.group(prev, key)}
        for k in c:
            add(level, label(k), c[k], p.get(k))
    pa = {a["id"]: a for a in prev}
    for a in cur:
        add("ad", a["name"], a, pa.get(a["id"]), 250)
    if not platform:
        pc = {r["key"]: r for r in finaloop.sku_margins("sku", s, e)["rows"]}
        pp = {r["key"]: r for r in finaloop.sku_margins("sku", ps, pe)["rows"]}
        for k, c in pc.items():
            if k in pp:
                rows.append({"level": "product", "name": k, "contribution_before": pp[k]["contribution"], "contribution_now": c["contribution"],
                             "change": round(c["contribution"] - pp[k]["contribution"], 2), "margin_before_pct": pp[k]["contribution_margin_pct"],
                             "margin_now_pct": c["contribution_margin_pct"], "units_before": pp[k]["units"], "units_now": c["units"],
                             "spend_before": pp[k]["ad_spend"], "spend_now": c["ad_spend"]})
    for r in rows:
        if r.get("store_roas_now") is not None and r.get("store_roas_before") is not None:
            r["why"] = (f"contribution {money(r['contribution_before'])} to {money(r['contribution_now'])}; store ROAS {r['store_roas_before']} to "
                        f"{r['store_roas_now']}; spend {money(r['spend_before'])} to {money(r['spend_now'])}")
        else:
            r["why"] = (f"contribution {money(r['contribution_before'])} to {money(r['contribution_now'])}; margin {r.get('margin_before_pct')}% to "
                        f"{r.get('margin_now_pct')}%; units {r.get('units_before')} to {r.get('units_now')}")
    up = sorted((r for r in rows if r["change"] > 0), key=lambda r: -r["change"])
    down = sorted((r for r in rows if r["change"] < 0), key=lambda r: r["change"])
    sc, sp_ = _blend(s, e), _blend(ps, pe)
    store = {k: {"before": sp_[k], "now": sc[k], "change_pct": pct(sc[k] - sp_[k], abs(sp_[k])) if sp_[k] else None} for k in sc}
    t, b = (up or [None])[0], (down or [None])[0]
    return {"window": [s, e], "previous_window": [ps, pe], "store": store if not platform else None, "rows": up, "improving": up[:15],
            "deteriorating": down[:15],
            "note": f"Compared {s} to {e} with {ps} to {pe}. Rising sales alone are not an improvement; contribution and store ROAS are "
                    "the test. Levels overlap, so do not add across them.",
            "headline": f"{s} to {e} against {ps} to {pe}{' on ' + platform if platform else ''}: "
                        + (f"most improved is {t['level']} '{t['name']}' ({t['why']}). " if t else "nothing improved. ")
                        + (f"Most deteriorated is {b['level']} '{b['name']}' ({b['why']})." if b else "Nothing deteriorated.")}


@tool("marketer.customers", "New against returning customers: orders, net revenue, average order value and margin before "
      "ads for each, the split per source (meta, google, tiktok, email, organic, direct, amazon), and the same for the "
      "previous period. Optional platform puts one source first.", {"platform": {"type": "string"}}, dates=True, compare=True)
def customers(platform=None, start=None, end=None, compare_start=None, compare_end=None):
    s, e = window(start, end)
    ps, pe = prev_window(s, e, compare_start, compare_end)
    hist = db.kv_get("customer_history") or {"basis": "flag"}
    if hist["basis"] == "packet" and not hist.get("has_ids"):
        msg = ("Unknown: these orders carry no customer identifier, so new and returning customers cannot be told apart.")
        return {"window": [s, e], "previous_window": [ps, pe], "rows": [], "unknown": msg, "headline": msg}

    def split(a, b):
        rows = db.q("""SELECT new_customer, COUNT(*) orders, ROUND(SUM(gross-discount-refund+shipping_charged),2) revenue,
                       ROUND(SUM(gross-discount-refund+shipping_charged-cogs-shipping_cost-fees),2) margin_before_ads
                       FROM orders WHERE date BETWEEN ? AND ? GROUP BY new_customer""", (a, b))
        out = {("new" if r["new_customer"] else "returning"): r for r in rows}
        tot = sum(r["orders"] for r in rows) or 1
        for r in out.values():
            r.pop("new_customer")
            r["aov"], r["share_of_orders_pct"] = div(r["revenue"], r["orders"]), pct(r["orders"], tot)
        return out
    cur, prev = split(s, e), split(ps, pe)
    by = db.q("""SELECT source, SUM(new_customer) new_orders, COUNT(*)-SUM(new_customer) returning_orders,
                 ROUND(SUM(CASE WHEN new_customer=1 THEN gross-discount-refund+shipping_charged ELSE 0 END),2) new_revenue,
                 ROUND(SUM(CASE WHEN new_customer=0 THEN gross-discount-refund+shipping_charged ELSE 0 END),2) returning_revenue
                 FROM orders WHERE date BETWEEN ? AND ? GROUP BY source ORDER BY COUNT(*) DESC""", (s, e))
    spend = metrics.ad_spend(s, e)
    for r in by:
        r["new_share_pct"] = pct(r["new_orders"], r["new_orders"] + r["returning_orders"])
        r["spend"] = round(spend.get(r["source"], {}).get("spend", 0), 2)
        r["cost_per_new_customer"] = div(r["spend"], r["new_orders"]) if r["spend"] else None
    if platform:
        by.sort(key=lambda r: r["source"] != platform)
    n, r_ = cur.get("new", {}), cur.get("returning", {})
    pn = prev.get("new", {})
    lead = next((x for x in by if x["source"] == platform), None)
    if hist["basis"] == "packet":
        unknown = (f"Unknown beyond a lower bound: buyer history starts on {hist['from']}, the first day of the imported orders. A customer who "
                   f"bought before then looks new here, so returning customers are undercounted and new customers overcounted, most of all early in the data.")
        return {"window": [s, e], "previous_window": [ps, pe], "now": cur, "previous": prev, "rows": by, "unknown": unknown, "history_from": hist["from"],
                "advice": "Export orders from further back (or Shopify's customer first-order date) before deciding anything on new against returning.",
                "headline": unknown + f" Within that limit, {s} to {e}: at least {r_.get('orders', 0)} orders came from customers seen earlier in the data, "
                            f"and at most {n.get('orders', 0)} from first-time buyers ({ps} to {pe}: at least {prev.get('returning', {}).get('orders', 0)} "
                            f"and at most {pn.get('orders', 0)})."}
    return {"window": [s, e], "previous_window": [ps, pe], "now": cur, "previous": prev, "rows": by,
            "note": "'New' is the store's first-order flag on each order. Paid sources only count orders that kept their UTM tag.",
            "headline": (f"{platform.title()}: {lead['new_orders']} new and {lead['returning_orders']} returning customer orders "
                         f"({lead['new_share_pct']}% new), {money(lead['cost_per_new_customer'])} ad spend per new customer. " if lead else "")
                        + f"Overall {n.get('orders', 0)} new-customer orders ({n.get('share_of_orders_pct')}% of orders, AOV {money(n.get('aov'))}) and "
                          f"{r_.get('orders', 0)} returning (AOV {money(r_.get('aov'))}); new-customer orders were {pn.get('orders', 0)} in the previous period"}


@tool("marketer.tracking_check", "Is tracking broken? For one platform (or each), compares per day the purchases the "
      "platform claims with the orders the store received carrying that platform's tag, looks for a sudden change in "
      "that ratio or a run of days with clicks but no tagged orders, and shows the untagged share of revenue over time. "
      "Says plainly when the data cannot tell.", {"platform": {"type": "string"}}, dates=True)
def tracking_check(platform=None, start=None, end=None):
    s, e = window(start, end)
    from datetime import date as _d
    if (_d.fromisoformat(e) - _d.fromisoformat(s)).days < 27:  # a break needs a "before" to compare with
        s = (_d.fromisoformat(e) - timedelta(days=27)).isoformat()
    if db.kv_get("attribution") == "platform":
        unknown = ("Unknown: orders in this workspace carry no ad tags, so a tracking break cannot be seen from the store side. All that can be "
                   "compared is the platform's claimed purchases with total orders.")
        rows = []
        for p in ([platform] if platform else sorted(metrics.ad_spend(s, e))):
            days = db.q("""SELECT d.date, SUM(d.purchases) claimed, SUM(d.clicks) clicks FROM ad_daily d JOIN ads a ON a.id=d.ad_id
                           WHERE a.platform=? AND d.date BETWEEN ? AND ? GROUP BY d.date ORDER BY d.date""", (p, s, e))
            if len(days) < 14:
                continue
            rate = lambda ds: div(sum(x["claimed"] for x in ds), sum(x["clicks"] for x in ds), 4)
            a_, b_ = rate(days[-7:]), rate(days[:-7])
            rows.append({"platform": p, "verdict": "cannot be judged from the store side", "claimed_purchases_per_click_last_7d": a_,
                         "claimed_purchases_per_click_before": b_, "shift_pct": pct(a_ - b_, b_) if a_ is not None and b_ else None})
        return {"window": [s, e], "rows": rows, "unknown": unknown,
                "advice": "Do not change budgets on the strength of this check. Tag ad links and install the pixel to make tracking checkable.",
                "headline": unknown + ("".join(f" {r['platform']}: claimed purchases per click moved {r['shift_pct']:+}% in the last 7 days." for r in rows if r["shift_pct"] is not None))}
    out = []
    for p in ([platform] if platform else ["meta", "google", "tiktok"]):
        claimed = {r["date"]: r for r in db.q(
            """SELECT d.date, SUM(d.purchases) claimed, SUM(d.clicks) clicks FROM ad_daily d JOIN ads a ON a.id=d.ad_id
               WHERE a.platform=? AND d.date BETWEEN ? AND ? GROUP BY d.date ORDER BY d.date""", (p, s, e))}
        tagged = {r["date"]: r["n"] for r in db.q("SELECT date, COUNT(*) n FROM orders WHERE source=? AND date BETWEEN ? AND ? GROUP BY date", (p, s, e))}
        days = [{"date": d, "claimed": c["claimed"], "clicks": c["clicks"], "store_tagged_orders": tagged.get(d, 0),
                 "tagged_per_claimed": div(tagged.get(d, 0), c["claimed"])} for d, c in claimed.items()]
        if len(days) < 14:
            out.append({"platform": p, "verdict": "not enough days", "unknown": f"Fewer than 14 days of {p} data in the window, so a tracking break cannot be judged.", "days": days})
            continue
        last, before = days[-7:], days[:-7]
        ratio = lambda ds: div(sum(d["store_tagged_orders"] for d in ds), sum(d["claimed"] for d in ds))
        r_last, r_before = ratio(last), ratio(before)
        zero_run = max((sum(1 for _ in g) for k, g in __import__("itertools").groupby(days, key=lambda d: d["store_tagged_orders"] == 0 and d["clicks"] > 50) if k), default=0)
        shift = pct(r_last - r_before, r_before) if r_last is not None and r_before else None
        if zero_run >= 2:
            verdict = f"likely break: {zero_run} days in a row with clicks but no tagged orders"
        elif shift is not None and abs(shift) >= 25:
            verdict = f"possible break: tagged orders per claimed purchase moved {shift:+}% in the last 7 days"
        else:
            verdict = "no break detected"
        out.append({"platform": p, "verdict": verdict, "tagged_per_claimed_last_7d": r_last, "tagged_per_claimed_before": r_before,
                    "shift_pct": shift, "days_with_clicks_but_no_tagged_orders": zero_run, "days": days})
    weeks = db.q("""SELECT strftime('%Y-%W', date) week, MIN(date) from_date,
                    ROUND(100.0*SUM(CASE WHEN source='direct' THEN gross-discount-refund ELSE 0 END)/SUM(gross-discount-refund),1) untagged_pct
                    FROM orders WHERE channel='shopify' AND date BETWEEN ? AND ? GROUP BY 1 ORDER BY 1""", (s, e))
    first = out[0]
    return {"window": [s, e], "rows": [{k: v for k, v in o.items() if k != "days"} for o in out], "daily": first.get("days"),
            "untagged_revenue_by_week": weeks,
            "unknown": first.get("unknown") or "This compares platform claims with tagged store orders. It cannot see inside the platform's own pixel, "
                       "so a break that affects both sides equally would not show here.",
            "advice": "Do not change budgets on the strength of this check. If a break shows, fix the tag or pixel first, then judge performance.",
            "headline": "; ".join(f"{o['platform']}: {o['verdict']}" + (f" (tagged orders per claimed purchase {o['tagged_per_claimed_before']} before, "
                        f"{o['tagged_per_claimed_last_7d']} in the last 7 days)" if o.get("tagged_per_claimed_before") is not None else "") for o in out)}


@tool("marketer.incrementality", "Are the orders a campaign reports incremental, meaning would they have happened anyway? "
      "Gives what the data can show for a campaign or platform (claimed purchases, tagged store orders, how many of those "
      "came from returning customers) and states that incrementality itself cannot be known without a holdout test. "
      "campaign matches on part of the name, e.g. retargeting.", {"campaign": {"type": "string"}, "platform": {"type": "string"}}, dates=True)
def incrementality(campaign="retargeting", platform=None, start=None, end=None):
    s, e = window(start, end)
    camps = [c for c in db.q("SELECT * FROM campaigns") if campaign.lower() in c["name"].lower() and (not platform or c["platform"] == platform)]
    if not camps and platform:
        camps = [c for c in db.q("SELECT * FROM campaigns WHERE platform=?", (platform,))]
    rows = []
    for c in camps:
        ads = [a for a in metrics.ads_perf(s, e) if a["campaign_id"] == c["id"]]
        if not ads:
            continue
        g = metrics.group([dict(a, all=1) for a in ads], "all")[0]
        names = [a["name"] for a in ads]
        q = ",".join("?" * len(names))
        o = db.one(f"SELECT COUNT(*) n, COALESCE(SUM(new_customer),0) new FROM orders WHERE date BETWEEN ? AND ? AND utm_content IN ({q})", (s, e, *names))
        rows.append({"campaign": c["name"], "platform": c["platform"], "spend": g["spend"], "claimed_purchases": g["purchases"],
                     "store_tagged_orders": o["n"], "from_returning_customers": o["n"] - o["new"],
                     "returning_share_pct": pct(o["n"] - o["new"], o["n"]), "platform_roas": g["roas"], "store_roas": g["store_roas"]})
    unknown = ("Unknown: this data cannot show whether these orders were incremental. Reported and tagged orders say who clicked before "
               "buying, not who would have bought anyway. Only a holdout (pause the campaign for part of the audience or a set of regions "
               "and compare orders) answers it.")
    if not rows:
        return {"window": [s, e], "rows": [], "unknown": unknown, "headline": unknown + f" No campaign matched '{campaign}'."}
    r = rows[0]
    return {"window": [s, e], "rows": rows, "unknown": unknown,
            "advice": "Treat the reported return as an upper limit. Do not scale or cut on it alone; run the holdout first.",
            "headline": unknown + f" What the data does show for '{r['campaign']}': the platform claims {r['claimed_purchases']} purchases, the store saw "
                        f"{r['store_tagged_orders']} tagged orders, and {r['returning_share_pct']}% of those came from returning customers."}
