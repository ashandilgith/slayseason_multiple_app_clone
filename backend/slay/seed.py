"""Builds one INVENTED Shopify store ("Doodle Den", kids' paint kits) with 90 days of joined data.

Nothing here is real: products, ads, competitors, bank lines and visitors are generated from a fixed random seed so
every screen, tool and test sees the same numbers. Ad tags drive click and purchase rates, purchases become orders
carrying UTM tags, orders consume FIFO stock layers and produce payouts in the bank feed. That shared chain is what
lets the five app modules answer from the same facts.
"""
import math
import random
from datetime import date, timedelta

from . import db

TODAY = date(2026, 11, 30)
DAYS = 90
START = TODAY - timedelta(days=DAYS - 1)

PRODUCTS = [  # sku, title, variant, family, price, cost, reorder_point, lead_days, page
    ("DD-DINO-S", "Dino Paint Kit", "Small", "dino", 24, 6.4, 120, 35, "/products/dino-paint-kit"),
    ("DD-DINO-M", "Dino Paint Kit", "Medium", "dino", 34, 8.9, 150, 35, "/products/dino-paint-kit"),
    ("DD-DINO-L", "Dino Paint Kit", "Large", "dino", 49, 15.2, 90, 35, "/products/dino-paint-kit"),
    ("DD-UNI-S", "Unicorn Paint Kit", "Small", "unicorn", 24, 6.6, 120, 35, "/products/unicorn-paint-kit"),
    ("DD-UNI-M", "Unicorn Paint Kit", "Medium", "unicorn", 34, 9.1, 150, 35, "/products/unicorn-paint-kit"),
    ("DD-UNI-L", "Unicorn Paint Kit", "Large", "unicorn", 49, 15.6, 90, 35, "/products/unicorn-paint-kit"),
    ("DD-SPACE-M", "Space Paint Kit", "Medium", "space", 36, 9.8, 100, 35, "/products/space-paint-kit"),
    ("DD-SPACE-L", "Space Paint Kit", "Large", "space", 52, 17.9, 60, 35, "/products/space-paint-kit"),
    ("DD-OCEAN-M", "Ocean Paint Kit", "Medium", "ocean", 34, 9.0, 80, 35, "/products/ocean-paint-kit"),
    ("DD-REFILL", "Paint Refill Pack", "One size", "addon", 12, 2.2, 200, 20, "/products/refill"),
    ("DD-EASEL", "Mini Easel", "One size", "addon", 19, 9.6, 60, 45, "/products/mini-easel"),
    ("DD-BUNDLE", "Family Bundle", "4 kits", "bundle", 89, 31.0, 50, 35, "/pages/bundle"),
]
FAMILIES = ["dino", "unicorn", "space", "ocean", "bundle"]
FAMILY_W = [34, 30, 14, 10, 12]

FORMATS = {"ugc_video": 1.28, "founder_video": 1.1, "product_demo_video": 1.0, "static_image": 0.78, "carousel": 0.9}
HOOKS = {"screen_time_guilt": 1.32, "unboxing": 1.12, "problem_question": 1.05, "testimonial": 1.0,
         "gift_idea": 0.95, "bold_claim": 0.82}
ANGLES = {"screen_free": 1.22, "gift": 1.14, "creativity": 1.0, "mess_free": 0.94, "value": 0.84}
OFFERS = {"none": 1.0, "free_shipping": 1.1, "bundle_save": 1.15, "20_off": 1.36, "bogo": 1.48}
CREATORS = {"in_house": 1.0, "agency": 0.9, "creator": 1.16}
COLORS = ["#E4572E", "#17BEBB", "#FFC914", "#76B041", "#6A4C93", "#F06595", "#3A86FF", "#FB8500"]

