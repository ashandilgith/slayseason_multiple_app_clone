"""Marketing command centre (reference app: Marketer).

One view of store, Meta, Google, TikTok and email; attribution gaps between what platforms claim and what the store
saw; campaign tree; anomaly watch; budget suggestions that wait for the owner; an approvals queue; weekly recap.

Suggestions are prepared, never applied: this code has no write access to any ad platform.
"""
import json
from datetime import timedelta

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
      "daily series.", dates=True)
def overview(start=None, end=None):
    s, e = window(start, end)
    ps, pe = prev_window(s, e)
    cur, prev = _blend(s, e), _blend(ps, pe)
    kpis = [{"key": k, "value": cur[k], "previous": prev[k],
             "change_pct": pct(cur[k] - prev[k], abs(prev[k])) if prev[k] else None} for k in cur]
    spend = metrics.ad_spend(s, e)
    tracked = {r["source"]: r for r in db.q(
        """SELECT source, COUNT(*) orders, ROUND(SUM(gross-discount-refund+shipping_charged),2) revenue,
                  ROUND(SUM(gross-discount-refund+shipping_charged-cogs-shipping_cost-fees),2) margin
           FROM orders WHERE date BETWEEN ? AND ? GROUP BY source""", (s, e))}
    channels = []
    for src in ("meta", "google", "tiktok", "email", "organic", "direct", "amazon"):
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
      "orders, and how much revenue arrives with no source at all.", dates=True)
def attribution(start=None, end=None):
    s, e = window(start, end)
    spend = metrics.ad_spend(s, e)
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
    return {"window": [s, e], "rows": rows, "shopify_revenue": round(total, 2), "sum_of_claims": round(claimed, 2),
            "claims_vs_actual_pct": pct(claimed, total), "untagged_direct_revenue": round(direct, 2),
            "untagged_share_pct": pct(direct, total),
            "note": "Store orders are last-click by UTM tag, so they undercount; platform claims include view-through "
                    "and overlap, so they overcount. The truth sits between; use both columns, never one.",
            "headline": f"Platforms and email together claim {pct(claimed, total)}% of Shopify revenue. "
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


@tool("marketer.suggestions", "Budget and creative suggestions inside the owner's rules (break-even ROAS, maximum "
      "daily budget change): scale ads that beat break-even on store ROAS with positive contribution, cut ads that "
      "lose money after product costs, refresh fatigued ads. queue=true adds them to the approvals queue. Nothing "
      "is ever applied to an ad platform.", {"queue": {"type": "boolean"}}, writes=True)
def suggestions(queue=False):
    from . import motion
    g = db.kv_get("goals")
    s, e = window(None, None, 14)
    ads = [a for a in metrics.ads_perf(s, e) if a["status"] == "active" and a["spend"] >= 200]
    step = g["max_daily_budget_change_pct"]
    out = []
    for a in ads:
        daily = a["spend"] / 14
        if (a["store_roas"] or 0) >= g["breakeven_roas"] * 1.2 and a["contribution"] > 0:
            out.append({"kind": "scale_budget", "ad_id": a["id"], "title": f"Raise budget {step}% on {a['name']}",
                        "why": f"Store ROAS {a['store_roas']} vs break-even {g['breakeven_roas']}; contribution "
                               f"{money(a['contribution'])} in 14 days", "from_daily": round(daily, 2),
                        "to_daily": round(daily * (1 + step / 100), 2), "impact_14d": round(a["contribution"] * step / 100, 2)})
        elif a["contribution"] < -150:
            out.append({"kind": "pause_ad", "ad_id": a["id"], "title": f"Pause {a['name']}",
                        "why": f"Lost {money(-a['contribution'])} after product costs in 14 days (store ROAS "
                               f"{a['store_roas']}, platform claims {a['roas']})", "from_daily": round(daily, 2),
                        "to_daily": 0, "impact_14d": round(-a["contribution"], 2)})
    for f in motion.fatigue()["rows"][:4]:
        out.append({"kind": "refresh_creative", "ad_id": f["id"], "title": f"Replace fatigued ad {f['name']}",
                    "why": f"CTR fell {f['drop_pct']}% since launch ({f['ctr_first_14d']}% to {f['ctr_last_7d']}%)",
                    "from_daily": None, "to_daily": None, "impact_14d": None})
    out.sort(key=lambda r: -(r["impact_14d"] or 0))
    out = out[:12]
    if queue:
        open_titles = {r["title"] for r in db.q("SELECT title FROM actions WHERE status='pending'")}
        for r in out:
            if r["title"] not in open_titles:
                db.x("INSERT INTO actions(created,app,kind,title,detail,status) VALUES(?,?,?,?,?,?)",
                     (today().isoformat(), "marketer", r["kind"], r["title"], json.dumps(r), "pending"))
    gain = sum(r["impact_14d"] or 0 for r in out)
    return {"rules": g, "rows": out, "queued": bool(queue),
            "headline": f"{len(out)} suggestions worth about {money(gain)} of contribution per 14 days: "
                        f"{sum(1 for r in out if r['kind'] == 'scale_budget')} to scale, "
                        f"{sum(1 for r in out if r['kind'] == 'pause_ad')} to pause, "
                        f"{sum(1 for r in out if r['kind'] == 'refresh_creative')} to refresh"}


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
    return {"window": [s, e], "breakeven_roas": be, "rows": more, "invest_more": more, "pull_back": less, "losing_ads_total": round(lost, 2),
            "note": "Levels overlap (an ad sits inside a campaign inside a channel); do not add the figures across levels.",
            "headline": (f"Invest more in {top['level']} '{top['name']}' ({top['why']}). " if top else "Nothing clearly earns more budget. ")
                        + (f"Pull back from {bot['level']} '{bot['name']}' ({bot['why']})." if bot else "")}
