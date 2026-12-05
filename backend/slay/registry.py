"""The tool surface. Every feature of every cloned app is one tool.

The screens call tools over HTTP and the agent calls the same tools in its loop, so there is one implementation of
each number and no routing table: the model reads the manifest and decides what to call.
"""
import calendar
from datetime import date, timedelta

from . import db

TOOLS = {}
PLATFORM_BASIS_APPS = {"motion", "marketer", "cuttable", "insights", "foreplay"}
NO_BASIS_NOTE = {"marketer.customers", "marketer.goals", "marketer.actions", "marketer.attribution", "marketer.tracking_check",
                 "marketer.incrementality", "cuttable.brand_kit", "cuttable.brand_check", "insights.sources", "insights.daily"}
PLATFORM_BASIS_NOTE = ("Orders in this workspace carry no ad tags, so 'store' orders, store ROAS and contribution per ad, campaign or channel use the "
                       "purchases each platform reports (which over-claim) and the store's average cost ratio. Treat them as upper limits. "
                       "Store-wide figures (revenue, margins, MER) are unaffected.")

DATE_PARAMS = {
    "start": {"type": "string", "description": "First day, YYYY-MM-DD. Default: 30 days before the last day of data."},
    "end": {"type": "string", "description": "Last day, YYYY-MM-DD. Default: the last day of data."},
}


COMPARE_PARAMS = {
    "compare_start": {"type": "string", "description": "First day of the period to compare against. Default: the calendar month before when "
                                                         "the period is a whole month, otherwise the equal-length period before."},
    "compare_end": {"type": "string", "description": "Last day of the comparison period."},
}


def tool(name, description, params=None, dates=False, writes=False, owner_only=False, compare=False):
    """Register a tool. writes=True changes stored data; owner_only=True can never be called by the agent."""
    def deco(fn):
        p = dict(params or {})
        if dates:
            p.update(DATE_PARAMS)
        if compare:
            p.update(COMPARE_PARAMS)
        TOOLS[name] = {"name": name, "app": name.split(".")[0], "description": description, "parameters": p,
                       "writes": writes, "owner_only": owner_only, "fn": fn}
        return fn
    return deco


def manifest(agent=False):
    out = []
    for t in TOOLS.values():
        if agent and t["owner_only"]:
            continue
        out.append({k: t[k] for k in ("name", "app", "description", "parameters", "writes", "owner_only")})
    return out


def call(name, args=None, agent=False):
    t = TOOLS.get(name)
    if not t:
        raise KeyError(f"unknown tool {name}")
    if agent and t["owner_only"]:
        raise PermissionError(f"{name} needs the owner; the agent can only prepare it")
    args = {k: v for k, v in (args or {}).items() if k in t["parameters"] and v not in (None, "")}
    res = t["fn"](**args)
    if isinstance(res, dict):
        src = sources_for(name)
        if src:
            res["sources"] = src
    if (t["app"] in PLATFORM_BASIS_APPS and name not in NO_BASIS_NOTE and (t["app"] != "foreplay" or name == "foreplay.lens")
            and isinstance(res, dict) and db.kv_get("attribution") == "platform"):
        res["attribution_basis"] = PLATFORM_BASIS_NOTE
        if res.get("headline") and "ROAS" in res["headline"] or "contribution" in str(res.get("headline", "")).lower():
            res["headline"] += " [Per-ad figures are platform-reported: these orders carry no ad tags.]"
    return res


def today():
    return date.fromisoformat(db.kv_get("today"))


def window(start=None, end=None, days=30):
    e = date.fromisoformat(end) if end else today()
    s = date.fromisoformat(start) if start else e - timedelta(days=days - 1)
    return s.isoformat(), e.isoformat()


def prev_window(s, e, compare_start=None, compare_end=None):
    """The period to compare with. A whole calendar month compares with the calendar month before it, a month to date
    with the same days of the month before, anything else with the equal-length period just before."""
    if compare_start and compare_end:
        return compare_start, compare_end
    s_, e_ = date.fromisoformat(s), date.fromisoformat(e)
    if s_.day == 1 and (s_.year, s_.month) == (e_.year, e_.month):
        pe = s_ - timedelta(days=1)
        ps = pe.replace(day=1)
        if e_.day == calendar.monthrange(e_.year, e_.month)[1]:
            return ps.isoformat(), pe.isoformat()
        return ps.isoformat(), min(pe, ps + (e_ - s_)).isoformat()
    n = (e_ - s_).days + 1
    return (s_ - timedelta(days=n)).isoformat(), (s_ - timedelta(days=1)).isoformat()