HOOK_LINES = {
    "screen_time_guilt": "Another afternoon lost to the tablet?",
    "unboxing": "Watch what's inside this box",
    "problem_question": "Rainy day and nothing to do?",
    "testimonial": "\"My six-year-old painted for two hours straight\"",
    "gift_idea": "The birthday gift that isn't more plastic",
    "bold_claim": "The best kids' paint kit ever made",
}
ANGLE_LINES = {
    "screen_free": "Screen-free time they actually ask for.",
    "gift": "Wrapped and ready for the next party.",
    "creativity": "Everything they need to make something of their own.",
    "mess_free": "Washable paint, wipe-clean mat, no drama.",
    "value": "Hours of painting for less than a cinema trip.",
}
OFFER_LINES = {"none": "", "free_shipping": "Free shipping today.", "bundle_save": "Save 10% on the Family Bundle.",
               "20_off": "20% off this week.", "bogo": "Buy one kit, get one free."}

BRANDS = [("PaintPals", "kids craft kits"), ("Tiny Monet", "kids craft kits"), ("Brushy Bears", "kids craft kits"),
          ("KiddoKanvas", "kids art subscription"), ("Splatter Club", "kids art subscription"),
          ("ArtNest", "family craft gifts"), ("Pebble & Pine", "wooden toys"), ("Mossy Fox", "wooden toys")]
EMOTIONS = ["joy", "relief", "pride", "nostalgia", "urgency", "curiosity"]

PAGES = {  # page -> list of (element, x0, y0, x1, y1, click weight); x is 0..1 of width, y is 0..1 of page height
    "/products/dino-paint-kit": [
        ("nav", 0.05, 0.00, 0.95, 0.03, 4), ("gallery", 0.05, 0.04, 0.52, 0.30, 22),
        ("title_price", 0.56, 0.04, 0.95, 0.10, 2), ("size_picker", 0.56, 0.11, 0.95, 0.16, 19),
        ("add_to_cart", 0.56, 0.17, 0.95, 0.21, 26), ("shipping_note", 0.56, 0.22, 0.95, 0.25, 3),
        ("whats_inside", 0.05, 0.33, 0.95, 0.48, 6), ("video", 0.05, 0.50, 0.95, 0.63, 5),
        ("reviews", 0.05, 0.65, 0.95, 0.82, 9), ("faq", 0.05, 0.84, 0.95, 0.93, 3),
        ("footer", 0.05, 0.95, 0.95, 1.00, 1)],
    "/products/unicorn-paint-kit": [
        ("nav", 0.05, 0.00, 0.95, 0.03, 4), ("gallery", 0.05, 0.04, 0.52, 0.30, 25),
        ("title_price", 0.56, 0.04, 0.95, 0.10, 2), ("size_picker", 0.56, 0.11, 0.95, 0.16, 17),
        ("add_to_cart", 0.56, 0.17, 0.95, 0.21, 24), ("shipping_note", 0.56, 0.22, 0.95, 0.25, 4),
        ("whats_inside", 0.05, 0.33, 0.95, 0.48, 7), ("video", 0.05, 0.50, 0.95, 0.63, 4),
        ("reviews", 0.05, 0.65, 0.95, 0.82, 10), ("faq", 0.05, 0.84, 0.95, 0.93, 2),
        ("footer", 0.05, 0.95, 0.95, 1.00, 1)],
    "/pages/bundle": [
        ("nav", 0.05, 0.00, 0.95, 0.03, 5), ("hero", 0.05, 0.04, 0.95, 0.24, 14),
        ("hero_button", 0.38, 0.19, 0.62, 0.23, 9), ("kit_grid", 0.05, 0.27, 0.95, 0.52, 21),
        ("price_table", 0.05, 0.55, 0.95, 0.70, 8), ("add_to_cart", 0.30, 0.72, 0.70, 0.77, 13),
        ("reviews", 0.05, 0.80, 0.95, 0.93, 4), ("footer", 0.05, 0.95, 0.95, 1.00, 1)],
    "/": [
        ("nav", 0.05, 0.00, 0.95, 0.04, 12), ("hero", 0.05, 0.05, 0.95, 0.30, 16),
        ("hero_button", 0.40, 0.24, 0.60, 0.28, 18), ("bestsellers", 0.05, 0.33, 0.95, 0.58, 30),
        ("story", 0.05, 0.61, 0.95, 0.78, 3), ("email_signup", 0.25, 0.81, 0.75, 0.90, 5),
        ("footer", 0.05, 0.93, 0.95, 1.00, 2)],
}


