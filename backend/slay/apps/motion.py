"""Creative analytics (reference app: Motion).

Top-performing and comparative reports, launch analysis, tag glossary, creative detail with retention, fatigue,
leaderboard, share-safe snapshots and "what to make next". Each ad also carries the store's own orders and
contribution, which Motion itself does not have.
"""
import json
import secrets
from datetime import date, timedelta

from .. import db, metrics
from ..registry import tool, window, prev_window, div, pct, money, today

METRICS = ["spend", "roas", "store_roas", "contribution", "cpa", "ctr", "hook_rate", "hold_rate", "purchases", "cpm"]
LOW_IS_GOOD = {"cpa", "cpm", "cpc", "store_cpa"}


def _slim(r):
    keep = ("id", "name", "platform", "format", "hook", "angle", "offer", "creator", "family", "headline", "body",
            "launch_date", "status", "color", "duration_s", "spend", "impressions", "clicks", "purchases", "revenue",
            "ctr", "cpm", "cpc", "cpa", "roas", "hook_rate", "hold_rate", "store_orders", "store_revenue",
            "store_roas", "contribution", "group", "ads")
    return {k: r[k] for k in keep if k in r}


FILTERS = {"format": {"type": "string", "description": "only ads of this format, e.g. static_image, ugc_video, carousel"},
           "family": {"type": "string", "description": "only ads for this product family, e.g. dino, unicorn, bundle"},
           "hook": {"type": "string"}, "offer": {"type": "string"}}


def _only(ads, **f):
    for k, v in f.items():
        if v:
            ads = [a for a in ads if a[k] == v]
    return ads


def _scope(**f):
    return "".join(f" [{k}={v}]" for k, v in f.items() if v)


def _sort(rows, metric):
    rows = [r for r in rows if r.get(metric) is not None]
    return sorted(rows, key=lambda r: r[metric], reverse=metric not in LOW_IS_GOOD)


@tool("motion.top_performing", "Creative report: ads (or groups of ads) ranked by a metric. group_by one of ad, "
      "format, hook, angle, offer, creator, family, platform, landing_page. Filter with platform and min_spend.",
      {"group_by": {"type": "string"}, "metric": {"type": "string", "description": "one of " + ", ".join(METRICS)},
       "platform": {"type": "string"}, "min_spend": {"type": "number"}, "limit": {"type": "integer"},
       "ascending": {"type": "boolean", "description": "true lists the worst first"}, **FILTERS}, dates=True)
def top_performing(group_by="ad", metric="spend", platform=None, min_spend=50, limit=24, ascending=False, format=None, family=None,
                   hook=None, offer=None, start=None, end=None):
    s, e = window(start, end)
    rows = _only(metrics.ads_perf(s, e, platform), format=format, family=family, hook=hook, offer=offer)
    if group_by != "ad":
        rows = metrics.group(rows, group_by)
    rows = _sort([r for r in rows if r["spend"] >= min_spend], metric)
    rows = (rows[::-1] if ascending else rows)[:limit]
    best = rows[0] if rows else None
    return {"window": [s, e], "group_by": group_by, "metric": metric, "rows": [_slim(r) for r in rows],
            "headline": (f"{'Worst' if ascending else 'Top'} {group_by} by {metric}{_scope(format=format, family=family, hook=hook, offer=offer)}: {best.get('name') or best.get('group')} "
                         + (f"({metric} {best[metric]}, spend {money(best['spend'])})" if metric != "spend" else f"({money(best['spend'])})")) if best else "No ads in range"}


@tool("motion.comparative", "Comparative analysis: every value of one tag dimension side by side (format, hook, "
      "angle, offer, creator, family, platform), with spend share and how each compares to the account average.",
      {"dimension": {"type": "string"}, "platform": {"type": "string"}, **FILTERS}, dates=True)
