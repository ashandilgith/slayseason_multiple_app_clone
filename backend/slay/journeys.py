"""Invented customer journeys for the demo store: who each order belongs to, the touchpoints the pixel saw before it,
and post-purchase survey answers.

The demo orders carry only the last click (their UTM tag). Multi-touch attribution, cohorts and the survey need more:
a customer behind each order and the earlier visits. This module invents them, deterministically, from the orders
already seeded, so the last touch always matches the order's own tag. Imported workspaces have none of this, and
every tool that reads these tables says so instead of guessing.
"""
import random
from datetime import date, timedelta

from . import db

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY, first_date TEXT, first_channel TEXT, pre_period INT);
CREATE TABLE IF NOT EXISTS order_customer(order_id INTEGER PRIMARY KEY, customer_id INT);
CREATE INDEX IF NOT EXISTS oc_c ON order_customer(customer_id);
CREATE TABLE IF NOT EXISTS touchpoints(order_id INT, seq INT, date TEXT, channel TEXT, platform TEXT, campaign TEXT,
  ad_name TEXT, kind TEXT);
CREATE INDEX IF NOT EXISTS tp_o ON touchpoints(order_id);
CREATE TABLE IF NOT EXISTS survey(order_id INTEGER PRIMARY KEY, answer TEXT);
CREATE TABLE IF NOT EXISTS ad_sku(ad_id INTEGER PRIMARY KEY, sku TEXT, basis TEXT);
CREATE TABLE IF NOT EXISTS stock_snapshots(sku TEXT PRIMARY KEY, as_of TEXT, units INT);
CREATE TABLE IF NOT EXISTS report_gaps(ad_id INT, date TEXT, platform TEXT, reason TEXT);
CREATE INDEX IF NOT EXISTS rg_i ON report_gaps(ad_id, date);
"""
TABLES = ["customers", "order_customer", "touchpoints", "survey", "ad_sku", "stock_snapshots", "report_gaps"]

SURVEY = {"meta": "Facebook or Instagram", "tiktok": "TikTok", "google": "Google search", "email": "Email from you",
          "organic": "Google search", "amazon": "Amazon", "direct": "Friend or family"}
PAID = ("meta", "google", "tiktok")


def init():
    db.con().executescript(SCHEMA)


def available():
    """True when this workspace has journeys (the invented demo store). Imported packets have no customer or visit data."""
    return (db.kv_get("workspace") or {}).get("source") != "import" and bool(db.one("SELECT 1 x FROM touchpoints LIMIT 1"))


UNAVAILABLE = ("This workspace has no visitor journeys or customer IDs (an imported packet has orders only), so multi-touch "
               "models, journeys, cohorts and survey answers are unavailable here. Platform-reported and last-click "
               "figures are in Paid media.")


def build():
    init()
    for t in TABLES:
        db.x(f"DELETE FROM {t}")
    R = random.Random(11)
    orders = db.q("SELECT id, date, source, utm_campaign, utm_content, new_customer FROM orders ORDER BY date, id")
    ads = db.q("""SELECT a.name, a.platform, a.launch_date, a.end_date, c.name campaign FROM ads a
                  JOIN campaigns c ON c.id=a.campaign_id""")
    by_plat = {p: [a for a in ads if a["platform"] == p] for p in PAID}

    def live_ad(platform, d):
        pool = [a for a in by_plat[platform] if a["launch_date"] <= d and (not a["end_date"] or a["end_date"] >= d)]
        return R.choice(pool) if pool else None

    # ---- customers: a new-customer order starts one; a returning order goes to someone who bought before --------
    customers, oc, known = [], [], []
    for o in orders:
        if o["new_customer"] or not known or R.random() < 0.35:
            # a returning order with nobody known yet (or by chance) belongs to someone who first bought before the data
            pre = 0 if o["new_customer"] else 1
            cid = len(customers) + 1
            first_ch = o["source"] if o["new_customer"] else "before data"
            customers.append((cid, o["date"] if o["new_customer"] else None, first_ch, pre))
            known.append(cid)
        else:
            # recent customers come back more often
            cid = known[min(len(known) - 1, int(len(known) * (1 - R.random() ** 2.2)))]
        oc.append((o["id"], cid))
    db.many("INSERT INTO customers VALUES(?,?,?,?)", customers)
    db.many("INSERT INTO order_customer VALUES(?,?)", oc)

    # ---- touchpoints: the last one is the order's own tag; earlier ones are invented -----------------------------
    tps, survey = [], []
    for o in orders:
        d = date.fromisoformat(o["date"])
        path = []
        src = o["source"]
        n_before = R.choices([0, 1, 2, 3, 4], [38, 30, 18, 9, 5])[0] if src != "amazon" else 0
        for _ in range(n_before):
            back = d - timedelta(days=R.choice([0, 0, 1, 1, 2, 3, 5, 8, 13, 21]))
            ch = R.choices(["meta", "google", "tiktok", "email", "organic"], [34, 24, 14, 10, 18])[0]
            if ch in PAID:
                a = live_ad(ch, back.isoformat())
                if not a:
                    continue
                kind = "view" if ch in ("meta", "tiktok") and R.random() < 0.45 else "click"
                path.append([back.isoformat(), "paid", ch, a["campaign"], a["name"], kind])
            else:
                path.append([back.isoformat(), ch, None, None, None, "click"])
        if src in PAID:
            path.append([o["date"], "paid", src, o["utm_campaign"], o["utm_content"], "click"])
        elif src == "direct":
            # a paid order whose tag was stripped: the pixel often saw the ad click earlier the same day
            if R.random() < 0.7:
                plat = R.choices(PAID, [55, 30, 15])[0]
                a = live_ad(plat, o["date"])
                if a:
                    path.append([o["date"], "paid", plat, a["campaign"], a["name"], "click"])
            path.append([o["date"], "direct", None, None, None, "click"])
        else:
            path.append([o["date"], src, None, None, None, "click"])
        path.sort(key=lambda p: p[0])
        for i, p in enumerate(path, 1):
            tps.append((o["id"], i, *p))
        if R.random() < 0.34:  # about a third answer the thank-you page question
            first = path[0]
            key = first[2] or first[1]
            ans = SURVEY.get(key, "Other")
            r = R.random()
            if r < 0.14:
                ans = "Friend or family"
            elif r < 0.2:
                ans = R.choice(["Podcast", "Influencer", "Other"])
            survey.append((o["id"], ans))
    db.many("INSERT INTO touchpoints VALUES(?,?,?,?,?,?,?,?)", tps)
    db.many("INSERT INTO survey VALUES(?,?)", survey)
    evidence_fixtures()


def evidence_fixtures():
    """Invented evidence for the V1 rules (demo store only):
    - each ad's advertised SKU, taken from the SKU its own tagged orders bought most;
    - a dated stock reading per SKU (one advertised SKU's reading is stale on purpose);
    - days a platform did not report purchases: Google's last two days (conversion lag) and three October days for
      one Meta campaign (an outage). Their purchase counts are blank, not zero, so CPA and ROAS are withheld."""
    from datetime import date as _d, timedelta as _t
    t = _d.fromisoformat(db.kv_get("today"))
    for x in ("ad_sku", "stock_snapshots", "report_gaps"):
        db.x(f"DELETE FROM {x}")
    rows = db.q("""SELECT a.id, l.sku, SUM(l.revenue) rev FROM ads a JOIN orders o ON o.utm_content=a.name
                   JOIN order_lines l ON l.order_id=o.id GROUP BY a.id, l.sku ORDER BY a.id, rev DESC""")
    seen = set()
    for r in rows:
        if r["id"] not in seen:
            seen.add(r["id"])
            db.x("INSERT INTO ad_sku VALUES(?,?,?)", (r["id"], r["sku"], "the SKU its own tagged orders bought most"))
    stock = {r["sku"]: r["u"] for r in db.q("SELECT sku, SUM(remaining) u FROM fifo_layers GROUP BY sku")}
    # the best-selling advertised SKU of the strongest active Meta ad gets a stale reading, so its increase is held
    best = db.one("""SELECT s.sku FROM ads a JOIN ad_sku s ON s.ad_id=a.id JOIN ad_daily d ON d.ad_id=a.id
                     WHERE a.platform='meta' AND a.status='active' AND d.date>=? GROUP BY a.id
                     ORDER BY SUM(d.revenue)/SUM(d.spend) DESC LIMIT 1""", ((t - _t(13)).isoformat(),))
    stale = best["sku"] if best else None
    for p in db.q("SELECT sku FROM products"):
        db.x("INSERT INTO stock_snapshots VALUES(?,?,?)", (p["sku"], (t - _t(9 if p["sku"] == stale else 0)).isoformat(), stock.get(p["sku"], 0)))
    gaps = []
    for a in db.q("SELECT id FROM ads WHERE platform='google'"):
        for k in (0, 1):
            gaps.append((a["id"], (t - _t(k)).isoformat(), "google", "conversion lag: not yet reported"))
    camp = db.one("""SELECT a.campaign_id c FROM ads a JOIN ad_daily d ON d.ad_id=a.id WHERE a.platform='meta'
                     GROUP BY 1 ORDER BY SUM(d.spend) DESC LIMIT 1""")
    if camp:
        for a in db.q("SELECT id FROM ads WHERE campaign_id=?", (camp["c"],)):
            for dd in ("2026-10-14", "2026-10-15", "2026-10-16"):
                gaps.append((a["id"], dd, "meta", "export missing: platform reported nothing for this day"))
    gaps = [g for g in gaps if db.one("SELECT 1 x FROM ad_daily WHERE ad_id=? AND date=?", g[:2])]
    db.many("INSERT INTO report_gaps VALUES(?,?,?,?)", gaps)
    for g in gaps:  # an unreported day carries no purchase figure at all
        db.x("UPDATE ad_daily SET purchases=0, revenue=0 WHERE ad_id=? AND date=?", g[:2])
