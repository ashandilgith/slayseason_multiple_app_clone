"""Owner import path: load a store packet into a clean workspace, with no database editing.

A packet is a folder or .zip in the same layout the research build accepts:

  exports/shopify_orders_export.csv        Shopify admin > Orders > Export (one row per line item)
  exports/shopify_products_export.csv      Handle, Title, Option1 Value, Variant SKU, Variant Price, Cost per item, Variant Inventory Qty
  exports/shopify_sales_over_time.csv      optional; used only to check the import against Shopify's own daily totals
  exports/meta_ads_export_*.csv            Meta Ads Manager daily export by ad
  exports/google_ads_campaign_report.csv   Google Ads campaign report by day (two title lines, then the header)
  exports/meta_ad_library_competitors.csv  optional
  owner/ad_copy.csv                        optional: Ad ID, Headline, Primary text, Format, Made by, Product, Launched
  owner/shipping_invoices.csv              optional: month, orders_shipped, amount_usd, pick_pack_per_order, payment_fee_pct, payment_fee_fixed
  owner/suppliers.csv                      optional: sku, lead_time_days, open_po_qty, open_po_eta
  owner/brand_kit.json, owner/goals.json   optional

Import replaces the whole workspace. Nothing in the packet is trusted as code: files are parsed as CSV or JSON only,
paths inside a zip are matched by name and never written to disk.

What an import cannot supply, and how the app says so:
- Orders carry no ad tags, so per-ad "store" figures fall back to what the platform reports (kv attribution=platform);
  every affected answer is marked.
- Hook and angle tags need a model to read the creative; imported ads are "untagged" on those two.
- No bank feed, pixel events or email data: those screens show as empty.
"""
import csv
import io
import json
import os
import re
import sys
import zipfile
from datetime import date, timedelta

from . import db

TABLES = ["products", "purchase_orders", "fifo_layers", "orders", "order_lines", "campaigns", "ads", "ad_daily", "email_daily",
          "bank_txn", "brands", "comp_ads", "boards", "swipes", "briefs", "gen_ads", "actions", "snapshots", "signal_events",
          "pixel_shares", "agent_runs", "customers", "order_customer", "touchpoints", "survey", "manual_journal", "ad_sku", "stock_snapshots", "report_gaps"]
KEEP_KV = ("signal_site_key",)
COLORS = ["#E4572E", "#17BEBB", "#FFC914", "#76B041", "#6A4C93", "#F06595", "#3A86FF", "#FB8500"]
MAX_BYTES = 40 * 1024 * 1024


class PacketError(ValueError):
    pass


def _num(v, default=0.0):
    try:
        return float(str(v).replace(",", "").replace("$", "").strip() or default)
    except ValueError:
        return default


def read_packet(source):
    """Return {lower-case file name: text} from a folder path, a zip path or zip bytes."""
    files = {}
    if isinstance(source, (bytes, bytearray)):
        if len(source) > MAX_BYTES:
            raise PacketError("Packet is larger than 40 MB")
        try:
            z = zipfile.ZipFile(io.BytesIO(source))
        except zipfile.BadZipFile:
            raise PacketError("That file is not a zip")
        for info in z.infolist():
            name = os.path.basename(info.filename).lower()
            if info.is_dir() or not name.endswith((".csv", ".json")) or name.startswith("."):
                continue
            if info.file_size > MAX_BYTES:
                raise PacketError(f"{name} is too large")
            files[name] = z.read(info).decode("utf-8-sig", errors="replace")
    elif os.path.isdir(source):
        for root, _, names in os.walk(source):
            for n in names:
                if n.lower().endswith((".csv", ".json")):
                    with open(os.path.join(root, n), encoding="utf-8-sig", errors="replace") as f:
                        files[n.lower()] = f.read()
    elif os.path.isfile(source):
        with open(source, "rb") as f:
            return read_packet(f.read())
    else:
        raise PacketError(f"No packet at {source}")
    return files


