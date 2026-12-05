"""Signal: the Shopify pixel and heat maps.

Two scripts feed one collector. The Shopify custom pixel (Customer events) reports page views, add to cart,
checkout and purchase with the ad's UTM tags. The theme script reports clicks and scroll depth, which Shopify's
pixel sandbox cannot see. Heat maps, the funnel and per-ad landing behaviour are built from those events.

Privacy by design: no IP address, user agent, cookie or typed text is stored; the session id is random and lives
only in sessionStorage; Do Not Track is honoured.
"""
import secrets
from datetime import datetime, timezone

from .. import db
from ..registry import tool, window, pct, div, today
from ..seed import PAGES

TYPES = {"page_view", "scroll", "click", "add_to_cart", "checkout_started", "purchase"}


def collect(ev, site_key):
    """Store one event from the storefront. Returns False when the key or the event is not acceptable."""
    if site_key != site_key_value() or ev.get("type") not in TYPES:
        return False
    now = datetime.now(timezone.utc)
    num = lambda k: float(ev[k]) if isinstance(ev.get(k), (int, float)) else None
    txt = lambda k, n=200: str(ev[k])[:n] if ev.get(k) else None
    db.x("INSERT INTO signal_events(ts,date,session,type,page,x,y,depth,element,utm_campaign,utm_content,value) "
         "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
         (now.isoformat(timespec="seconds"), now.date().isoformat(), txt("session", 40), ev["type"],
          txt("page") or "/", num("x"), num("y"), num("depth"), txt("element", 80), txt("utm_campaign"),
          txt("utm_content"), num("value")))
    return True


def site_key_value():
    k = db.kv_get("signal_site_key")
    if not k:
        k = "sig_" + secrets.token_hex(8)
        db.kv_set("signal_site_key", k)
    return k


@tool("signal.install", "Install instructions and code for the Shopify pixel and the heat-map theme script, with "
      "this store's site key and collector address filled in.", {"collector_origin": {"type": "string"}})
def install(collector_origin="https://YOUR-SLAYSEASON-HOST"):
    key = site_key_value()
    return {"site_key": key, "collector": f"{collector_origin}/api/signal/collect",
            "steps": [
                {"title": "Shopify pixel (commerce events)", "where": "Shopify admin > Settings > Customer events > Add custom pixel",
                 "code_url": f"/pixel/shopify-custom-pixel.js?origin={collector_origin}",
                 "detail": "Paste the code, set permission to 'Not required' or match your consent banner, Save, Connect."},
                {"title": "Heat-map script (clicks and scroll)", "where": "Online Store > Themes > Edit code > theme.liquid, before </head>",
                 "code": f'<script async src="{collector_origin}/signal.js" data-key="{key}"></script>',
                 "detail": "Shopify pixels run in a sandbox that cannot see clicks on the page, so heat maps need this second tag."},
                {"title": "Tag every ad link", "where": "Meta, TikTok and Google ad URLs",
                 "code": "?utm_source={{site_source_name}}&utm_medium=paid&utm_campaign={{campaign.name}}&utm_content={{ad.name}}",
                 "detail": "utm_content must be the ad name so visits and orders join to creatives."}],
            "headline": "Two tags to install: the Shopify custom pixel and the theme script; then tag ad links with utm_content = ad name"}


@tool("signal.health", "Pixel health: events received per type in the last 1, 7 and 30 days, the last event time, "
      "the share of visits carrying an ad tag, and checks that would explain missing data.")
def health():
    t = today().isoformat()
    last = db.one("SELECT MAX(ts) ts FROM signal_events")["ts"]
    rows = db.q("""SELECT type, SUM(CASE WHEN julianday(?)-julianday(date)<1 THEN 1 ELSE 0 END) d1,
                   SUM(CASE WHEN julianday(?)-julianday(date)<7 THEN 1 ELSE 0 END) d7, COUNT(*) d30
                   FROM signal_events WHERE julianday(?)-julianday(date)<30 GROUP BY type""", (t, t, t))
    by = {r["type"]: r for r in rows}
    pv = by.get("page_view", {"d30": 0})["d30"]
    tagged = db.one("SELECT COUNT(*) n FROM signal_events WHERE type='page_view' AND utm_content IS NOT NULL AND julianday(?)-julianday(date)<30", (t,))["n"]
    checks = [{"check": "Page views arriving", "ok": pv > 0},
              {"check": "Clicks arriving (theme script installed)", "ok": by.get("click", {"d30": 0})["d30"] > 0},
              {"check": "Purchases arriving (Shopify pixel connected)", "ok": by.get("purchase", {"d30": 0})["d30"] > 0},
              {"check": "At least 30% of visits carry utm_content", "ok": pv > 0 and tagged / pv >= 0.3}]
    return {"last_event": last, "events": rows, "tagged_visit_pct": pct(tagged, pv), "checks": checks,
            "headline": f"{pv:,} page views in 30 days, {pct(tagged, pv)}% with an ad tag; "
                        f"{sum(1 for c in checks if c['ok'])} of {len(checks)} checks pass"}