def _pois(R, lam):
    if lam <= 0:
        return 0
    if lam > 12:
        return max(0, int(R.gauss(lam, math.sqrt(lam)) + 0.5))
    L, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= R.random()
        if p <= L:
            return k
        k += 1


def run():
    R = random.Random(7)
    db.many("INSERT INTO products VALUES(?,?,?,?,?,?,?,?,?)", PRODUCTS)
    price = {p[0]: p[4] for p in PRODUCTS}
    by_family = {}
    for p in PRODUCTS:
        by_family.setdefault(p[3], []).append(p[0])

    # ---- campaigns and ads -------------------------------------------------------------------------------------
    camps = [("meta", "Prospecting | Broad | Advantage+", "sales", 900), ("meta", "Prospecting | Creative testing", "sales", 350),
             ("meta", "Retargeting | 30d visitors", "sales", 180), ("google", "PMax | All products", "sales", 420),
             ("google", "Search | Brand", "sales", 90), ("google", "Search | Non-brand kids craft", "sales", 210),
             ("tiktok", "Spark ads | Creators", "sales", 220)]
    for i, c in enumerate(camps, 1):
        db.x("INSERT INTO campaigns VALUES(?,?,?,?,?,?)", (i, c[0], c[1], c[2], c[3], "active"))
    ads = []

    def mk(platform, camp, n, fmts):
        for _ in range(n):
            fam = R.choices(FAMILIES, FAMILY_W)[0]
            fmt = R.choice(fmts)
            hook, angle = R.choice(list(HOOKS)), R.choice(list(ANGLES))
            offer = R.choices(list(OFFERS), [38, 14, 12, 24, 12])[0]
            creator = R.choices(list(CREATORS), [45, 25, 30])[0]
            if fmt == "ugc_video":
                creator = R.choice(["creator", "creator", "agency"])
            if fam == "bundle" and offer in ("bogo",):
                offer = "bundle_save"
            age = R.choice([R.randint(0, 20), R.randint(15, 60), R.randint(40, 130)])
            launch = TODAY - timedelta(days=age)
            ended = R.random() < 0.3 and age > 25
            end = launch + timedelta(days=R.randint(14, max(15, age - 3))) if ended else None
            aid = len(ads) + 1
            name = f"{fam}_{fmt}_{hook}_{offer}_v{aid:03d}"
            video = fmt.endswith("video")
            page = "/pages/bundle" if fam == "bundle" else f"/products/{fam}-paint-kit"
            budget = R.choice([18, 25, 30, 40, 55, 70, 95]) * (2.2 if platform == "google" else 1)
            ads.append(dict(
                id=aid, camp=camp, platform=platform, name=name, format=fmt, hook=hook, angle=angle, offer=offer,
                creator=creator, family=fam, launch=launch, end=end, page=page, budget=budget, video=video,
                duration=R.choice([12, 15, 22, 30, 45]) if video else 0,
                quality=R.lognormvariate(0, 0.28), fatigues=R.random() < 0.6, headline=HOOK_LINES[hook],
                body=(ANGLE_LINES[angle] + " " + OFFER_LINES[offer]).strip(),
                hold=R.uniform(0.12, 0.42)))

    mk("meta", 1, 26, list(FORMATS))
    mk("meta", 2, 22, list(FORMATS))
    mk("meta", 3, 8, ["static_image", "carousel", "ugc_video"])
    mk("google", 4, 5, ["product_demo_video", "static_image", "carousel"])
    mk("google", 5, 1, ["static_image"])
    mk("google", 6, 3, ["static_image"])
    mk("tiktok", 7, 9, ["ugc_video", "founder_video"])
    for a in ads:
        db.x("INSERT INTO ads VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            a["id"], a["camp"], a["platform"], a["name"], a["format"], a["hook"], a["angle"], a["offer"],
            a["creator"], a["family"], a["headline"], a["body"], "Shop now", a["launch"].isoformat(),
            a["end"].isoformat() if a["end"] else None, a["page"], a["duration"],
            "paused" if a["end"] else "active", COLORS[a["id"] % len(COLORS)]))

    # ---- days: ad delivery -> orders ---------------------------------------------------------------------------
    orders, lines, ad_rows = [], [], []
    oid = [1000]

    def order(d, channel, source, ad=None):
        fam = ad["family"] if ad and R.random() < 0.8 else R.choices(FAMILIES, FAMILY_W)[0]
        offer = ad["offer"] if ad else R.choices(["none", "20_off"], [80, 20])[0]
        if offer == "bundle_save":
            fam = "bundle"
        sku = R.choice(by_family[fam]) if fam != "bundle" else "DD-BUNDLE"
        if fam in ("dino", "unicorn"):
            sku = R.choices(by_family[fam], [30, 48, 22])[0]
        items = [[sku, 2 if R.random() < 0.12 else 1]]
        discount = 0.0
        if offer == "bogo":
            items[0][1] = max(2, items[0][1])
            discount = price[sku]
        if R.random() < 0.2:
            items.append(["DD-REFILL", 1])
        if R.random() < 0.07:
            items.append(["DD-EASEL", 1])
        gross = sum(price[s] * n for s, n in items)
        if offer == "20_off":
            discount = round(gross * 0.2, 2)
        if offer == "bundle_save":
            discount = round(gross * 0.1, 2)
        units = sum(n for _, n in items)
        ship_in = 0.0 if (offer == "free_shipping" or gross - discount >= 60 or channel == "amazon") else 5.95
        ship_out = round(5.9 + 1.15 * units, 2)
        net = gross - discount + ship_in
        fees = round(net * 0.15 + 4.6, 2) if channel == "amazon" else round(net * 0.029 + 0.3, 2)
        p_ref = 0.04 + (0.09 if any(s == "DD-EASEL" for s, _ in items) else 0) + (0.025 if sku.endswith("-L") else 0)
        refund = round(gross - discount, 2) if R.random() < p_ref else 0.0
        lost = ad is not None and R.random() < 0.12  # UTM stripped: the store sees a direct order
        new = R.random() < {"paid": 0.8, "email": 0.08, "organic": 0.55, "amazon": 0.7}[source]
        oid[0] += 1
        code = {"20_off": "SAVE20", "bogo": "BOGO", "bundle_save": "BUNDLE10"}.get(offer)
        orders.append([oid[0], d.isoformat(), channel, "direct" if lost else (ad["platform"] if ad else source),
                       None if (lost or not ad) else camps[ad["camp"] - 1][1], None if (lost or not ad) else ad["name"],
                       gross, discount, refund, ship_in, ship_out, fees, 0.0, code, int(new)])
        for s, n in items:
            share = price[s] * n / gross
            lines.append([oid[0], s, n, round((gross - discount) * share, 2), 0.0])
        return gross - discount

    base = {"meta": (14.0, 0.0125, 0.034), "google": (22.0, 0.034, 0.041), "tiktok": (8.5, 0.0095, 0.021)}
    inflate = {"meta": 0.2, "google": 0.42, "tiktok": 0.28}
    for i in range(DAYS):
        d = START + timedelta(days=i)
        season = 1 + 0.35 * max(0, i - 60) / 30  # holiday build-up in the last month
        weekend = 1.12 if d.weekday() >= 5 else 1.0
        for a in ads:
            if a["launch"] > d or (a["end"] and d > a["end"]):
                continue
            cpm, ctr, cvr = base[a["platform"]]
            age = (d - a["launch"]).days
            fatigue = max(0.5, 1 - 0.013 * max(0, age - 21)) if a["fatigues"] else 1.0
            spend = round(a["budget"] * R.uniform(0.8, 1.2) * (1.15 if season > 1.1 else 1), 2)
            imps = int(spend / (cpm * (1.1 if season > 1.1 else 1)) * 1000)
            ctr_a = ctr * FORMATS[a["format"]] * HOOKS[a["hook"]] * CREATORS[a["creator"]] * a["quality"] * fatigue
            clicks = _pois(R, imps * ctr_a)
            cvr_a = cvr * ANGLES[a["angle"]] * OFFERS[a["offer"]] * season * weekend * (a["quality"] ** 0.5)
            buys, rev = _pois(R, clicks * cvr_a), 0.0
            for _ in range(buys):
                rev += order(d, "shopify", "paid", a)
            claimed = buys + _pois(R, buys * inflate[a["platform"]] + (0.4 if a["camp"] == 5 else 0.0) * 6)
            aov = rev / buys if buys else 46.0
            v3 = int(imps * min(0.6, 0.22 * HOOKS[a["hook"]] * FORMATS[a["format"]])) if a["video"] else 0
            thru = int(v3 * a["hold"])
            ad_rows.append([a["id"], d.isoformat(), spend, imps, clicks, claimed, round(claimed * aov, 2), v3, thru,
                            int(v3 * 0.62), int(v3 * 0.41), int(v3 * 0.27) if thru else 0, int(thru * 0.8),
                            int(clicks * R.uniform(0.07, 0.12))])
        for _ in range(_pois(R, 46 * season * weekend)):
            order(d, "shopify", "organic")
        campaign_day = d.weekday() == 3
        n_email = _pois(R, (30 if campaign_day else 9) * season)
        e_rev = sum(order(d, "shopify", "email") for _ in range(n_email))
        db.x("INSERT INTO email_daily VALUES(?,?,?,?)", (d.isoformat(), "campaign" if campaign_day else "flows",
             42000 if campaign_day else 2600, round(e_rev * 1.9, 2)))  # Klaviyo-style claim, overstated
        for _ in range(_pois(R, 11 * season)):
            order(d, "amazon", "amazon")

    # ---- FIFO stock layers, then cost every line in date order ------------------------------------------------------
    demand = {}
    for ln in lines:
        demand[ln[1]] = demand.get(ln[1], 0) + ln[2]
    plan = {"DD-EASEL": (2.6, 0, 0), "DD-DINO-M": (0.5, 0.36, 0.17), "DD-UNI-L": (0.55, 0.4, 0.08)}
    layers, po_id = {}, 0
    cost = {p[0]: p[5] for p in PRODUCTS}
    for p in PRODUCTS:
        sku = p[0]
        f0, f1, f2 = plan.get(sku, (0.55, 0.45, 0.78))
        tot = demand.get(sku, 50)
        layers[sku] = []
        for frac, day, bump in ((f0, -20, 1.0), (f1, 33, 1.06), (f2, 66, 1.11)):
            if frac <= 0:
                continue
            po_id += 1
            recv = START + timedelta(days=day)
            qty = int(tot * frac)
            db.x("INSERT INTO purchase_orders VALUES(?,?,?,?,?,?,?)", (po_id, sku, qty, round(cost[sku] * bump, 2),
                 (recv - timedelta(days=p[7])).isoformat(), recv.isoformat(), "received"))
            layers[sku].append([po_id, recv.isoformat(), qty, qty, round(cost[sku] * bump, 2)])
    for sku, qty, eta in (("DD-DINO-M", 900, 9), ("DD-UNI-M", 700, 16), ("DD-BUNDLE", 260, 24)):
        po_id += 1
        db.x("INSERT INTO purchase_orders VALUES(?,?,?,?,?,?,?)", (po_id, sku, qty, round(cost[sku] * 1.13, 2),
             (TODAY - timedelta(days=22)).isoformat(), (TODAY + timedelta(days=eta)).isoformat(), "in_transit"))
    order_cogs = {}
    for ln in lines:  # already in date order
        need, c = ln[2], 0.0
        for lay in layers[ln[1]]:
            take = min(need, lay[3])
            lay[3] -= take
            c += take * lay[4]
            need -= take
            if not need:
                break
        c += need * layers[ln[1]][-1][4]
        ln[4] = round(c, 2)
        order_cogs[ln[0]] = order_cogs.get(ln[0], 0) + ln[4]
    for o in orders:
        o[12] = round(order_cogs[o[0]] if not o[8] else order_cogs[o[0]] * 0.35, 2)  # refunds: 65% restocked
    for sku, ls in layers.items():
        for lay in ls:
            db.x("INSERT INTO fifo_layers(sku,received,qty,remaining,unit_cost,po_id) VALUES(?,?,?,?,?,?)",
                 (sku, lay[1], lay[2], lay[3], lay[4], lay[0]))
    db.many("INSERT INTO orders VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", orders)
    db.many("INSERT INTO order_lines VALUES(?,?,?,?,?)", lines)
    db.many("INSERT INTO ad_daily VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", ad_rows)

    # ---- bank feed ---------------------------------------------------------------------------------------------
    bank = []
    day_net, day_ship, amazon_net = {}, {}, {}
    for o in orders:
        net = o[6] - o[7] + o[9] - o[8] - o[11]
        (amazon_net if o[2] == "amazon" else day_net).setdefault(o[1], 0.0)
        if o[2] == "amazon":
            amazon_net[o[1]] += net
        else:
            day_net[o[1]] += net
        day_ship[o[1]] = day_ship.get(o[1], 0) + o[10]
    spend_by = {}
    for r in ad_rows:
        plat = ads[r[0] - 1]["platform"]
        spend_by.setdefault(plat, {}).setdefault(r[1], 0.0)
        spend_by[plat][r[1]] += r[2]
    acc = {"meta": 0.0, "google": 0.0, "tiktok": 0.0}
    thresh = {"meta": 900, "google": 500, "tiktok": 400}
    label = {"meta": "FACEBK *ADS", "google": "GOOGLE*ADS", "tiktok": "TIKTOK ADS"}
    card_month = {}
    for i in range(DAYS):
        d = START + timedelta(days=i)
        ds = d.isoformat()
        src = (d - timedelta(days=2)).isoformat()
        if src in day_net and i != 41:  # day 41: a payout never arrives (reconciliation gap)
            amt = day_net[src] - (184.2 if i == 63 else 0)  # day 63: a chargeback shorts the payout
            bank.append([ds, "Checking", "SHOPIFY PAYOUT", round(amt, 2), "Sales clearing", "shopify:" + src, 1])
        if i % 14 == 13:
            amt = sum(v for k, v in amazon_net.items() if (d - timedelta(days=14)).isoformat() < k <= ds)
            bank.append([ds, "Checking", "AMAZON SETTLEMENT", round(amt, 2), "Sales clearing", "amazon:" + ds, 1])
        for plat in acc:
            acc[plat] += spend_by[plat].get(ds, 0)
            while acc[plat] >= thresh[plat]:
                acc[plat] -= thresh[plat]
                bank.append([ds, "Credit Card", label[plat], -thresh[plat], "Advertising", plat, 1])
                card_month[ds[:7]] = card_month.get(ds[:7], 0) + thresh[plat]
        if d.weekday() == 0:
            wk = sum(day_ship.get((d - timedelta(days=k)).isoformat(), 0) for k in range(1, 8))
            bank.append([ds, "Checking", "SHIPHAVEN 3PL INVOICE", -round(wk, 2), "Fulfilment", "3pl", 1])
        if d.day in (1, 15):
            bank.append([ds, "Checking", "GUSTO PAYROLL", -14500.0, "Payroll", None, 1])
        if d.day == 2:
            for desc, amt, cat in (("SHOPIFY PLUS SUBSCRIPTION", -399, "Software"), ("KLAVIYO", -720, "Software"),
                                   ("GORGIAS", -300, "Software"), ("WEWORK RENT", -2200, "Rent"),
                                   ("WAYFLYER REPAYMENT", -3100, "Loan repayment")):
                bank.append([ds, "Credit Card" if cat == "Software" else "Checking", desc, float(amt), cat, None, 1])
                if cat == "Software":
                    card_month[ds[:7]] = card_month.get(ds[:7], 0) - amt
        if d.day == 28:
            prev = card_month.get(ds[:7], 0)
            bank.append([ds, "Checking", "CARD PAYMENT THANK YOU", -round(prev, 2), "Card payment", None, 1])
            bank.append([ds, "Credit Card", "PAYMENT RECEIVED", round(prev, 2), "Card payment", None, 1])
    for po in db.q("SELECT * FROM purchase_orders"):
        if po["ordered"] >= START.isoformat():
            bank.append([po["ordered"], "Checking", "WIRE NINGBO BRIGHT ARTS CO", -round(po["qty"] * po["unit_cost"], 2),
                         "Inventory", f"po:{po['id']}", 1])
    for desc, amt in (("AMZN MKTP US*2K4RT", -86.4), ("PAYPAL *FIVERR", -240), ("UBER TRIP", -31.7), ("CANVA", -119.99),
                      ("ALIBABA.COM SAMPLE", -412), ("ADOBE CREATIVE CLOUD", -89.99), ("DELTA AIR 0062", -534.2),
                      ("STRIPE TRANSFER", 1260), ("USPS PO 4412", -58.3), ("NOTION LABS", -48), ("ZELLE J MARTIN", -900),
                      ("FEDEX 78812", -122.1), ("UPWORK -EDITOR", -650), ("TRADESHOW DEPOSIT", -1500)):
        ds = (START + timedelta(days=R.randint(50, DAYS - 1))).isoformat()
        bank.append([ds, R.choice(["Checking", "Credit Card"]), desc, amt, None, None, 0])
    bank.sort(key=lambda b: b[0])
    db.many("INSERT INTO bank_txn(date,account,description,amount,category,source_ref,reviewed) VALUES(?,?,?,?,?,?,?)", bank)

    # ---- competitor ad library ---------------------------------------------------------------------------------
    cid = 0
    for bi, (name, niche) in enumerate(BRANDS, 1):
        db.x("INSERT INTO brands VALUES(?,?,?,?,?)", (bi, name, niche, int(bi <= 4), (TODAY - timedelta(days=60)).isoformat()))
        for _ in range(R.randint(22, 38)):
            cid += 1
            fmt, hook, angle = R.choice(list(FORMATS)), R.choice(list(HOOKS)), R.choice(list(ANGLES))
            offer = R.choices(list(OFFERS), [40, 15, 10, 25, 10])[0]
            first = TODAY - timedelta(days=R.choice([R.randint(0, 10), R.randint(8, 45), R.randint(40, 200)]))
            active = R.random() < 0.62
            last = TODAY if active else first + timedelta(days=R.randint(3, 30))
            last = min(last, TODAY)
            tr = ""
            if fmt.endswith("video"):
                tr = (f"{HOOK_LINES[hook]} So we tried {name}. {ANGLE_LINES[angle]} "
                      f"Honestly the kids did not look up once. {OFFER_LINES[offer]} Link below.").replace("  ", " ")
            db.x("INSERT INTO comp_ads VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                cid, bi, R.choices(["meta", "tiktok", "google"], [70, 22, 8])[0], fmt, hook, angle, offer,
                HOOK_LINES[hook].replace("paint kit", niche), (ANGLE_LINES[angle] + " " + OFFER_LINES[offer]).strip(),
                tr, first.isoformat(), last.isoformat(), int(active), R.choice(EMOTIONS),
                f"https://{name.lower().replace(' ', '').replace('&', 'and')}.example/{R.choice(['', 'products/best-seller', 'pages/gift', 'pages/quiz'])}",
                COLORS[cid % len(COLORS)]))
    db.x("INSERT INTO boards(name) VALUES(?)", ("Screen-free hooks",))
    db.x("INSERT INTO boards(name) VALUES(?)", ("Q4 gifting",))
    for k, ca in enumerate(db.q("SELECT id FROM comp_ads WHERE hook='screen_time_guilt' AND active=1 LIMIT 6")):
        db.x("INSERT INTO swipes(comp_ad_id,board_id,tags,rating,notes,saved_at) VALUES(?,?,?,?,?,?)",
             (ca["id"], 1, "hook,screen-free", 3 + k % 3, "", (TODAY - timedelta(days=k)).isoformat()))

    # ---- storefront visits for the pixel and heat maps ---------------------------------------------------------
    ev = []
    paid = [o for o in orders if o[5]]
    names = [a["name"] for a in ads if a["platform"] != "google"]
    page_for = {a["name"]: a["page"] for a in ads}
    for s in range(7000):
        d = START + timedelta(days=R.randint(DAYS - 30, DAYS - 1))
        ad = R.choice(names) if R.random() < 0.6 else None
        page = page_for[ad] if ad else R.choices(list(PAGES), [20, 18, 10, 52])[0]
        if page not in PAGES:
            page = "/products/dino-paint-kit"
        sid, ts = f"s{s}", d.isoformat() + f"T{R.randint(7, 22):02d}:{R.randint(0, 59):02d}:00"
        camp = "paid" if ad else None
        intent = R.betavariate(2, 5) * (1.25 if ad and "screen_time_guilt" in ad else 1.0)
        depth = min(1.0, 0.18 + intent * 1.5 + R.uniform(-0.05, 0.1))
        ev.append([ts, d.isoformat(), sid, "page_view", page, None, None, None, None, camp, ad, None])
        ev.append([ts, d.isoformat(), sid, "scroll", page, None, None, round(depth, 2), None, camp, ad, None])
        els = [e for e in PAGES[page] if e[2] <= depth]
        atc = False
        for _ in range(_pois(R, 0.6 + intent * 4)):
            e = R.choices(els, [w[5] for w in els])[0]
            if R.random() < 0.08:  # dead click on whitespace or a non-link
                x_, y_, el = R.uniform(0.02, 0.98), R.uniform(0, depth), "dead_click"
            else:
                x_, y_, el = R.uniform(e[1], e[3]), R.uniform(e[2], e[4]), e[0]
            atc = atc or el == "add_to_cart"
            ev.append([ts, d.isoformat(), sid, "click", page, round(x_, 3), round(y_, 4), None, el, camp, ad, None])
        if atc and R.random() < 0.3:
            ev.append([ts, d.isoformat(), sid, "add_to_cart", page, None, None, None, None, camp, ad, None])
            if R.random() < 0.55:
                ev.append([ts, d.isoformat(), sid, "checkout_started", page, None, None, None, None, camp, ad, None])
                if R.random() < 0.62:
                    ev.append([ts, d.isoformat(), sid, "purchase", page, None, None, None, None, camp, ad,
                               round(R.choice(paid)[6], 2)])
    db.many("INSERT INTO signal_events(ts,date,session,type,page,x,y,depth,element,utm_campaign,utm_content,value) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", ev)

    db.kv_set("brand_kit", {
        "name": "Doodle Den", "voice": "warm, plain, a little funny; a parent talking to a parent",
        "colors": ["#E4572E", "#17BEBB", "#FFC914", "#1B1B1E"], "font": "Baloo 2 / Inter",
        "must_say": ["washable paint", "ages 4 to 10"], "never_say": ["best ever", "guaranteed", "educational toy"],
        "logo_position": "bottom right", "cta": "Shop now"})
    db.kv_set("goals", {"breakeven_roas": 1.6, "target_cpa": 30, "max_daily_budget_change_pct": 20,
                        "monthly_ad_budget": 75000})
    db.kv_set("store", {"name": "Doodle Den", "domain": "doodle-den.example", "currency": "USD", "invented": True})
    db.kv_set("opening", {"cash": 96000, "loan": 62000, "date": START.isoformat()})
    db.kv_set("today", TODAY.isoformat())
    from . import journeys
    journeys.build()