def div(a, b, nd=2):
    return round(a / b, nd) if b else None


def pct(a, b, nd=1):
    return round(100 * a / b, nd) if b else None


def money(v):
    return f"${v:,.0f}" if v is not None else "n/a"


# Which packet files and fields each tool reads. Shown with every answer on an imported workspace.
FILES = {
    "orders": ("shopify_orders_export.csv", "Name, Created at, Financial Status, Cancelled at, Lineitem quantity, Lineitem price, Lineitem sku, Discount Amount, Refunded Amount, Shipping"),
    "customers": ("shopify_orders_export.csv", "Customer ID (or Email), Created at"),
    "products": ("shopify_products_export.csv", "Variant SKU, Title, Option1 Value, Variant Price, Cost per item, Variant Inventory Qty"),
    "costs": ("shipping_invoices.csv", "month, amount_usd, orders_shipped, pick_pack_per_order, payment_fee_pct, payment_fee_fixed"),
    "suppliers": ("suppliers.csv", "sku, lead_time_days, open_po_qty, open_po_eta"),
    "meta": ("meta_ads_export", "Day, Campaign name, Ad name, Ad ID, Amount spent (USD), Impressions, Link clicks, Purchases, Purchases conversion value, video plays"),
    "ad_copy": ("ad_copy.csv", "Ad ID, Headline, Primary text, Format, Made by, Product, Launched"),
    "google": ("google_ads_campaign_report.csv", "Day, Campaign, Campaign type, Cost, Impr., Clicks, Conversions, Conv. value"),
    "competitors": ("meta_ad_library_competitors.csv", "Library ID, Page name, Ad delivery start time, Ad delivery stop time, Ad creative body, Ad creative link title"),
    "goals": ("goals.json", "goals.target_meta_cpa, goals.min_contribution_margin_pct, constraints.max_weekly_budget_shift_pct"),
    "brand_kit": ("brand_kit.json", "name, tone, banned_words"),
}
ADS, STORE = ["meta", "ad_copy", "google"], ["orders", "products", "costs"]
USES = {
    "motion": ADS + STORE, "foreplay": ["competitors"], "cuttable": ["brand_kit"] + ADS + STORE, "marketer": ADS + STORE, "insights": ADS + STORE + ["suppliers", "goals", "competitors"],
    "signal": [], "finaloop": STORE,
    "finaloop.pnl": STORE + ["meta", "google"], "finaloop.dashboard": STORE + ["meta", "google"], "finaloop.export_csv": STORE + ["meta", "google"],
    "finaloop.inventory": ["products", "orders", "suppliers"], "finaloop.balance_sheet": ["products", "orders"], "finaloop.cash_flow": [],
    "finaloop.reconciliation": [], "finaloop.transactions": [], "foreplay.lens": ["competitors", "meta", "ad_copy"],
    "marketer.customers": ["orders", "customers", "meta", "google"], "marketer.attribution": ["orders", "meta", "google"],
    "marketer.tracking_check": ["orders", "meta", "google"], "marketer.incrementality": ["meta", "orders", "customers"],
    "marketer.suggestions": ADS + STORE + ["goals", "suppliers"], "marketer.where_to_invest": ADS + STORE + ["goals", "suppliers"],
    "marketer.goals": ["goals", "meta", "google"], "marketer.overview": STORE + ["meta", "google", "customers"], "marketer.actions": [],
    "cuttable.brand_kit": ["brand_kit"], "cuttable.brand_check": ["brand_kit"],
}


def sources_for(name):
    ws = db.kv_get("workspace") or {}
    if ws.get("source") != "import":
        return None
    used = set((ws.get("report") or {}).get("files_used", []))
    out = []
    for key in USES.get(name, USES.get(name.split(".")[0], [])):
        f, fields = FILES[key]
        real = next((u for u in used if u.startswith(f.split(".")[0])), None)
        if real and not any(o["file"] == real and o["fields"] == fields for o in out):
            out.append({"file": real, "fields": fields})
    return out