def _csv(text, skip_to=None):
    if skip_to:  # reports that start with title lines: jump to the header row
        lines = text.splitlines()
        i = next((k for k, ln in enumerate(lines) if ln.startswith(skip_to)), 0)
        text = "\n".join(lines[i:])
    return list(csv.DictReader(io.StringIO(text)))


def _pick(files, *patterns):
    for name, text in files.items():
        if any(re.fullmatch(p, name) for p in patterns):
            return name, text
    return None, None


def wipe():
    from . import journeys, ledger_store
    db.con().executescript(db.SCHEMA)
    journeys.init()
    ledger_store.init()
    c = db.con()
    for t in TABLES:
        c.execute(f"DELETE FROM {t}")
    keep = ",".join("?" * len(KEEP_KV))
    c.execute(f"DELETE FROM kv WHERE key NOT IN ({keep})", KEEP_KV)
    c.commit()


def reset_demo():
    """Back to the invented Doodle Den store."""
    from . import seed
    wipe()
    seed.run()
    db.kv_set("attribution", "tagged")
    db.kv_set("workspace", {"source": "demo", "name": "Doodle Den"})
    db.kv_set("customer_history", {"basis": "flag"})
    return {"ok": True, "store": db.kv_get("store"), "today": db.kv_get("today")}