def comparative(dimension="hook", platform=None, format=None, family=None, hook=None, offer=None, start=None, end=None):
    s, e = window(start, end)
    ads = _only(metrics.ads_perf(s, e, platform), format=format, family=family, hook=hook, offer=offer)
    rows = sorted(metrics.group(ads, dimension), key=lambda r: -r["spend"])
    total = sum(r["spend"] for r in rows)
    acct = metrics.group([dict(a, all="all") for a in ads], "all")[0] if ads else None
    for r in rows:
        r["spend_share"] = pct(r["spend"], total)
        r["roas_vs_avg"] = pct(r["store_roas"] - acct["store_roas"], acct["store_roas"]) if r["store_roas"] and acct["store_roas"] else None
    win = max(rows, key=lambda r: r["store_roas"] or 0) if rows else None
    lose = min(rows, key=lambda r: r["store_roas"] or 9) if rows else None
    earn = max(rows, key=lambda r: r["contribution"]) if rows else None
    burn = min(rows, key=lambda r: r["contribution"]) if rows else None
    return {"window": [s, e], "dimension": dimension, "account": _slim(acct) if acct else None,
            "rows": [dict(_slim(r), spend_share=r["spend_share"], roas_vs_avg=r["roas_vs_avg"]) for r in rows],
            "headline": (f"By {dimension}{_scope(format=format, family=family, hook=hook, offer=offer)}: {win['group']} leads (store ROAS {win['store_roas']}, {win['spend_share']}% of "
                         f"spend); {lose['group']} trails (store ROAS {lose['store_roas']}). After product costs, {earn['group']} earns most "
                         f"({money(earn['contribution'])}) and {burn['group']} "
                         + (f"loses {money(-burn['contribution'])}" if burn["contribution"] < 0 else f"earns least ({money(burn['contribution'])})")) if rows else "No data"}


@tool("motion.launch_analysis", "Launch analysis: ads launched in the last N days, how each is doing against the "
      "account average, and a verdict (scale, keep testing, cut).", {"days": {"type": "integer"}})
def launch_analysis(days=14):
    e = today()
    s = (e - timedelta(days=days - 1)).isoformat()
    ads = metrics.ads_perf(s, e.isoformat())
    acct = metrics.group([dict(a, all="all") for a in ads], "all")[0]
    goals = db.kv_get("goals")
    new = [a for a in ads if a["launch_date"] >= s]
    for a in new:
        if a["spend"] < 150:
            a["verdict"] = "keep testing"
        elif (a["store_roas"] or 0) >= goals["breakeven_roas"] * 1.15:
            a["verdict"] = "scale"
        elif (a["store_roas"] or 0) < goals["breakeven_roas"] * 0.7:
            a["verdict"] = "cut"
        else:
            a["verdict"] = "keep testing"
    new.sort(key=lambda a: -a["spend"])
    n = {v: sum(1 for a in new if a["verdict"] == v) for v in ("scale", "keep testing", "cut")}
    return {"window": [s, e.isoformat()], "account": _slim(acct), "breakeven_roas": goals["breakeven_roas"],
            "rows": [dict(_slim(a), verdict=a["verdict"]) for a in new],
            "headline": f"{len(new)} ads launched in {days} days: {n['scale']} to scale, {n['keep testing']} still "
                        f"testing, {n['cut']} to cut"}


@tool("motion.tag_glossary", "AI tagging glossary: every tag dimension with its values, how many ads carry each "
      "value and the spend behind it. Shows creative diversity and gaps.", dates=True)
def tag_glossary(start=None, end=None):
    s, e = window(start, end)
    ads = metrics.ads_perf(s, e)
    out, gaps = {}, []
    for dim in ("format", "hook", "angle", "offer", "creator", "family"):
        rows = sorted(metrics.group(ads, dim), key=lambda r: -r["spend"])
        tot = sum(r["spend"] for r in rows) or 1
        out[dim] = [{"value": r["group"], "ads": r["ads"], "spend": r["spend"], "spend_share": pct(r["spend"], tot),
                     "store_roas": r["store_roas"]} for r in rows]
        for r in out[dim]:
            if r["spend_share"] < 8 and (r["store_roas"] or 0) > 0:
                gaps.append(f"{dim}={r['value']} ({r['spend_share']}% of spend, store ROAS {r['store_roas']})")
    return {"window": [s, e], "dimensions": out, "under_tested": gaps,
            "headline": f"{len(ads)} active creatives tagged on 6 dimensions; {len(gaps)} tag values are under-tested"}


