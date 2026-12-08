"""A simulated model: stands in for the cloud model until a key is connected.

It plays the same role in the loop as a real model: read the question, choose tools and arguments from the
manifest, read the results, decide whether a follow-up call is needed, then write the answer from the results.
It is deterministic text matching, not reasoning: it understands the vocabulary below and nothing else, and it
says so when a question falls outside it. Every number it writes is copied from a tool result.
"""
import math
import re

from . import db
from .registry import manifest, today

# Words a founder uses -> words the tool descriptions use. Expands the question before matching.
SYNONYMS = {
    "insight": "insights feed risks opportunities", "insights": "insights feed risks opportunities", "risks": "insights feed risks", "opportunities": "insights feed opportunities",
    "daily": "daily performance day", "sources": "sources data",
    "profit": "pnl contribution margin operating profit", "profitable": "contribution margin sku", "profitability": "pnl contribution margin",
    "money": "contribution margin", "margin": "margin contribution pnl dashboard", "margins": "margin contribution sku margins",
    "product": "sku product family margins", "products": "sku product family margins", "sku": "sku margins", "skus": "sku margins",
    "size": "variant size sku margins", "sizes": "variant size sku margins",
    "stock": "inventory stock cover reorder", "inventory": "inventory stock cover", "reorder": "inventory reorder", "stockout": "inventory stockout",
    "cash": "cash flow balance", "runway": "cash flow runway month", "bank": "bank transactions feed", "payout": "payout reconciliation", "payouts": "payout reconciliation",
    "uncategorised": "transactions review category", "uncategorized": "transactions review category", "bookkeeping": "transactions category",
    "pnl": "pnl profit loss", "p&l": "pnl profit loss", "revenue": "revenue overview dashboard", "sales": "revenue overview dashboard",
    "creative": "creative ads top performing", "creatives": "creative ads top performing", "ad": "ads creative", "ads": "ads creative",
    "hook": "hook comparative tag", "hooks": "hook comparative tag", "format": "format comparative", "formats": "format comparative",
    "angle": "angle comparative", "angles": "angle comparative", "offer": "offer comparative", "offers": "offer comparative",
    "discount": "offer discount comparative", "discounts": "offer discount comparative", "ugc": "format creator comparative",
    "winning": "top performing leaderboard make", "winners": "top performing leaderboard",
    "best": "top performing", "worst": "top performing", "fatigue": "fatigue", "fatiguing": "fatigue", "tired": "fatigue",
    "launch": "launch analysis", "launched": "launch analysis", "launches": "launch analysis", "new": "launch",
    "creator": "creator leaderboard", "creators": "creator leaderboard hit rate", "agency": "creator leaderboard",
    "next": "make next", "replace": "fatigue plan", "fall": "dashboard previous pnl", "fell": "dashboard previous pnl", "down": "dashboard previous anomalies", "contribution": "contribution pnl dashboard",
    "attribution": "attribution claims", "overclaim": "attribution claims", "claiming": "attribution claims", "claim": "attribution claims",
    "over": "", "tracking": "attribution pixel health", "meta": "attribution campaigns platform", "facebook": "attribution campaigns platform",
    "google": "attribution campaigns platform", "tiktok": "attribution campaigns platform", "klaviyo": "attribution email", "email": "attribution email",
    "roas": "overview campaigns roas", "mer": "overview mer", "cac": "overview cac", "cpa": "campaigns cpa", "spend": "overview campaigns spend budget",
    "budget": "budget suggestions goals", "scale": "suggestions scale budget", "pause": "suggestions pause budget", "cut": "suggestions pause budget",
    "campaign": "campaigns tree", "campaigns": "campaigns tree", "anomaly": "anomalies", "anomalies": "anomalies", "changed": "anomalies recap",
    "wrong": "anomalies", "dropped": "anomalies", "drop": "funnel scroll", "week": "weekly recap", "weekly": "weekly recap", "recap": "weekly recap",
    "summary": "weekly recap dashboard", "approve": "actions approvals queue", "approvals": "actions approvals queue", "waiting": "actions queue",
    "competitor": "spyder competitor brands lens", "competitors": "spyder competitor brands lens field", "rivals": "spyder competitor",
    "library": "discovery search library", "inspiration": "discovery swipe", "swipe": "swipe file", "board": "swipe board", "boards": "swipe board",
    "brief": "brief briefs", "briefs": "brief briefs", "transcript": "discovery transcripts", "running": "discovery spyder longest",
    "brand": "brand kit", "voice": "brand kit", "generate": "generate batch ads", "batch": "generate batch", "publish": "prepare publish package",
    "learnings": "learnings", "learned": "learnings",
    "heatmap": "heatmap clicks scroll", "heat": "heatmap", "click": "heatmap clicks", "clicks": "heatmap clicks", "scroll": "heatmap scroll",
    "visitors": "funnel pages heatmap", "visitor": "funnel heatmap", "landing": "by_ad pages landing", "page": "pages heatmap", "pages": "pages",
    "funnel": "funnel", "checkout": "funnel", "cart": "funnel add cart", "conversion": "funnel", "pixel": "pixel health signal", "working": "", "install": "install pixel",
    "store": "", "business": "dashboard weekly recap overview",
}
STOP = set("""a an and any are as at be been by can did do does for from get give has have how i if in is it its me my of on
or our out show so tell than that the their them there these this to us was we were what when where which who why will with you your
should would could much many more most make made after before about into over under all each per vs not no yes please""".split())
# Common ways an owner phrases a question -> the tools that answer it. Adds to the word match above.
PHRASES = [
    (r"\bstatic|\bimages?\b|\bcarousel|\bugc\b|\bvideos?\b", {"motion.comparative": 7, "motion.top_performing": 6}),
    (r"\bcopy\b|headline|wording|\bwords\b|\btext\b|messag|caption", {"motion.copy_analysis": 12}),
    (r"invest|double down|put more|more budget|more money|\bscale\b|where.*\b(spend|budget)\b", {"marketer.where_to_invest": 12}),
    (r"wast|losing money|lose money|\bkill\b|stop spending|cut back|pull back|burning", {"marketer.where_to_invest": 12}),
    (r"how much.*\b(make|made|earn|earned|profit)|true profit|profitab|bottom line|did we make", {"finaloop.pnl": 12}),
    (r"accurate|\btrust\b|over.?claim|inflat|reporting (right|correct)|believe", {"marketer.attribution": 12}),
    (r"what('s| is)? ?work|what works|summary.*(ads|creativ)|pattern", {"motion.what_to_make_next": 16}),
    (r"discount|\boffers?\b|promo|bogo|free shipping", {"motion.comparative": 12}),
    (r"which products?|what products?|best.?sell|product.*work", {"finaloop.sku_margins": 9}),
    (r"going on with|how is|how are|what about", {"marketer.campaigns": 4, "marketer.anomalies": 3}),
    (r"best (ad|creative|performer)|top (ad|creative)|individual ad", {"motion.top_performing": 9}),
    (r"compar|\bvs\b|versus|month.?(to|on|over).?month|against (last|the previous)|improv|(getting|got|get) (better|worse)|deteriorat|\bworse\b|declin|worsen|going (up|down)|trend|what changed|falling|dropping|slipping", {"marketer.movers": 16}),
    (r"new (vs|versus|or|and|against) (returning|repeat|existing)|returning customers?|repeat (customers?|buyers?|purchase)|new customers?|first.?time buyers?|retention", {"marketer.customers": 16}),
    (r"tracking|\butm\b|untagged|pixel (broke|broken|down|issue)|tag(s|ging)? (broke|broken|missing)|under.?report|stopped (reporting|tracking)|missing (orders|conversions)", {"marketer.tracking_check": 16, "marketer.attribution": 8}),
    (r"incremental|would have (bought|purchased|happened|converted) anyway|cannibal|holdout|lift test|truly (driving|adding)|really (driving|adding)", {"marketer.incrementality": 18}),
    (r"retarget|remarket", {"marketer.incrementality": 6, "marketer.campaigns": 4}),
    (r"attribution model|multi.?touch|first.?(click|touch)|last.?click|linear|time.?decay|position.?based|view.?through|clicks? (and|\+) views?|new.?customer roas|nc.?roas", {"measure.attribution": 20}),
    (r"journey|path to (purchase|buy)|touch.?points?|how many (touches|visits)|before (they|customers) (buy|bought)|days to (convert|purchase)", {"measure.journeys": 20}),
    (r"lifetime value|\bltv\b|\bclv\b|cohort|repeat rate|come back|churn|best customers", {"measure.cohorts": 22}),
    (r"correlat|relationship between|move together|halo|does .* drive|linked to", {"measure.metrics_explorer": 20}),
    (r"survey|how did (they|customers|people) (hear|find)|word of mouth|hdyhau", {"measure.survey": 22}),
    (r"\bmmm\b|marketing mix|media mix|mix model|budget mix|optimal (budget|mix|split)|split (the|my|our) budget", {"measure.mix": 22}),
    (r"benchmark|(on|above|below|off) target|hitting (the|our) target|target (roas|cpa)", {"measure.benchmarks": 18}),
    (r"ledger|journal|trial balance|balance sheet|chart of accounts|the books|double.?entry|accountant", {"ledger.statements": 18, "ledger.trial_balance": 8}),
    (r"cash forecast|forecast (cash|our cash|my cash)|run out of (cash|money)|cash (next|over the next)|13.?week", {"ledger.cash_forecast": 24}),
    (r"\balerts?\b|notify|kpi watch", {"measure.alerts": 16}),
    (r"decisions?\b|what should (i|we) (do|decide|focus)|priorit|to.?do list|inbox", {"decisions.inbox": 20}),
    (r"amazon (settlement|payout)|settlements?", {"finaloop.amazon_reconciliation": 20}),
    (r"product analytics|products? .* (in|from) ads|which products? .* ads", {"measure.product_analytics": 16}),
]
# Questions about measurement, not performance: never follow them with budget advice.
MEASUREMENT = r"tracking|\butm\b|untagged|attribut|over.?claim|accurate|incremental|holdout|would have .* anyway|pixel|under.?report|incomplete|missing data"
PRODUCTION = r"brand|generate|\bbatch|publish|storyboard|learnings|production|on.?brand|banned|must say|never say|draft (ads?|copy)|brief"
# Things an owner may ask that this data cannot answer. Better a plain "can't" than the nearest tool.
UNSUPPORTED = [
    (r"(names?|emails?|who) (of|are) (our|my|the) (best|top) customers|top customers by name", "Customers are numbered, not named, so individual customers cannot be listed. Cohorts and lifetime value by first month or channel are available."),
    (r"(revenue|sales) forecast|forecast (revenue|sales|demand)|predict|projection|next (month|quarter|year).{0,12}(revenue|sales)|will (revenue|sales) |going to (make|sell)", "There is no sales forecasting here; every sales figure is a past period. Trends between two past periods and a 13-week cash forecast are available."),
    (r"\bnps\b|reviews?\b|sentiment|customer (feedback|satisfaction)|support tickets", "No review, survey or support data is connected."),
    (r"competitor.*(revenue|sales|spend|budget|roas)|how much (is|are) .* (competitor|they) (spend|mak)", "The ad library shows which competitor ads run and for how long, not what competitors spend or earn."),
    (r"\btax\b|\bvat\b|payroll detail|salary|salaries", "Tax and payroll detail are not modelled; the P&L holds payroll only as one bank category."),
]
MONTHS = {m: i + 1 for i, m in enumerate("january february march april may june july august september october november december".split())}
OWN_FORMATS = {"static": "static_image", "statics": "static_image", "image": "static_image", "images": "static_image", "ugc": "ugc_video",
               "founder": "founder_video", "carousel": "carousel", "carousels": "carousel", "demo": "product_demo_video"}