def import_packet(source, name=None):
    files = read_packet(source)
    on, orders_text = _pick(files, r"shopify_orders_export.*\.csv")
    pn, products_text = _pick(files, r"shopify_products_export.*\.csv")
    if not orders_text or not products_text:
        raise PacketError("A packet needs at least shopify_orders_export.csv and shopify_products_export.csv. Found: " + (", ".join(sorted(files)) or "nothing"))
    warnings, used = [], [on, pn]
    wipe()

    # ---- products, stock, suppliers ------------------------------------------------------------------------------
    sup = {}
    sn, sup_text = _pick(files, r"suppliers.*\.csv")
    if sup_text:
        used.append(sn)
        sup = {r["sku"]: r for r in _csv(sup_text)}
    prods, cost = {}, {}
    for r in _csv(products_text):
        sku = (r.get("Variant SKU") or "").strip()
        if not sku:
            continue
        s = sup.get(sku, {})
        lead = int(_num(s.get("lead_time_days"), 30))
        qty, c = int(_num(r.get("Variant Inventory Qty"))), _num(r.get("Cost per item"))
        prods[sku], cost[sku] = r, c
        db.x("INSERT OR REPLACE INTO products VALUES(?,?,?,?,?,?,?,?,?)", (
            sku, r.get("Title", sku), r.get("Option1 Value") or "One size", r.get("Handle") or sku, _num(r.get("Variant Price")), c,
            0, lead, f"/products/{r.get('Handle') or sku}"))
        db.x("INSERT INTO fifo_layers(sku,received,qty,remaining,unit_cost,po_id) VALUES(?,?,?,?,?,?)", (sku, None, qty, qty, c, None))
        if _num(s.get("open_po_qty")) > 0:
            db.x("INSERT INTO purchase_orders(sku,qty,unit_cost,ordered,eta,status) VALUES(?,?,?,?,?,?)",
                 (sku, int(_num(s["open_po_qty"])), c, None, s.get("open_po_eta") or None, "in_transit"))
    if not sup:
        warnings.append("No suppliers.csv: lead times default to 30 days and no open purchase orders are known.")

    # ---- fulfilment and payment costs ----------------------------------------------------------------------------
    ship = {}
    hn, ship_text = _pick(files, r"shipping_invoices.*\.csv")
    if ship_text:
        used.append(hn)
        for r in _csv(ship_text):
            n = _num(r.get("orders_shipped")) or 1
            ship[r["month"]] = (_num(r.get("amount_usd")) / n + _num(r.get("pick_pack_per_order")), _num(r.get("payment_fee_pct"), 2.9) / 100,
                                _num(r.get("payment_fee_fixed"), 0.30))
    else:
        warnings.append("No shipping_invoices.csv: fulfilment cost is 0 and payment fees assume 2.9% + $0.30, so contribution is overstated.")
    last_ship = ship[max(ship)] if ship else (0.0, 0.029, 0.30)

    # ---- orders --------------------------------------------------------------------------------------------------
    orders, unknown_sku, skipped = {}, set(), 0
    for r in _csv(orders_text):
        oname = r.get("Name")
        if not oname:
            continue
        if oname not in orders:
            orders[oname] = dict(r, lines=[])
        if r.get("Lineitem sku") or r.get("Lineitem name"):
            orders[oname]["lines"].append((r.get("Lineitem sku") or r.get("Lineitem name"), int(_num(r.get("Lineitem quantity"), 1)), _num(r.get("Lineitem price"))))
    first_seen, o_rows, l_rows, oid = {}, [], [], 0
    for o in sorted(orders.values(), key=lambda o: o.get("Created at") or ""):
        if (o.get("Financial Status") or "").lower() in ("voided", "pending", "expired") or (o.get("Cancelled at") and not _num(o.get("Refunded Amount"))):
            skipped += 1
            continue
        d = (o.get("Created at") or "")[:10]
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", d):
            skipped += 1
            continue
        gross = sum(q * p for _, q, p in o["lines"])
        if gross <= 0:
            skipped += 1
            continue
        oid += 1
        discount, refund, ship_in = _num(o.get("Discount Amount")), _num(o.get("Refunded Amount")), _num(o.get("Shipping"))
        per_order, fee_pct, fee_fixed = ship.get(d[:7], last_ship)
        fees = round((gross - discount + ship_in + _num(o.get("Taxes"))) * fee_pct + fee_fixed, 2)
        cust = o.get("Customer ID") or o.get("Email") or None
        new = 1 if cust and cust not in first_seen else 0
        if cust:
            first_seen.setdefault(cust, d)
        cogs = 0.0
        for sku, q, p in o["lines"]:
            if sku not in cost:
                unknown_sku.add(sku)
            c = cost.get(sku, 0.0) * q
            cogs += c
            l_rows.append((oid, sku, q, round((gross - discount) * (q * p) / gross, 2), round(c, 2)))
        refunded_share = min(1.0, refund / (gross - discount)) if gross - discount > 0 else 0
        src = (o.get("Source") or "web").lower()
        o_rows.append((oid, d, "shopify", src, None, None, round(gross, 2), round(discount, 2), round(min(refund, gross - discount), 2), ship_in,
                       round(per_order, 2), fees, round(cogs * (1 - 0.65 * refunded_share), 2), o.get("Discount Code") or None, new))
    if not o_rows:
        raise PacketError("No usable orders in shopify_orders_export.csv")
    db.many("INSERT INTO orders VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", o_rows)
    db.many("INSERT INTO order_lines VALUES(?,?,?,?,?)", l_rows)
    if unknown_sku:
        warnings.append(f"{len(unknown_sku)} line-item SKUs are not in the products export, so their cost is 0: " + ", ".join(sorted(unknown_sku)[:6]))
    for sku in unknown_sku:
        db.x("INSERT OR IGNORE INTO products VALUES(?,?,?,?,?,?,?,?,?)", (sku, sku, "One size", "unknown", 0, 0, 0, 30, None))
    first_day, last_day = o_rows[0][1], max(r[1] for r in o_rows)
    if not any(o.get("Customer ID") or o.get("Email") for o in orders.values()):
        warnings.append("Orders have no Customer ID or Email, so new against returning customers cannot be told apart.")

    # ---- ads -----------------------------------------------------------------------------------------------------
    copy = {}
    cn, copy_text = _pick(files, r"ad_copy.*\.csv")
    if copy_text:
        used.append(cn)
        copy = {str(r.get("Ad ID")): r for r in _csv(copy_text)}
    title_to_family = {r.get("Title", "").lower(): r.get("Handle") for r in prods.values()}
    camp_ids, ad_rows, ads_seen = {}, [], {}

    def camp(platform, cname, objective="sales"):
        key = (platform, cname)
        if key not in camp_ids:
            camp_ids[key] = db.x("INSERT INTO campaigns(platform,name,objective,daily_budget,status) VALUES(?,?,?,?,?)", (platform, cname, objective, 0, "active"))
        return camp_ids[key]
    mn, meta_text = _pick(files, r"meta_ads_export.*\.csv")
    if meta_text:
        used.append(mn)
        for r in _csv(meta_text):
            if not r.get("Day") or not r.get("Ad ID"):
                continue  # the account summary row
            aid = int(_num(r["Ad ID"]))
            if aid not in ads_seen:
                c = copy.get(str(aid), {})
                fmt = (c.get("Format") or "").lower()
                made = (c.get("Made by") or "").lower()
                creator = "creator" if "creator" in made or "ugc" in made else "agency" if "agency" in made else "in_house"
                fmt = {"static": "static_image", "image": "static_image", "carousel": "carousel"}.get(fmt, ("ugc_video" if creator == "creator" else "video") if fmt == "video" else "unknown")
                text = f"{c.get('Headline', '')} {c.get('Primary text', '')} {r.get('Ad name', '')}".lower()
                offer = "free_shipping" if "free shipping" in text else "bundle_save" if "bundle" in text else "discount" if re.search(r"\d+ ?% off|save \$?\d|code ", text) else "none"
                prod = (c.get("Product") or "").lower()
                fam = next((h for t, h in title_to_family.items() if t and (t in prod or prod in t)), None) if prod else None
                ads_seen[aid] = db.x("INSERT INTO ads VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                    aid, camp("meta", r.get("Campaign name") or "Meta"), "meta", r.get("Ad name") or f"ad {aid}", fmt, "untagged", "untagged", offer,
                    creator, fam or "unknown", c.get("Headline") or r.get("Ad name"), c.get("Primary text") or "", "Shop now",
                    c.get("Launched") or r["Day"], None, None, int(_num(c.get("Video length (s)"))), "active", COLORS[aid % len(COLORS)]))
            v3 = int(_num(r.get("3-second video plays")))
            ad_rows.append((aid, r["Day"], _num(r.get("Amount spent (USD)")), int(_num(r.get("Impressions"))), int(_num(r.get("Link clicks"))),
                            _num(r.get("Purchases")), _num(r.get("Purchases conversion value")), v3, int(_num(r.get("ThruPlays"))),
                            int(_num(r.get("Video plays at 25%"))), int(_num(r.get("Video plays at 50%"))), int(_num(r.get("Video plays at 75%"))),
                            int(_num(r.get("Video plays at 95%"))), 0))
            if (r.get("Delivery status") or "").lower() == "inactive":
                db.x("UPDATE ads SET status='paused' WHERE id=?", (aid,))
        if not copy:
            warnings.append("No ad_copy.csv: Meta ads have no headline, format or product, so copy and format reports are empty.")
    else:
        warnings.append("No meta_ads_export file found.")
    gn, google_text = _pick(files, r"google_ads_campaign_report.*\.csv")
    if google_text:
        used.append(gn)
        gid = {}
        for r in _csv(google_text, skip_to="Day,"):
            if not re.fullmatch(r"\d{4}-\d\d-\d\d", r.get("Day") or ""):
                continue
            cname = r.get("Campaign") or "Google"
            if cname not in gid:
                kind = (r.get("Campaign type") or "search").lower().replace("performance max", "pmax")
                gid[cname] = 900000 + len(gid) + 1
                db.x("INSERT INTO ads VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                    gid[cname], camp("google", cname), "google", cname, kind, "untagged", "untagged", "none", "in_house", "unknown", cname, "",
                    "", r["Day"], None, None, 0, "active", COLORS[gid[cname] % len(COLORS)]))
            ad_rows.append((gid[cname], r["Day"], _num(r.get("Cost")), int(_num(r.get("Impr."))), int(_num(r.get("Clicks"))),
                            _num(r.get("Conversions")), _num(r.get("Conv. value")), 0, 0, 0, 0, 0, 0, 0))
    else:
        warnings.append("No google_ads_campaign_report.csv found.")
    db.many("INSERT INTO ad_daily VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", ad_rows)

    # ---- competitor ads ------------------------------------------------------------------------------------------
    kn, comp_text = _pick(files, r"meta_ad_library_competitors.*\.csv")
    if comp_text:
        used.append(kn)
        bid = {}
        for i, r in enumerate(_csv(comp_text), 1):
            page = r.get("Page name") or "Unknown"
            if page not in bid:
                bid[page] = db.x("INSERT INTO brands(name,niche,tracked,added) VALUES(?,?,?,?)", (page, "", 1, last_day))
            start, stop = (r.get("Ad delivery start time") or last_day)[:10], (r.get("Ad delivery stop time") or "")[:10]
            db.x("INSERT INTO comp_ads VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                int(_num(r.get("Library ID"), i)), bid[page], "meta", "unknown", "untagged", "untagged", "none", r.get("Ad creative link title") or "",
                r.get("Ad creative body") or "", "", start, stop or last_day, int(not stop), "unknown", "", COLORS[i % len(COLORS)]))

    # ---- owner settings ------------------------------------------------------------------------------------------
    def js(pattern):
        n, t = _pick(files, pattern)
        if not t:
            return {}
        used.append(n)
        try:
            return json.loads(t)
        except ValueError:
            warnings.append(f"{n} is not valid JSON and was ignored.")
            return {}
    kit, goals = js(r"brand_kit.*\.json"), js(r"goals.*\.json")
    store_name = name or kit.get("name") or re.sub(r"\s*\(.*\)$", "", str(goals.get("store", ""))) or "Imported store"
    db.kv_set("brand_kit", {"name": store_name, "voice": ", ".join(kit.get("tone", [])) or "not set", "colors": ["#3b5bdb", "#0b9e8f", "#FFC914", "#1B1B1E"],
                            "font": "not set", "must_say": kit.get("must_say", []), "never_say": kit.get("banned_words", []),
                            "logo_position": "bottom right", "cta": "Shop now"})
    tot = db.one("SELECT SUM(gross-discount-refund+shipping_charged) rev, SUM(cogs+shipping_cost+fees) costs FROM orders")
    ratio = tot["costs"] / tot["rev"] if tot["rev"] else 0
    g, c = goals.get("goals", {}), goals.get("constraints", {})
    month_start = last_day[:8] + "01"
    month_spend = db.one("SELECT COALESCE(SUM(spend),0) v FROM ad_daily WHERE date>=?", (month_start,))["v"]
    db.kv_set("goals", {"breakeven_roas": round(1 / (1 - ratio), 2) if ratio < 0.95 else 20.0, "target_cpa": _num(g.get("target_meta_cpa"), 30),
                        "max_daily_budget_change_pct": _num(c.get("max_weekly_budget_shift_pct"), 20), "monthly_ad_budget": round(month_spend) or 1,
                        "min_contribution_margin_pct": g.get("min_contribution_margin_pct"), "primary": g.get("primary")})
    db.kv_set("store", {"name": store_name, "domain": "", "currency": goals.get("currency", "USD"), "invented": "invented" in str(goals.get("store", "")).lower(), "imported": True})
    db.kv_set("opening", {"cash": 0, "loan": 0, "date": first_day})
    db.kv_set("today", last_day)
    db.kv_set("attribution", "platform")
    db.kv_set("customer_history", {"basis": "packet", "from": first_day, "has_ids": any(o.get("Customer ID") or o.get("Email") for o in orders.values())})

    # ---- check against Shopify's own daily report ------------------------------------------------------------------
    check = {"status": "not run: no shopify_sales_over_time.csv in the packet"}
    tn, sot = _pick(files, r"shopify_sales_over_time.*\.csv")
    if sot:
        used.append(tn)
        mine = {r["date"]: r for r in db.q("SELECT date, COUNT(*) orders, SUM(gross) gross, SUM(discount) discount FROM orders GROUP BY date")}
        days, off = 0, []
        rep_gross = rep_rev = rep_orders = 0.0
        for r in _csv(sot):
            d = r.get("Day")
            if not d or d not in mine and not _num(r.get("Orders")):
                continue
            days += 1
            m = mine.get(d, {"orders": 0, "gross": 0, "discount": 0})
            rep_gross += _num(r.get("Gross sales"))
            rep_rev += -_num(r.get("Sales reversals"))
            rep_orders += _num(r.get("Orders"))
            if abs(m["gross"] - _num(r.get("Gross sales"))) > 0.05 or abs(m["discount"] + _num(r.get("Discounts"))) > 0.05 or m["orders"] != int(_num(r.get("Orders"))):
                off.append({"day": d, "shopify_orders": int(_num(r.get("Orders"))), "imported_orders": m["orders"],
                            "shopify_gross": _num(r.get("Gross sales")), "imported_gross": round(m["gross"], 2)})
        my = db.one("SELECT SUM(gross) g, SUM(refund) r, COUNT(*) n FROM orders")
        check = {"status": "matched" if not off else "differences", "refunds_difference": round(my["r"] - rep_rev, 2), "days_checked": days, "days_matching": days - len(off), "days_off": off[:10],
                 "gross_sales": {"shopify_report": round(rep_gross, 2), "imported": round(my["g"], 2)},
                 "refunds": {"shopify_report": round(rep_rev, 2), "imported": round(my["r"], 2)},
                 "orders": {"shopify_report": int(rep_orders), "imported": my["n"]},
                 "note": "Daily gross sales, discounts and order counts are compared day by day. Refunds are compared in total only: "
                         "Shopify dates a reversal on the refund day, the orders export does not say which day that was."}
    warnings += ["Orders carry no ad tags (UTM), so per-ad 'store' figures use platform-reported purchases and the store's average cost ratio. Affected answers say so.",
                 "Hook and angle tags are not in the packet; imported ads are 'untagged' on those. Format, offer, maker and product come from ad_copy.csv.",
                 "No bank feed, email or pixel data in a packet: cash, reconciliation, email and heat-map screens are empty.",
                 "Ad accounts may report in a different time zone from the store; days are joined as written."]
    report = {"ok": True, "store": store_name, "period": [first_day, last_day], "files_used": sorted(set(used)),
              "files_ignored": sorted(set(files) - set(used)),
              "counts": {"orders": len(o_rows), "orders_skipped_voided_or_cancelled": skipped, "order_lines": len(l_rows), "products": len(prods),
                         "ads": len(ads_seen), "google_campaigns": sum(1 for k in camp_ids if k[0] == "google"), "ad_days": len(ad_rows),
                         "competitor_ads": db.one("SELECT COUNT(*) n FROM comp_ads")["n"]},
              "shopify_check": check, "warnings": warnings}
    db.kv_set("workspace", {"source": "import", "name": store_name, "report": report})
    return report


