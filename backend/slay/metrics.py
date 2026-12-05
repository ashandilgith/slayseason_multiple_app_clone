"""One definition of each metric, used by every app module."""
from . import db
from .registry import div, pct

TAG_DIMS = ["format", "hook", "angle", "offer", "creator", "family", "platform", "landing_page"]


def finish(r):
    """Add the ratios to a row of summed ad delivery and store-tracked orders."""
    r["ctr"] = pct(r["clicks"], r["impressions"], 2)
    r["cpm"] = div(r["spend"] * 1000, r["impressions"])
    r["cpc"] = div(r["spend"], r["clicks"])
    r["cpa"] = div(r["spend"], r["purchases"])
    r["roas"] = div(r["revenue"], r["spend"])
    r["hook_rate"] = pct(r["v3s"], r["impressions"]) if r["v3s"] else None
    r["hold_rate"] = pct(r["thruplay"], r["v3s"]) if r["v3s"] else None
    r["store_roas"] = div(r["store_revenue"], r["spend"])
    r["store_cpa"] = div(r["spend"], r["store_orders"])
    r["contribution"] = round(r["store_revenue"] - r["store_costs"] - r["spend"], 2)
    for k in ("spend", "revenue", "store_revenue", "store_costs"):
        r[k] = round(r[k], 2)
    return r


SUMS = ("spend", "impressions", "clicks", "purchases", "revenue", "v3s", "thruplay", "atc", "store_orders",
        "store_revenue", "store_costs")


def ads_perf(s, e, platform=None):
    """Per ad: platform-reported delivery joined to the orders the store itself saw with that ad's UTM tag."""
    rows = db.q(
        """SELECT a.*, COALESCE(SUM(d.spend),0) spend, COALESCE(SUM(d.impressions),0) impressions,
                  COALESCE(SUM(d.clicks),0) clicks, COALESCE(SUM(d.purchases),0) purchases,
                  COALESCE(SUM(d.revenue),0) revenue, COALESCE(SUM(d.v3s),0) v3s, COALESCE(SUM(d.thruplay),0) thruplay,
                  COALESCE(SUM(d.atc),0) atc
           FROM ads a JOIN ad_daily d ON d.ad_id=a.id AND d.date BETWEEN ? AND ?
           WHERE (? IS NULL OR a.platform=?) GROUP BY a.id""", (s, e, platform, platform))
    store = {r["utm_content"]: r for r in db.q(
        """SELECT utm_content, COUNT(*) n, SUM(gross-discount+shipping_charged-refund) rev,
                  SUM(cogs+shipping_cost+fees) costs
           FROM orders WHERE date BETWEEN ? AND ? AND utm_content IS NOT NULL GROUP BY utm_content""", (s, e))}
    platform_basis = db.kv_get("attribution") == "platform"
    if platform_basis:  # imported orders carry no ad tags: fall back to the platform's own count and the store's average cost ratio
        t = db.one("""SELECT SUM(gross-discount-refund+shipping_charged) rev, SUM(cogs+shipping_cost+fees) costs
                      FROM orders WHERE date BETWEEN ? AND ?""", (s, e))
        ratio = (t["costs"] or 0) / t["rev"] if t["rev"] else 0
    for r in rows:
        st = store.get(r["name"], {})
        if platform_basis:
            r["store_orders"], r["store_revenue"], r["store_costs"] = r["purchases"], r["revenue"], r["revenue"] * ratio
        else:
            r["store_orders"], r["store_revenue"], r["store_costs"] = st.get("n", 0), st.get("rev", 0) or 0, st.get("costs", 0) or 0
        finish(r)
    return rows


def group(rows, key):
    out = {}
    for r in rows:
        g = out.setdefault(r[key], {k: 0 for k in SUMS} | {"group": r[key], "ads": 0})
        g["ads"] += 1
        for k in SUMS:
            g[k] += r[k]
    return [finish(g) for g in out.values()]


def orders_sum(s, e, where="1=1", p=()):
    r = db.one(f"""SELECT COUNT(*) orders, COALESCE(SUM(gross),0) gross, COALESCE(SUM(discount),0) discounts,
        COALESCE(SUM(refund),0) refunds, COALESCE(SUM(shipping_charged),0) shipping_income,
        COALESCE(SUM(cogs),0) cogs, COALESCE(SUM(shipping_cost),0) fulfilment, COALESCE(SUM(fees),0) fees,
        COALESCE(SUM(new_customer),0) new_customers
        FROM orders WHERE date BETWEEN ? AND ? AND {where}""", (s, e) + tuple(p))
    r["net_revenue"] = r["gross"] - r["discounts"] - r["refunds"] + r["shipping_income"]
    return {k: round(v, 2) for k, v in r.items()}


def ad_spend(s, e):
    rows = db.q("""SELECT a.platform, SUM(d.spend) spend, SUM(d.purchases) purchases, SUM(d.revenue) revenue
                   FROM ad_daily d JOIN ads a ON a.id=d.ad_id WHERE d.date BETWEEN ? AND ? GROUP BY a.platform""", (s, e))
    return {r["platform"]: r for r in rows}