ACTION_VERBS = {"create", "draft", "generate", "build", "queue", "save", "write", "prepare", "package", "send", "start", "track"}
PLATFORMS = {"meta": "meta", "facebook": "meta", "instagram": "meta", "google": "google", "tiktok": "tiktok"}
DIMS = {"hook": "hook", "hooks": "hook", "format": "format", "formats": "format", "angle": "angle", "angles": "angle",
        "offer": "offer", "offers": "offer", "discount": "offer", "discounts": "offer", "creator": "creator", "creators": "creator",
        "agency": "creator", "platform": "platform", "platforms": "platform", "landing": "landing_page"}
METRICS = {"roas": "store_roas", "contribution": "contribution", "profit": "contribution", "profitable": "contribution", "cpa": "cpa",
           "ctr": "ctr", "spend": "spend", "hook rate": "hook_rate", "hold rate": "hold_rate", "purchases": "purchases", "money": "contribution"}
LABELS = ("platform_label", "settled", "name", "group", "key", "title", "ad", "sku", "value", "brand", "page", "step", "where", "source", "channel", "campaign",
          "sales_date", "element", "description", "headline", "text", "check", "type", "cohort", "answer", "week", "rule", "path", "number")
NUMS = ("customers", "ltv_30d", "ltv_90d", "repeat_30d_pct", "responses", "pct", "closing_cash", "net", "value", "fired", "orders", "revenue",
        "estimated_return_per_dollar", "balance", "debit", "credit", "why", "impact", "action", "contribution", "store_roas", "roas", "spend", "net_revenue", "contribution_margin_pct", "units", "days_of_cover", "status",
        "change_pct", "over_claim_pct", "store_orders", "claimed_purchases", "hit_rate", "drop_pct", "spend_last_7d", "verdict",
        "vs_account_pct", "gap", "field_share", "our_spend_share", "share", "clicks", "visits", "atc_rate", "purchase_rate",
        "sessions", "of_previous_pct", "days_running", "active_ads", "launched_14d", "expected", "difference", "amount",
        "impact_14d", "metric", "likely_driver", "on_hand", "cpa", "ctr", "hook_rate")