def export_demo_packet():
    """The current workspace written out as a packet zip: a template of the supported format (and a round-trip test)."""
    buf = io.BytesIO()
    z = zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED)

    def put(path, header, rows):
        s = io.StringIO()
        w = csv.writer(s)
        w.writerow(header)
        w.writerows(rows)
        z.writestr(path, s.getvalue())
    stock = {r["sku"]: r["u"] for r in db.q("SELECT sku, SUM(remaining) u FROM fifo_layers GROUP BY sku")}
    put("exports/shopify_products_export.csv", ["Handle", "Title", "Option1 Value", "Variant SKU", "Variant Price", "Cost per item", "Variant Inventory Qty", "Status"],
        [[p["family"], p["title"], p["variant"], p["sku"], p["price"], p["base_cost"], stock.get(p["sku"], 0), "active"] for p in db.q("SELECT * FROM products")])
    price = {p["sku"]: p["price"] for p in db.q("SELECT sku, price FROM products")}
    lines = {}
    for ln in db.q("SELECT * FROM order_lines"):
        lines.setdefault(ln["order_id"], []).append(ln)
    rows = []
    for o in db.q("SELECT * FROM orders WHERE channel='shopify' ORDER BY date, id"):
        ts = f"{o['date']} 12:00:00 +0000"
        for i, ln in enumerate(lines.get(o["id"], [])):
            head = [f"#{o['id']}", "", "refunded" if o["refund"] else "paid", ts, "fulfilled", "USD", round(o["gross"] - o["discount"], 2), o["shipping_charged"], 0,
                    round(o["gross"] - o["discount"] + o["shipping_charged"], 2), o["discount_code"] or "", o["discount"], ts] if i == 0 else \
                   [f"#{o['id']}", "", "", "", "", "", "", "", "", "", "", "", ts]
            tail = [o["refund"], "", "Shopify Payments", "", "web", o["id"], f"cust_{o['id'] if o['new_customer'] else o['id'] % 400}"] if i == 0 else ["", "", "", "", "", "", ""]
            rows.append(head + [ln["qty"], ln["sku"], price.get(ln["sku"], 0), ln["sku"]] + tail)
    put("exports/shopify_orders_export.csv", ["Name", "Email", "Financial Status", "Paid at", "Fulfillment Status", "Currency", "Subtotal", "Shipping", "Taxes", "Total",
                                              "Discount Code", "Discount Amount", "Created at", "Lineitem quantity", "Lineitem name", "Lineitem price", "Lineitem sku",
                                              "Refunded Amount", "Cancelled at", "Payment Method", "Tags", "Source", "Id", "Customer ID"], rows)
    put("exports/shopify_sales_over_time.csv", ["Day", "Orders", "Gross sales", "Discounts", "Sales reversals", "Net sales", "Shipping charges", "Duties", "Additional fees", "Taxes", "Total sales"],
        [[r["date"], r["n"], round(r["g"], 2), round(-r["d"], 2), round(-r["r"], 2), round(r["g"] - r["d"] - r["r"], 2), round(r["s"], 2), 0, 0, 0, round(r["g"] - r["d"] - r["r"] + r["s"], 2)]
         for r in db.q("SELECT date, COUNT(*) n, SUM(gross) g, SUM(discount) d, SUM(refund) r, SUM(shipping_charged) s FROM orders WHERE channel='shopify' GROUP BY date ORDER BY date")])
    meta = db.q("""SELECT d.*, a.name, a.status, c.name camp FROM ad_daily d JOIN ads a ON a.id=d.ad_id JOIN campaigns c ON c.id=a.campaign_id
                   WHERE a.platform='meta' ORDER BY d.date, a.id""")
    put("exports/meta_ads_export.csv", ["Reporting starts", "Reporting ends", "Day", "Campaign name", "Ad set name", "Ad name", "Ad ID", "Delivery status", "Attribution setting",
                                        "Amount spent (USD)", "Impressions", "Reach", "Frequency", "Link clicks", "CTR (link click-through rate)", "Purchases",
                                        "Purchases conversion value", "Cost per purchase", "3-second video plays", "ThruPlays", "Video plays at 25%", "Video plays at 50%",
                                        "Video plays at 75%", "Video plays at 95%"],
        [["", "", r["date"], r["camp"], "Broad", r["name"], r["ad_id"], "active" if r["status"] == "active" else "inactive", "7-day click or 1-day view", r["spend"],
          r["impressions"], "", "", r["clicks"], "", r["purchases"], r["revenue"], "", r["v3s"] or "", r["thruplay"] or "", r["p25"] or "", r["p50"] or "", r["p75"] or "",
          r["p100"] or ""] for r in meta])
    g = db.q("""SELECT d.date, c.name camp, SUM(d.spend) s, SUM(d.impressions) i, SUM(d.clicks) k, SUM(d.purchases) p, SUM(d.revenue) v
                FROM ad_daily d JOIN ads a ON a.id=d.ad_id JOIN campaigns c ON c.id=a.campaign_id WHERE a.platform='google' GROUP BY 1,2 ORDER BY 1,2""")
    s = io.StringIO()
    s.write("Campaign report\n\"exported from the demo workspace\"\n")
    w = csv.writer(s)
    w.writerow(["Day", "Campaign", "Campaign type", "Currency code", "Cost", "Impr.", "Clicks", "Conversions", "Conv. value"])
    w.writerows([[r["date"], r["camp"], "Performance Max" if "pmax" in r["camp"].lower() else "Search", "USD", round(r["s"], 2), r["i"], r["k"], r["p"], round(r["v"], 2)] for r in g])
    z.writestr("exports/google_ads_campaign_report.csv", s.getvalue())
    put("exports/meta_ad_library_competitors.csv", ["Library ID", "Page name", "Ad delivery start time", "Ad delivery stop time", "Platforms", "Ad creative body", "Ad creative link title", "Call to action"],
        [[c["id"], c["brand"], c["first_seen"], "" if c["active"] else c["last_seen"], "Facebook, Instagram", c["body"], c["headline"], "Shop now"]
         for c in db.q("SELECT c.*, b.name brand FROM comp_ads c JOIN brands b ON b.id=c.brand_id")])
    titles = {p["family"]: p["title"] for p in db.q("SELECT family, title FROM products")}
    put("owner/ad_copy.csv", ["Ad ID", "Ad name", "Headline", "Primary text", "Format", "Video length (s)", "Made by", "Product", "Launched"],
        [[a["id"], a["name"], a["headline"], a["body"], "video" if "video" in a["format"] else "carousel" if a["format"] == "carousel" else "static", a["duration_s"] or "",
          {"creator": "Creator (UGC)", "agency": "Agency"}.get(a["creator"], "In-house"), titles.get(a["family"], a["family"]), a["launch_date"]]
         for a in db.q("SELECT * FROM ads WHERE platform='meta'")])
    put("owner/shipping_invoices.csv", ["month", "carrier", "orders_shipped", "amount_usd", "pick_pack_per_order", "payment_fee_pct", "payment_fee_fixed"],
        [[r["m"], "3PL", r["n"], round(r["c"], 2), 0, 2.9, 0.30] for r in db.q("SELECT substr(date,1,7) m, COUNT(*) n, SUM(shipping_cost) c FROM orders WHERE channel='shopify' GROUP BY 1")])
    put("owner/suppliers.csv", ["sku", "lead_time_days", "open_po_qty", "open_po_eta"],
        [[p["sku"], p["lead_days"], po["qty"] if po else 0, po["eta"] if po else ""] for p in db.q("SELECT * FROM products")
         for po in [db.one("SELECT * FROM purchase_orders WHERE sku=? AND status='in_transit'", (p["sku"],))]])
    kit = db.kv_get("brand_kit") or {}
    z.writestr("owner/brand_kit.json", json.dumps({"name": kit.get("name"), "tone": [kit.get("voice", "")], "banned_words": kit.get("never_say", []), "must_say": kit.get("must_say", [])}, indent=1))
    gl = db.kv_get("goals") or {}
    z.writestr("owner/goals.json", json.dumps({"store": f"{kit.get('name')} (invented)", "currency": "USD", "goals": {"target_meta_cpa": gl.get("target_cpa")},
                                               "constraints": {"max_weekly_budget_shift_pct": gl.get("max_daily_budget_change_pct")}}, indent=1))
    z.close()
    return buf.getvalue()


if __name__ == "__main__":  # python -m slay.importer <packet folder or zip> | --reset
    if len(sys.argv) != 2:
        sys.exit("usage: python -m slay.importer <packet folder or .zip>   or   python -m slay.importer --reset")
    out = reset_demo() if sys.argv[1] == "--reset" else import_packet(sys.argv[1])
    print(json.dumps(out, indent=1))