def _where(page, utm_content, s, e):
    sql, p = "page=? AND date BETWEEN ? AND ?", [page, s, e]
    if utm_content:
        sql += " AND utm_content=?"
        p.append(utm_content)
    return sql, p


@tool("signal.pages", "Pages seen by the pixel with visits, median scroll depth, add-to-cart rate and purchase rate.", dates=True)
def pages(start=None, end=None):
    s, e = window(start, end)
    rows = db.q("""SELECT page, SUM(type='page_view') visits, SUM(type='add_to_cart') add_to_cart,
                   SUM(type='purchase') purchases, ROUND(AVG(CASE WHEN type='scroll' THEN depth END)*100,0) avg_scroll_pct,
                   SUM(CASE WHEN element='dead_click' THEN 1 ELSE 0 END) dead_clicks, SUM(type='click') clicks
                   FROM signal_events WHERE date BETWEEN ? AND ? GROUP BY page ORDER BY visits DESC""", (s, e))
    for r in rows:
        r["atc_rate"], r["purchase_rate"] = pct(r["add_to_cart"], r["visits"]), pct(r["purchases"], r["visits"])
        r["dead_click_pct"] = pct(r["dead_clicks"], r["clicks"])
    return {"window": [s, e], "rows": rows, "headline": f"{len(rows)} pages tracked; most visited is {rows[0]['page']} "
            f"({rows[0]['visits']:,} visits, {rows[0]['atc_rate']}% add to cart)" if rows else "No pixel data"}


@tool("signal.heatmap", "Heat map for one page: clicks binned on a grid (x across the page width, y down the page "
      "height), clicks per page element, the scroll-depth curve (share of visitors reaching each 10% of the page) "
      "and dead clicks. Filter to one ad's visitors with utm_content.",
      {"page": {"type": "string"}, "utm_content": {"type": "string"}, "cols": {"type": "integer"},
       "rows": {"type": "integer"}}, dates=True)
def heatmap(page="/products/dino-paint-kit", utm_content=None, cols=24, rows=60, start=None, end=None):
    s, e = window(start, end)
    w, p = _where(page, utm_content, s, e)
    visits = db.one(f"SELECT COUNT(*) n FROM signal_events WHERE type='page_view' AND {w}", p)["n"]
    grid = db.q(f"""SELECT MIN(CAST(x*{int(cols)} AS INT),{int(cols) - 1}) cx, MIN(CAST(y*{int(rows)} AS INT),{int(rows) - 1}) cy, COUNT(*) n
                    FROM signal_events WHERE type='click' AND x IS NOT NULL AND {w} GROUP BY 1,2""", p)
    els = db.q(f"SELECT element, COUNT(*) clicks FROM signal_events WHERE type='click' AND {w} GROUP BY element ORDER BY clicks DESC", p)
    total = sum(r["clicks"] for r in els) or 1
    for r in els:
        r["share"] = pct(r["clicks"], total)
    depths = [r["depth"] for r in db.q(f"SELECT depth FROM signal_events WHERE type='scroll' AND {w}", p)]
    scroll = [{"depth_pct": d, "reached_pct": pct(sum(1 for x in depths if x * 100 >= d), len(depths))} for d in range(10, 101, 10)]
    layout = [{"element": el[0], "x0": el[1], "y0": el[2], "x1": el[3], "y1": el[4]} for el in PAGES.get(page, [])]
    reach = {}
    for el in layout:
        reach[el["element"]] = pct(sum(1 for x in depths if x >= el["y0"]), len(depths))
    for r in els:
        r["visitors_reaching_pct"] = reach.get(r["element"])
    half = next((x["reached_pct"] for x in scroll if x["depth_pct"] == 50), None)
    top = els[0] if els else None
    return {"window": [s, e], "page": page, "utm_content": utm_content, "visits": visits, "cols": cols, "rows": rows,
            "grid": grid, "max_cell": max((g["n"] for g in grid), default=0), "elements": els, "scroll": scroll,
            "layout": layout,
            "headline": f"{page}: {visits:,} visits; most clicked is {top['element']} ({top['share']}% of clicks); "
                        f"{half}% of visitors reach halfway down" if top else f"{page}: no clicks recorded"}