MONEY = {"ltv_30d", "ltv_60d", "ltv_90d", "ltv_first_order", "closing_cash", "net", "debit", "credit", "balance", "impact", "contribution", "spend", "net_revenue", "spend_last_7d", "expected", "difference", "amount", "impact_14d", "cpa", "revenue",
         "store_revenue", "inventory_value"}
PCT = {"contribution_margin_pct", "change_pct", "over_claim_pct", "hit_rate", "drop_pct", "vs_account_pct", "field_share",
       "our_spend_share", "share", "atc_rate", "purchase_rate", "of_previous_pct", "ctr", "hook_rate", "spend_share"}
LISTS = ("improving", "issues", "derived", "rows", "make_more", "steps", "learnings", "checks", "ads", "package", "stop")
FOLLOW = {  # after a tool answers, the one further call worth making when the question asks for it
    "why": {"marketer.anomalies": "motion.fatigue", "marketer.overview": "marketer.anomalies", "finaloop.dashboard": "finaloop.pnl",
            "motion.top_performing": "motion.comparative", "signal.funnel": "signal.heatmap", "finaloop.pnl": "finaloop.sku_margins"},
    "do": {"motion.fatigue": "cuttable.plan", "motion.comparative": "motion.what_to_make_next", "motion.top_performing": "marketer.suggestions",
           "marketer.attribution": "marketer.suggestions", "marketer.overview": "marketer.suggestions", "marketer.campaigns": "marketer.suggestions",
           "marketer.anomalies": "marketer.suggestions", "foreplay.lens": "motion.what_to_make_next", "foreplay.spyder": "foreplay.lens",
           "finaloop.sku_margins": "finaloop.inventory", "signal.heatmap": "signal.by_ad", "finaloop.pnl": "marketer.suggestions"},
}


