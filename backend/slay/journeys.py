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
"""
TABLES = ["customers", "order_customer", "touchpoints", "survey"]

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