@tool("motion.creative_detail", "One creative in depth: its tags, copy, daily trend, video retention curve "
      "(3-second, 25/50/75/100%), and the store orders it brought.", {"ad_id": {"type": "integer"}}, dates=True)
def creative_detail(ad_id=1, start=None, end=None):
    s, e = window(start, end, 60)
    ad = next((a for a in metrics.ads_perf(s, e) if a["id"] == int(ad_id)), None)
    if not ad:
        return {"headline": f"Ad {ad_id} had no delivery between {s} and {e}"}
    daily = db.q("""SELECT date, spend, impressions, clicks, purchases, revenue FROM ad_daily
                    WHERE ad_id=? AND date BETWEEN ? AND ? ORDER BY date""", (ad_id, s, e))
    for d in daily:
        d["ctr"] = pct(d["clicks"], d["impressions"], 2)
        d["roas"] = div(d["revenue"], d["spend"])
    v = db.one("""SELECT SUM(impressions) i, SUM(v3s) v3, SUM(p25) p25, SUM(p50) p50, SUM(p75) p75, SUM(p100) p100
                  FROM ad_daily WHERE ad_id=? AND date BETWEEN ? AND ?""", (ad_id, s, e))
    retention = [] if not v["v3"] else [
        {"point": k, "viewers_pct": pct(v[c], v["i"])} for k, c in
        (("3s", "v3"), ("25%", "p25"), ("50%", "p50"), ("75%", "p75"), ("100%", "p100"))]
    products = db.q("""SELECT l.sku, SUM(l.qty) units, ROUND(SUM(l.revenue),2) revenue FROM orders o
                       JOIN order_lines l ON l.order_id=o.id WHERE o.utm_content=? AND o.date BETWEEN ? AND ?
                       GROUP BY l.sku ORDER BY revenue DESC""", (ad["name"], s, e))
    return {"window": [s, e], "ad": _slim(ad), "daily": daily, "retention": retention, "products": products,
            "headline": f"{ad['name']}: spend {money(ad['spend'])}, platform ROAS {ad['roas']}, store ROAS "
                        f"{ad['store_roas']}, contribution {money(ad['contribution'])}"}


@tool("motion.fatigue", "Creative fatigue: ads whose click-through rate in the last 7 days is well below their own "
      "first 14 days while they still take meaningful spend.", {"drop_pct": {"type": "number"}})
def fatigue(drop_pct=25):
    e = today()
    wk = (e - timedelta(days=6)).isoformat()
    rows = db.q("""SELECT a.id, a.name, a.format, a.hook, a.color, a.launch_date,
        SUM(CASE WHEN d.date>=? THEN d.spend END) spend7, SUM(CASE WHEN d.date>=? THEN d.clicks END) c7,
        SUM(CASE WHEN d.date>=? THEN d.impressions END) i7,
        SUM(CASE WHEN julianday(d.date)-julianday(a.launch_date)<14 THEN d.clicks END) c0,
        SUM(CASE WHEN julianday(d.date)-julianday(a.launch_date)<14 THEN d.impressions END) i0
        FROM ads a JOIN ad_daily d ON d.ad_id=a.id WHERE a.status='active' GROUP BY a.id""", (wk, wk, wk))
    out = []
    for r in rows:
        if not r["i7"] or not r["i0"] or (r["spend7"] or 0) < 100:
            continue
        first, now = 100 * r["c0"] / r["i0"], 100 * r["c7"] / r["i7"]
        drop = 100 * (first - now) / first if first else 0
        age = (e - date.fromisoformat(r["launch_date"])).days
        if drop >= drop_pct and age > 20:
            out.append({"id": r["id"], "name": r["name"], "format": r["format"], "hook": r["hook"], "color": r["color"],
                        "age_days": age, "ctr_first_14d": round(first, 2), "ctr_last_7d": round(now, 2),
                        "drop_pct": round(drop, 1), "spend_last_7d": round(r["spend7"], 2)})
    out.sort(key=lambda r: -r["spend_last_7d"])
    return {"rows": out, "headline": f"{len(out)} active ads are fatiguing (CTR down {drop_pct}%+ from launch), "
            f"carrying {money(sum(r['spend_last_7d'] for r in out))} of last week's spend"}