def _stem(w):
    for suf in ("ing", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


def _tokens(text):
    return [_stem(w) for w in re.findall(r"[a-z&]{2,}", text.lower().replace("_", " "))]


def understand(question):
    """Pull out what the question names: time window, platform, tag dimension, metric, product, page, brand, ad."""
    ql = question.lower()
    words = re.findall(r"[a-z&]+", ql)
    e = {"words": words, "action": bool(ACTION_VERBS & set(words)),
         "why": bool(re.search(r"\bwhy\b|\bcause|\bexplain|\bdriver|what happened|what changed", ql)),
         "do": bool(re.search(r"\bshould\b|\bwhat (do|to)\b|\brecommend|\bnext step|\bfix\b|\bimprove|\breplace", ql))}
    m = re.search(r"(\d+)\s*(day|week|month)", ql)
    if m:
        e["days"] = int(m.group(1)) * {"day": 1, "week": 7, "month": 30}[m.group(2)]
    elif re.search(r"this week|last week|past week|weekly", ql):
        e["days"] = 7
    elif re.search(r"past month", ql):
        e["days"] = 30
    elif re.search(r"quarter|all time|overall", ql):
        e["days"] = 90
    # exact dates the question names win over a rolling window
    import calendar
    t = today()

    def month_span(m, clip=True):
        y = t.year if m <= t.month else t.year - 1
        last = f"{y}-{m:02d}-{calendar.monthrange(y, m)[1]:02d}"
        return f"{y}-{m:02d}-01", (min(last, t.isoformat()) if clip else last)
    iso = re.findall(r"\b(20\d\d-\d\d-\d\d)\b", ql)
    months = list(dict.fromkeys(w for w in words if w in MONTHS))
    if len(iso) >= 2:
        e["start"], e["end"] = sorted(iso)[0], sorted(iso)[-1]
    elif len(iso) == 1:
        e["start"] = e["end"] = iso[0]
    elif months:
        spans = sorted(month_span(MONTHS[m]) for m in months[:2])
        e["start"], e["end"] = spans[-1]  # the later month is the period asked about
        if len(spans) == 2:
            e["compare_start"], e["compare_end"] = spans[0]  # the earlier month is what it is compared with
        e.pop("days", None)
    elif re.search(r"\blast month\b|previous month|month before", ql) and not re.search(r"this month", ql):
        first = t.replace(day=1)
        pe = first - __import__("datetime").timedelta(days=1)
        e["start"], e["end"] = pe.replace(day=1).isoformat(), pe.isoformat()
        e.pop("days", None)
    elif re.search(r"\bthis month\b|month to date|\bmtd\b", ql):
        e["start"], e["end"] = t.replace(day=1).isoformat(), t.isoformat()
        e.pop("days", None)
    e["platform"] = next((PLATFORMS[w] for w in words if w in PLATFORMS), None)
    e["dimension"] = next((DIMS[w] for w in words if w in DIMS), None)
    e["metric"] = next((v for k, v in METRICS.items() if k in ql), None)
    fams = [r["family"] for r in db.q("SELECT DISTINCT family FROM products")]
    e["family"] = next((f for f in fams if f in words and f != "addon"), None)
    e["sku"] = next((r["sku"] for r in db.q("SELECT sku FROM products") if r["sku"].lower() in ql), None)
    e["group_by"] = "variant" if {"size", "sizes"} & set(words) and not ({"product", "products", "sku", "skus"} & set(words)) else \
        "family" if {"product", "products", "family"} & set(words) and not {"sku", "skus", "size", "sizes"} & set(words) else "sku"
    pages = {"bundle": "/pages/bundle", "home": "/", "homepage": "/", "unicorn": "/products/unicorn-paint-kit", "dino": "/products/dino-paint-kit"}
    e["page"] = next((p for k, p in pages.items() if k in words), None)
    brand = next((b for b in db.q("SELECT id, name FROM brands") if b["name"].lower() in ql), None)
    e["brand"], e["brand_id"] = (brand["name"], brand["id"]) if brand else (None, None)
    ad = next((a for a in db.q("SELECT id, name FROM ads") if a["name"].lower() in ql), None)
    m = re.search(r"\bad\s*#?\s*(\d+)\b", ql)
    e["ad_id"], e["ad_name"] = (ad["id"], ad["name"]) if ad else (int(m.group(1)), None) if m else (None, None)
    m = re.search(r"[\"“']([^\"”']{3,60})[\"”']", question)
    e["query"] = m.group(1) if m else None
    for dim, col in (("hook", "hook"), ("format", "format"), ("angle", "angle"), ("offer", "offer")):
        vals = [r[col] for r in db.q(f"SELECT DISTINCT {col} FROM comp_ads")]
        e["v_" + dim] = next((v for v in vals if v.replace("_", " ") in ql or v in ql), None)
    e["v_format"] = e["v_format"] or next((OWN_FORMATS[w] for w in words if w in OWN_FORMATS), None)
    if e["v_format"] and e["dimension"] == "format":
        e["dimension"] = None  # "which static images work" names a format to look inside, not a comparison of formats
    e["ql"] = ql
    return e


def _args(tool, e):
    """Fill a tool's parameters from what the question named. Unnamed parameters keep the tool's defaults."""
    p, a, name = tool["parameters"], {}, tool["name"]
    if "start" in p and e.get("start"):
        a["start"], a["end"] = e["start"], e["end"]
        if "compare_start" in p and e.get("compare_start"):
            a["compare_start"], a["compare_end"] = e["compare_start"], e["compare_end"]
    elif "start" in p and e.get("days"):
        from datetime import timedelta
        a["start"] = (today() - timedelta(days=e["days"] - 1)).isoformat()
    if "days" in p and e.get("days"):
        a["days"] = e["days"]
    if "platform" in p and e["platform"]:
        a["platform"] = e["platform"]
    if "dimension" in p:
        a["dimension"] = e["dimension"] or ("family" if e["family"] else "hook")
    if name.startswith("motion.") or name == "marketer.where_to_invest":
        if "format" in p and e["v_format"]:
            a["format"] = e["v_format"]
        if "family" in p and e["family"]:
            a["family"] = e["family"]
        if "offer" in p and e["v_offer"] and e["dimension"] != "offer":
            a["offer"] = e["v_offer"]
    if name == "motion.top_performing":
        if e["v_format"] and not e["metric"]:
            a["metric"] = "store_roas"
        if re.search(r"wast|losing|lose money|\bkill\b|\bstop|\bcut|worst|burning", e["ql"]):
            a["metric"], a["ascending"] = "contribution", True
        if e["dimension"]:
            a["group_by"] = e["dimension"]
            a["metric"] = a.get("metric") or e["metric"] or "store_roas"
        a["metric"] = a.get("metric") or e["metric"] or ("contribution" if {"worst", "losing", "lose"} & set(e["words"]) else "store_roas" if {"best", "winning", "top"} & set(e["words"]) else "spend")
    if name == "finaloop.sku_margins":
        a["group_by"] = e["group_by"]
        if e["sku"]:
            a["group_by"], a["key"] = "sku", e["sku"]
        elif e["family"] and re.search(r"how (is|are|did|does)|\b(the|our|my) " + e["family"], e["ql"]):
            a["group_by"], a["key"] = "family", e["family"]
    if name == "marketer.incrementality":
        m = re.search(r"retarget\w*|remarket\w*|prospecting|pmax|brand search|search|spark", e["ql"])
        if m:
            a["campaign"] = {"remarket": "retarget"}.get(m.group(0)[:8], m.group(0)[:8].strip())
    if name == "finaloop.pnl":
        a["by"] = "channel" if {"channel", "channels", "amazon", "shopify"} & set(e["words"]) else "month"
        if e["why"]:  # a "why" needs months side by side, so look at the full quarter
            a.pop("start", None)
            a["by"] = "month"
    if name == "finaloop.transactions":
        a["needs_review"] = True
    if "page" in p and e["page"]:
        a["page"] = e["page"]
    if "utm_content" in p and e["ad_name"]:
        a["utm_content"] = e["ad_name"]
    if "ad_id" in p and e["ad_id"]:
        a["ad_id"] = e["ad_id"]
    if "brand_id" in p and e["brand_id"]:
        a["brand_id"] = e["brand_id"]
    if name == "foreplay.discovery":
        for k in ("hook", "format", "angle", "offer"):
            if e["v_" + k]:
                a[k] = e["v_" + k]
        if e["brand"]:
            a["brand"] = e["brand"]
        if e["query"]:
            a["query"] = e["query"]
        if {"live", "active", "running"} & set(e["words"]):
            a["active_only"] = True
    if name in ("cuttable.generate", "foreplay.brief_create") and e["family"]:
        a["family"] = e["family"]
    if name == "marketer.suggestions" and e["action"] and "queue" in e["words"]:
        a["queue"] = True
    return a


def rank(question, e):
    """Score every tool the agent may call against the expanded question (rarer words count more)."""
    tools = manifest(agent=True)
    docs = {t["name"]: (_tokens(t["name"].replace(".", " ")), _tokens(t["description"])) for t in tools}
    df = {}
    for name_t, desc_t in docs.values():
        for w in set(name_t + desc_t):
            df[w] = df.get(w, 0) + 1
    idf = lambda w: math.log(1 + len(tools) / df[w]) if w in df else 0
    q = {}
    for w in e["words"]:
        if w in STOP:
            continue
        q[_stem(w)] = q.get(_stem(w), 0) + 1.0
        for s in _tokens(SYNONYMS.get(w, "")):
            q[s] = q.get(s, 0) + 0.8
    out = []
    for t in tools:
        if t["writes"] and not e["action"] and t["name"] != "marketer.suggestions":
            continue
        name_t, desc_t = docs[t["name"]]
        score = sum(wt * idf(w) * (2.2 if w in name_t else 1.0 if w in desc_t else 0) for w, wt in q.items())
        if t["writes"] and e["action"]:
            score *= 1.3
        if t["app"] == "cuttable" and not re.search(PRODUCTION, e["ql"]):
            score *= 0.25  # production tools only answer production questions
        # a tool that cannot apply something the question named is a weaker answer
        if e["platform"] and "platform" not in t["parameters"]:
            score *= 0.6
        if e["v_format"] and "format" not in t["parameters"]:
            score *= 0.6
        if t["name"] == "finaloop.sku_margins" and (e["sku"] or (e["family"] and re.search(r"\bhow\b|doing|perform|\bdo\b|\bdid\b|sell", e["ql"]))):
            score += 14
        for rx, boosts in PHRASES:
            if t["name"] in boosts and re.search(rx, e["ql"]):
                score += boosts[t["name"]]
        if score > 0:
            out.append((round(score, 2), t))
    out.sort(key=lambda x: -x[0])
    return out


def _fmt(k, v):
    if v is None:
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if k in MONEY:
            return f"{'-' if v < 0 else ''}${abs(v):,.0f}"
        if k in PCT:
            return f"{v:+}%" if k in ("change_pct", "vs_account_pct", "over_claim_pct") else f"{v}%"
        if "roas" in k:
            return f"{v:.2f}x"
        return f"{v:,.0f}" if abs(v) >= 100 or float(v).is_integer() else f"{v:,.2f}"
    return str(v).replace("_", " ")


def _rows(result, e, n=3):
    """The few rows of a result that bear on the question, each as 'label: field value, ...'."""
    worse = re.search(r"deteriorat|\bworse|declin|worsen|falling|dropping|slipping|going down", e["ql"])
    waste = re.search(r"wast|losing|lose money|\bkill\b|stop|\bcut|pull back|burning|worst", e["ql"])
    keys = (("deteriorating",) if worse else ()) + (("pull_back",) if waste else ()) + LISTS
    rows = next((result[k] for k in keys if isinstance(result.get(k), list) and result[k] and isinstance(result[k][0], dict)), None)
    if rows and "level" in rows[0] and {"ad", "ads", "creative", "creatives"} & set(e["words"]):
        rows = [r for r in rows if r["level"] == "ad" or r["level"].startswith("creative")] or rows
        n = 5
    if not rows:
        return []
    named = [r for r in rows if any(str(r.get(k, "")).lower() in " ".join(e["words"]) and r.get(k) for k in ("group", "key", "sku", "value", "source", "channel", "where"))]
    fam = [r for r in rows if e["family"] and e["family"] in str(r.get("key") or r.get("name") or r.get("family") or "").lower()]
    pick = (named or fam or rows)[:n]
    lines = []
    for r in pick:
        if "data" in r and isinstance(r["data"], dict):
            r = {**r["data"], **{k: v for k, v in r.items() if k != "data"}}
        if "verdict" in r and "platform" in r:
            r = dict(r, platform_label=r["platform"])
        label = next((r[k] for k in LABELS if r.get(k) not in (None, "")), None)
        label_key = next((k for k in LABELS if r.get(k) not in (None, "")), None)
        if r.get("why") and "level" in r:
            lines.append(f"{r['level']} '{_fmt('label', label)}': {r['why']}")
            continue
        want = ([e["metric"]] if e.get("metric") else []) + list(NUMS)
        parts = []
        for k in want:
            if k in r and k != label_key and r[k] not in (None, "") and len(parts) < 4 and not isinstance(r[k], (dict, list)):
                parts.append(f"{k.replace('_', ' ')} {_fmt(k, r[k])}")
        lines.append(f"{_fmt('label', label)}" + (": " + ", ".join(dict.fromkeys(parts)) if parts else ""))
    return lines


def plan(question, e):
    for rx, why in UNSUPPORTED:
        if re.search(rx, e["ql"]):
            e["unsupported"] = why
            return []
    ranked = rank(question, e)
    if not ranked or ranked[0][0] < 3.0:
        return []
    if re.search(MEASUREMENT, e["ql"]):
        ranked = [(s, t) for s, t in ranked if t["name"] not in ("marketer.suggestions", "marketer.where_to_invest")]
    if not ranked or ranked[0][0] < 6.0:  # too weak a match to answer from: say so instead of guessing
        return []
    top = ranked[0][0]
    picks = [t for s, t in ranked[:6] if s >= top * 0.7][:3]
    if e["page"] and picks[0]["app"] == "signal":
        picks = [t for t in picks if t["app"] == "signal"]
    if e["action"]:
        writes = [t for t in picks if t["writes"]]
        picks = writes[:1] or picks
    return [(t["name"], _args(t, e)) for t in picks]


def followups(done, e):
    """Read what came back and decide on one more round of calls, the way a model would."""
    more, have = [], {n for n, _, _ in done}
    measurement = bool(re.search(MEASUREMENT, e["ql"]))
    tools = {t["name"]: t for t in manifest(agent=True)}
    for name, _, res in done:
        for kind in ("why", "do"):
            nxt = FOLLOW[kind].get(name)
            if measurement and nxt in ("marketer.suggestions", "marketer.where_to_invest"):
                continue
            if e[kind] and nxt and nxt not in have and nxt in tools:
                more.append((nxt, _args(tools[nxt], e)))
                have.add(nxt)
        if name in ("motion.top_performing", "motion.launch_analysis") and e["why"] and "motion.creative_detail" not in have:
            rows = res.get("rows") or []
            if rows and rows[0].get("id"):
                more.append(("motion.creative_detail", {"ad_id": rows[0]["id"]}))
                have.add("motion.creative_detail")
    return more[:2]


def _drivers(pnl):
    """Which cost lines moved, as a share of net revenue, between the last two months of a monthly P&L."""
    cols = list(pnl.get("columns", {}))
    if pnl.get("by") != "month" or len(cols) < 2:
        return []
    a, b = pnl["columns"][cols[-2]], pnl["columns"][cols[-1]]
    if not a["net_revenue"] or not b["net_revenue"]:
        return []
    moves = []
    for k in ("discounts", "refunds", "cogs", "fulfilment", "merchant_fees", "ad_spend", "operating_expenses_total"):
        pa, pb = -100 * a[k] / a["net_revenue"], -100 * b[k] / b["net_revenue"]
        moves.append((pb - pa, f"{k.replace('_', ' ')}: {pa:.1f}% of net revenue in {cols[-2]}, {pb:.1f}% in {cols[-1]} ({pb - pa:+.1f} pts)"))
    moves.sort(key=lambda m: -abs(m[0]))
    head = (f"Contribution margin went from {a['contribution_margin_pct']}% in {cols[-2]} to {b['contribution_margin_pct']}% in {cols[-1]}; "
            f"operating margin from {a['operating_margin_pct']}% to {b['operating_margin_pct']}%. Biggest movers:")
    return [head] + [m[1] for m in moves[:3]]


def compose(question, e, done):
    if not done and e.get("unsupported"):
        return "I can't answer that, so I won't guess. " + e["unsupported"]
    if not done:
        apps = sorted({t["app"] for t in manifest(agent=True)})
        return ("I can't answer that from the data I have, so I won't guess.  I can answer about: creatives and tags, margins and "
                "stock, the P&L and cash, attribution and budgets, competitors and briefs, ad production, and what "
                f"visitors do on the store ({', '.join(apps)}). Try naming one of those.")
    ok = [(n, a, r) for n, a, r in done if "error" not in r]
    if not ok:
        return "The tools I chose returned errors, so I have no figures to give. The steps are listed below."
    params = {t["name"]: t["parameters"] for t in manifest(agent=True)}
    wide = lambda n: " (all platforms)" if e["platform"] and "platform" not in params.get(n, {}) else ""
    first = ok[0]
    used_page = any(n.startswith("signal.") for n, _, _ in ok)
    scope = [e["platform"], e["family"], e["sku"], e["brand"], e["page"] if used_page else None]
    scope = ", ".join(s for s in scope if s)
    unknown = next((r["unknown"] for _, _, r in ok if r.get("unknown") and r["unknown"].startswith(("Unknown", "No ", "Fewer"))), None)
    if e["why"] and first[0] == "finaloop.pnl":  # the P&L was widened to the quarter to compare months
        out = [f"Over {first[2]['window'][0]} to {first[2]['window'][1]}: " + first[2]["headline"]]
    else:
        out = [first[2].get("headline", "Done.") + (f"\n(Scope: {scope}.)" if scope else "")]
    if e["why"]:
        for name, _, res in ok:
            d = _drivers(res) if name == "finaloop.pnl" else []
            if d:
                out += ["", d[0]] + [f"    · {x}" for x in d[1:]]
    if unknown and not out[0].startswith(unknown[:40]):
        out = [unknown, ""] + out
    win = lambda r: (f" [{r['window'][0]} to {r['window'][1]}" + (f", compared with {r['previous_window'][0]} to {r['previous_window'][1]}" if r.get("previous_window") else "") + "]") if r.get("window") else ""
    out += ["", "Evidence:"]
    for name, args, res in ok:
        rows = _rows(res, e)
        if name != first[0]:
            out.append(f"- {res.get('headline')}{wide(name)}  [{name}{win(res)}]")
        elif not rows:
            continue
        else:
            out.append(f"- From {name}{win(res)}:")
        out += [f"    · {ln}" for ln in rows]
    if out[-1] == "Evidence:":
        out = out[:-2]
    step = None
    for name, _, res in ok:
        if name == "marketer.suggestions" and res.get("rows"):
            s = res["rows"][0]
            step = f"{s['title']}. {s['why']}." + (" It is in the approvals queue." if res.get("queued") else " It is prepared, not applied; it needs your approval.")
        elif name == "motion.what_to_make_next" and res.get("make_more") and not step:
            m = res["make_more"][0]
            step = f"Brief more ads with {m['dimension']} '{m['value']}' (store ROAS {m['store_roas']}, {m['vs_account_pct']:+}% vs account{', across all platforms' if e['platform'] else ''})."
        elif name == "cuttable.plan" and not step:
            step = res.get("headline")
        elif name == "finaloop.inventory" and not step:
            bad = [r for r in res["rows"] if r["status"] in ("reorder now", "stockout before next delivery")]
            if bad:
                step = f"Reorder {bad[0]['sku']} ({bad[0]['days_of_cover']:.0f} days of cover) before pushing more spend to it."
        elif name in ("cuttable.generate", "foreplay.brief_create", "cuttable.prepare_publish") and not step:
            step = "Review what was prepared; nothing goes out until you approve it."
    advice = next((r["advice"] for _, _, r in ok if r.get("advice")), None)
    if advice:
        step = advice
    caveat = next((r["unknown"] for _, _, r in ok if r.get("unknown") and r["unknown"] != unknown), None)
    if caveat:
        out += ["", "Limit: " + caveat]
    basis = next((r["attribution_basis"] for _, _, r in ok if r.get("attribution_basis")), None)
    if basis:
        out += ["", "Limit: " + basis]
    if step:
        out += ["", "Next step: " + step]
    if not basis and any("roas" in (r.get("headline") or "").lower() for _, _, r in ok):
        out += ["", "Store ROAS counts only orders the store saw with the ad's tag; platforms claim more."]
    return "\n".join(out)