@tool("signal.funnel", "Storefront funnel from the pixel: visits, add to cart, checkout started, purchase, with "
      "step rates. Optional page and utm_content filters.", {"page": {"type": "string"}, "utm_content": {"type": "string"}}, dates=True)
def funnel(page=None, utm_content=None, start=None, end=None):
    s, e = window(start, end)
    sql, p = "date BETWEEN ? AND ?", [s, e]
    if page:
        sql += " AND page=?"
        p.append(page)
    if utm_content:
        sql += " AND utm_content=?"
        p.append(utm_content)
    c = {r["type"]: r["n"] for r in db.q(f"SELECT type, COUNT(DISTINCT session) n FROM signal_events WHERE {sql} GROUP BY type", p)}
    steps, prev = [], None
    for k in ("page_view", "add_to_cart", "checkout_started", "purchase"):
        n = c.get(k, 0)
        steps.append({"step": k, "sessions": n, "of_previous_pct": pct(n, prev) if prev else None,
                      "of_visits_pct": pct(n, c.get("page_view", 0))})
        prev = n
    drop = min(steps[1:], key=lambda r: r["of_previous_pct"] or 100)
    return {"window": [s, e], "steps": steps,
            "headline": f"{steps[0]['sessions']:,} visits, {steps[-1]['of_visits_pct']}% purchase; the biggest drop "
                        f"is into {drop['step']} ({drop['of_previous_pct']}% continue)"}


@tool("signal.by_ad", "What each ad's visitors did after the click: visits, scroll depth, add-to-cart rate and "
      "purchase rate per ad, so an ad with a good click-through rate but a poor landing can be told apart.",
      {"limit": {"type": "integer"}}, dates=True)
def by_ad(limit=30, start=None, end=None):
    s, e = window(start, end)
    rows = db.q("""SELECT utm_content ad, MAX(page) page, SUM(type='page_view') visits, SUM(type='add_to_cart') add_to_cart,
                   SUM(type='purchase') purchases, ROUND(AVG(CASE WHEN type='scroll' THEN depth END)*100,0) avg_scroll_pct
                   FROM signal_events WHERE date BETWEEN ? AND ? AND utm_content IS NOT NULL
                   GROUP BY utm_content HAVING visits>=30 ORDER BY visits DESC LIMIT ?""", (s, e, limit))
    for r in rows:
        r["atc_rate"], r["purchase_rate"] = pct(r["add_to_cart"], r["visits"]), pct(r["purchases"], r["visits"])
    avg = div(sum(r["add_to_cart"] for r in rows) * 100, sum(r["visits"] for r in rows), 1) if rows else None
    weak = [r for r in rows if avg and (r["atc_rate"] or 0) < avg * 0.6]
    return {"window": [s, e], "rows": rows, "average_atc_rate": avg,
            "headline": f"{len(rows)} ads with enough visits; average add-to-cart {avg}%; {len(weak)} ads send "
                        f"visitors who rarely add to cart" if rows else "No tagged visits"}


@tool("signal.share_create", "Share the pixel: create a read-only link an agency or partner can open to see pixel "
      "health, heat maps and the funnel without an account.", {"label": {"type": "string"}}, writes=True, owner_only=True)
def share_create(label="Partner"):
    token = secrets.token_urlsafe(16)
    db.x("INSERT INTO pixel_shares(token,label,created) VALUES(?,?,?)", (token, label, today().isoformat()))
    return {"token": token, "url": f"/share/pixel/{token}", "headline": f"Pixel shared read-only with '{label}'"}


@tool("signal.shares", "List pixel share links and whether each is still live.")
def shares():
    rows = db.q("SELECT * FROM pixel_shares ORDER BY created DESC")
    return {"rows": rows, "headline": f"{sum(1 for r in rows if not r['revoked'])} live pixel share links"}


@tool("signal.share_revoke", "Revoke a pixel share link (owner only).", {"token": {"type": "string"}}, writes=True, owner_only=True)
def share_revoke(token):
    db.x("UPDATE pixel_shares SET revoked=1 WHERE token=?", (token,))
    return {"ok": True, "headline": "Share link revoked"}