@tool("motion.leaderboard", "Leaderboard: who makes the winners. Ranks creator types (in-house, agency, creators) "
      "by hit rate: the share of their ads that beat break-even on store ROAS.", dates=True)
def leaderboard(start=None, end=None):
    s, e = window(start, end, 60)
    be = db.kv_get("goals")["breakeven_roas"]
    ads = [a for a in metrics.ads_perf(s, e) if a["spend"] >= 150]
    rows = metrics.group(ads, "creator")
    for r in rows:
        mine = [a for a in ads if a["creator"] == r["group"]]
        r["hits"] = sum(1 for a in mine if (a["store_roas"] or 0) >= be)
        r["hit_rate"] = pct(r["hits"], len(mine))
        r["best_ad"] = max(mine, key=lambda a: a["contribution"])["name"]
    rows.sort(key=lambda r: -(r["hit_rate"] or 0))
    return {"window": [s, e], "breakeven_roas": be,
            "rows": [dict(_slim(r), hits=r["hits"], hit_rate=r["hit_rate"], best_ad=r["best_ad"]) for r in rows],
            "headline": f"{rows[0]['group']} has the best hit rate: {rows[0]['hits']} of {rows[0]['ads']} ads beat "
                        f"break-even ({rows[0]['hit_rate']}%)" if rows else "No data"}


@tool("motion.what_to_make_next", "Reads the tag results and returns what to make more of, what to stop and what "
      "is untested, each with the evidence behind it. Feeds briefs and ad production.", dates=True)
def what_to_make_next(start=None, end=None):
    s, e = window(start, end, 45)
    ads = [a for a in metrics.ads_perf(s, e) if a["platform"] != "google"]
    acct = metrics.group([dict(a, all="all") for a in ads], "all")[0]
    more, stop = [], []
    for dim in ("hook", "format", "angle", "offer", "creator"):
        for g in metrics.group(ads, dim):
            if g["spend"] < 500 or not g["store_roas"]:
                continue
            lift = pct(g["store_roas"] - acct["store_roas"], acct["store_roas"])
            margin = pct(g["contribution"], g["store_revenue"])
            item = {"dimension": dim, "value": g["group"], "ads": g["ads"], "spend": g["spend"],
                    "store_roas": g["store_roas"], "vs_account_pct": lift, "contribution": g["contribution"],
                    "contribution_margin_pct": margin}
            if lift >= 10 and g["contribution"] > 0:
                more.append(item)
            elif lift <= -15 or g["contribution"] < 0:
                stop.append(item)
    more.sort(key=lambda r: -r["vs_account_pct"])
    stop.sort(key=lambda r: r["contribution"])
    seen = {(a["hook"], a["format"]) for a in ads}
    top_h = [m["value"] for m in more if m["dimension"] == "hook"][:2]
    top_f = [m["value"] for m in more if m["dimension"] == "format"][:2]
    untested = [{"hook": h, "format": f} for h in top_h for f in top_f if (h, f) not in seen]
    return {"window": [s, e], "account_store_roas": acct["store_roas"], "make_more": more[:8], "stop": stop[:8],
            "untested_combinations": untested,
            "headline": "Make more: " + (", ".join(f"{m['dimension']}={m['value']}" for m in more[:3]) or "nothing clear")
                        + ". Stop: " + (", ".join(f"{m['dimension']}={m['value']}" for m in stop[:3]) or "nothing clear")}


@tool("motion.snapshot_create", "Save a view-only snapshot of a creative report to share by link. hide_money=true "
      "removes spend, revenue and contribution so it can go to creators or an agency.",
      {"title": {"type": "string"}, "group_by": {"type": "string"}, "metric": {"type": "string"},
       "hide_money": {"type": "boolean"}}, dates=True, writes=True)
def snapshot_create(title="Creative report", group_by="ad", metric="store_roas", hide_money=True, start=None, end=None):
    rep = top_performing(group_by=group_by, metric=metric, start=start, end=end)
    if hide_money:
        for r in rep["rows"]:
            for k in ("spend", "revenue", "store_revenue", "contribution", "cpa", "cpc", "cpm"):
                r.pop(k, None)
    token = secrets.token_urlsafe(12)
    db.x("INSERT INTO snapshots(token,title,data,created) VALUES(?,?,?,?)",
         (token, title, json.dumps(dict(rep, hide_money=hide_money)), today().isoformat()))
    return {"token": token, "url": f"/share/snapshot/{token}", "headline": f"Snapshot '{title}' saved; link is view-only"}


@tool("motion.snapshots", "List saved creative snapshots.")
def snapshots():
    rows = db.q("SELECT id, token, title, created FROM snapshots ORDER BY id DESC")
    return {"rows": rows, "headline": f"{len(rows)} snapshots"}


@tool("motion.copy_analysis", "Copy analysis: which words are working. Groups ads by their headline, their primary "
      "text (body) and their call to action, with ads, spend, click-through rate, store ROAS, CPA and contribution "
      "for each piece of copy. Filter by platform, format, product family, hook or offer.",
      {"platform": {"type": "string"}, **FILTERS}, dates=True)
def copy_analysis(platform=None, format=None, family=None, hook=None, offer=None, start=None, end=None):
    s, e = window(start, end, 45)
    ads = _only(metrics.ads_perf(s, e, platform), format=format, family=family, hook=hook, offer=offer)
    acct = metrics.group([dict(a, all="all") for a in ads], "all")[0] if ads else None
    out = {}
    for part in ("headline", "body", "cta"):
        rows = []
        for g in metrics.group(ads, part):
            rows.append({"text": g["group"], "ads": g["ads"], "spend": g["spend"], "ctr": g["ctr"], "store_roas": g["store_roas"],
                         "cpa": g["store_cpa"], "contribution": g["contribution"],
                         "vs_account_pct": pct(g["store_roas"] - acct["store_roas"], acct["store_roas"]) if g["store_roas"] and acct["store_roas"] else None})
        out[part] = sorted(rows, key=lambda r: -(r["store_roas"] or 0))
    solid = lambda part: [r for r in out[part] if r["spend"] >= 400 and r["store_roas"]]
    bh, bb = (solid("headline") or [None])[0], (solid("body") or [None])[0]
    wh = (solid("headline") or [None])[-1]
    return {"window": [s, e], "account_store_roas": acct["store_roas"] if acct else None, "rows": out["headline"],
            "headlines": out["headline"], "bodies": out["body"], "calls_to_action": out["cta"],
            "note": "Copy is compared across ads that also differ in format and offer, so treat a winner as a lead to test, not proof.",
            "headline": (f"Best headline{_scope(format=format, family=family, hook=hook, offer=offer)}: '{bh['text']}' (store ROAS {bh['store_roas']}, CTR {bh['ctr']}%, "
                         f"{bh['ads']} ads). Weakest: '{wh['text']}' (store ROAS {wh['store_roas']}). Best body text: '{bb['text']}' "
                         f"(store ROAS {bb['store_roas']})") if bh and bb else "Not enough spend to compare copy"}
