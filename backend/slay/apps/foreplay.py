"""Ad research (reference app: Foreplay).

Discovery (search an ad library), Spyder (track competitor brands), Swipe File with boards, tags, ratings and share
links, transcripts, Lens (our themes against the field) and Briefs built from saved ads.

The library here is an invented set of competitor ads. A live build needs an approved ad-library source.
"""
import json
import secrets
from datetime import date, timedelta

from .. import db, metrics
from ..registry import tool, window, pct, today

J = "SELECT c.*, b.name brand FROM comp_ads c JOIN brands b ON b.id=c.brand_id"


def _days(r):
    r["days_running"] = (date.fromisoformat(r["last_seen"]) - date.fromisoformat(r["first_seen"])).days + 1
    return r


@tool("foreplay.discovery", "Search the ad library. Free-text query over headline, body and transcript, with "
      "filters: brand, platform, format, hook, angle, offer, emotion, active_only, min_days_running. Sort by "
      "longest_running or newest.",
      {"query": {"type": "string"}, "brand": {"type": "string"}, "platform": {"type": "string"},
       "format": {"type": "string"}, "hook": {"type": "string"}, "angle": {"type": "string"},
       "offer": {"type": "string"}, "emotion": {"type": "string"}, "active_only": {"type": "boolean"},
       "min_days_running": {"type": "integer"}, "sort": {"type": "string"}, "limit": {"type": "integer"}})
def discovery(query=None, brand=None, platform=None, format=None, hook=None, angle=None, offer=None, emotion=None,
              active_only=False, min_days_running=0, sort="longest_running", limit=48):
    sql, p = J + " WHERE 1=1", []
    for col, val in (("b.name", brand), ("c.platform", platform), ("c.format", format), ("c.hook", hook),
                     ("c.angle", angle), ("c.offer", offer), ("c.emotion", emotion)):
        if val:
            sql += f" AND {col}=?"
            p.append(val)
    if active_only:
        sql += " AND c.active=1"
    if query:
        sql += " AND (c.headline LIKE ? OR c.body LIKE ? OR c.transcript LIKE ?)"
        p += [f"%{query}%"] * 3
    rows = [_days(r) for r in db.q(sql, p)]
    rows = [r for r in rows if r["days_running"] >= int(min_days_running or 0)]
    rows.sort(key=(lambda r: r["first_seen"]) if sort == "newest" else (lambda r: r["days_running"]), reverse=True)
    saved = {r["comp_ad_id"] for r in db.q("SELECT comp_ad_id FROM swipes")}
    for r in rows:
        r["saved"] = r["id"] in saved
    facets = {k: sorted({r[k] for r in db.q(f"SELECT DISTINCT {k} FROM comp_ads")}) for k in
              ("platform", "format", "hook", "angle", "offer", "emotion")}
    facets["brand"] = [b["name"] for b in db.q("SELECT name FROM brands ORDER BY name")]
    return {"total": len(rows), "rows": rows[:limit], "facets": facets,
            "headline": f"{len(rows)} ads match" + (f"; longest-running is {rows[0]['brand']} "
                        f"'{rows[0]['headline']}' at {rows[0]['days_running']} days" if rows else "")}


@tool("foreplay.spyder_brands", "Tracked competitor brands with live ad counts, launches in the last 14 days and "
      "each brand's format mix.")
def spyder_brands():
    since = (today() - timedelta(days=13)).isoformat()
    rows = db.q("""SELECT b.id, b.name, b.niche, b.tracked, COUNT(c.id) ads, SUM(c.active) active_ads,
                   SUM(CASE WHEN c.first_seen>=? THEN 1 ELSE 0 END) launched_14d,
                   ROUND(100.0*SUM(CASE WHEN c.format LIKE '%video' THEN 1 ELSE 0 END)/COUNT(c.id),0) video_pct
                   FROM brands b LEFT JOIN comp_ads c ON c.brand_id=b.id GROUP BY b.id ORDER BY b.tracked DESC, active_ads DESC""", (since,))
    t = [r for r in rows if r["tracked"]]
    top = max(t, key=lambda r: r["launched_14d"]) if t else None
    return {"rows": rows, "headline": f"Tracking {len(t)} brands; {top['name']} launched the most in 14 days "
            f"({top['launched_14d']} new ads)" if top else "No brands tracked"}


@tool("foreplay.spyder_track", "Start or stop tracking a competitor brand.",
      {"brand_id": {"type": "integer"}, "tracked": {"type": "boolean"}}, writes=True)
def spyder_track(brand_id, tracked=True):
    db.x("UPDATE brands SET tracked=? WHERE id=?", (int(bool(tracked)), brand_id))
    return {"ok": True, "headline": f"Brand {brand_id} {'tracked' if tracked else 'untracked'}"}


@tool("foreplay.spyder", "One competitor in depth: launch timeline by week, longest-running ads (their likely "
      "winners), current creative tests, top hooks, format and offer mix, and landing pages.",
      {"brand_id": {"type": "integer"}})
def spyder(brand_id=1):
    b = db.one("SELECT * FROM brands WHERE id=?", (brand_id,))
    ads = [_days(r) for r in db.q(J + " WHERE c.brand_id=?", (brand_id,))]
    if not b or not ads:
        return {"headline": "Brand not found"}
    t = today()
    weeks = {}
    for a in ads:
        w = (t - date.fromisoformat(a["first_seen"])).days // 7
        if w < 12:
            weeks[w] = weeks.get(w, 0) + 1
    timeline = [{"weeks_ago": w, "launched": weeks.get(w, 0)} for w in range(11, -1, -1)]

    def mix(k, src=None):
        src = src if src is not None else [a for a in ads if a["active"]]
        out = {}
        for a in src:
            out[a[k]] = out.get(a[k], 0) + 1
        return sorted(({"value": v, "ads": n, "share": pct(n, len(src))} for v, n in out.items()), key=lambda r: -r["ads"])
    live = [a for a in ads if a["active"]]
    winners = sorted(live, key=lambda a: -a["days_running"])[:8]
    tests = [a for a in live if a["days_running"] <= 10]
    hooks = mix("hook", [a for a in live if a["days_running"] >= 30])
    return {"brand": b, "active_ads": len(live), "timeline": timeline, "longest_running": winners,
            "new_tests": tests, "top_hooks": hooks, "format_mix": mix("format"), "offer_mix": mix("offer"),
            "landing_pages": mix("landing"),
            "headline": f"{b['name']}: {len(live)} live ads, {len(tests)} launched in the last 10 days; their "
                        f"long-runners lean on {hooks[0]['value'] if hooks else 'n/a'} hooks and "
                        f"{mix('format')[0]['value']} format"}


@tool("foreplay.swipe_save", "Save an ad to the swipe file: a library ad (comp_ad_id) or one of our own "
      "(own_ad_id), optionally onto a board with tags, a 1-5 rating and notes.",
      {"comp_ad_id": {"type": "integer"}, "own_ad_id": {"type": "integer"}, "board_id": {"type": "integer"},
       "tags": {"type": "string"}, "rating": {"type": "integer"}, "notes": {"type": "string"}}, writes=True)
def swipe_save(comp_ad_id=None, own_ad_id=None, board_id=None, tags="", rating=None, notes=""):
    if not comp_ad_id and not own_ad_id:
        return {"ok": False, "headline": "Nothing to save"}
    ex = db.one("SELECT id FROM swipes WHERE comp_ad_id IS ? AND own_ad_id IS ?", (comp_ad_id, own_ad_id))
    if ex:
        db.x("UPDATE swipes SET board_id=COALESCE(?,board_id), tags=?, rating=COALESCE(?,rating), notes=? WHERE id=?",
             (board_id, tags, rating, notes, ex["id"]))
        return {"ok": True, "id": ex["id"], "headline": "Swipe updated"}
    sid = db.x("INSERT INTO swipes(comp_ad_id,own_ad_id,board_id,tags,rating,notes,saved_at) VALUES(?,?,?,?,?,?,?)",
               (comp_ad_id, own_ad_id, board_id, tags, rating, notes, today().isoformat()))
    return {"ok": True, "id": sid, "headline": "Saved to swipe file"}


@tool("foreplay.swipe_remove", "Remove a saved ad from the swipe file.", {"swipe_id": {"type": "integer"}}, writes=True)
def swipe_remove(swipe_id):
    db.x("DELETE FROM swipes WHERE id=?", (swipe_id,))
    return {"ok": True, "headline": "Removed"}


def _swipes(board_id=None, tag=None):
    rows = db.q("""SELECT s.id swipe_id, s.board_id, s.tags, s.rating, s.notes, s.saved_at, s.own_ad_id,
        c.id comp_ad_id, COALESCE(b.name,'Doodle Den (ours)') brand, COALESCE(c.platform,a.platform) platform,
        COALESCE(c.format,a.format) format, COALESCE(c.hook,a.hook) hook, COALESCE(c.angle,a.angle) angle,
        COALESCE(c.offer,a.offer) offer, COALESCE(c.headline,a.headline) headline, COALESCE(c.body,a.body) body,
        c.transcript, COALESCE(c.color,a.color) color, c.first_seen, c.last_seen
        FROM swipes s LEFT JOIN comp_ads c ON c.id=s.comp_ad_id LEFT JOIN brands b ON b.id=c.brand_id
        LEFT JOIN ads a ON a.id=s.own_ad_id WHERE (? IS NULL OR s.board_id=?) ORDER BY s.id DESC""", (board_id, board_id))
    return [r for r in rows if not tag or tag in (r["tags"] or "").split(",")]


@tool("foreplay.swipe_file", "The swipe file: saved ads with tags, ratings and notes, filtered by board or tag, "
      "plus the list of boards.", {"board_id": {"type": "integer"}, "tag": {"type": "string"}})
def swipe_file(board_id=None, tag=None):
    rows = _swipes(board_id, tag)
    boards = db.q("SELECT b.*, (SELECT COUNT(*) FROM swipes s WHERE s.board_id=b.id) ads FROM boards b")
    tags = sorted({t for r in db.q("SELECT tags FROM swipes") for t in (r["tags"] or "").split(",") if t})
    return {"rows": rows, "boards": boards, "tags": tags,
            "headline": f"{len(rows)} saved ads across {len(boards)} boards"}


@tool("foreplay.board_create", "Create a swipe-file board.", {"name": {"type": "string"}}, writes=True)
def board_create(name="New board"):
    return {"id": db.x("INSERT INTO boards(name) VALUES(?)", (name,)), "headline": f"Board '{name}' created"}


@tool("foreplay.board_share", "Create (or return) a view-only share link for a board.",
      {"board_id": {"type": "integer"}}, writes=True)
def board_share(board_id):
    b = db.one("SELECT * FROM boards WHERE id=?", (board_id,))
    if not b:
        return {"headline": "Board not found"}
    token = b["share_token"] or secrets.token_urlsafe(12)
    db.x("UPDATE boards SET share_token=? WHERE id=?", (token, board_id))
    return {"token": token, "url": f"/share/board/{token}", "headline": f"Board '{b['name']}' shared view-only"}


@tool("foreplay.lens", "Lens: our creative mix against the field. For hook, format, angle and offer it compares the "
      "share of our spend with the share of competitors' long-running ads, with our store ROAS beside it, and "
      "names the themes the field leans on that we barely run.", dates=True)
def lens(start=None, end=None):
    s, e = window(start, end, 45)
    ours = [a for a in metrics.ads_perf(s, e) if a["platform"] != "google"]
    field = [_days(r) for r in db.q(J + " WHERE c.active=1")]
    field = [r for r in field if r["days_running"] >= 30]
    out, gaps = {}, []
    for dim in ("hook", "format", "angle", "offer"):
        g = {r["group"]: r for r in metrics.group(ours, dim)}
        tot = sum(r["spend"] for r in g.values()) or 1
        vals = sorted({r[dim] for r in field} | set(g))
        rows = []
        for v in vals:
            f_share = pct(sum(1 for r in field if r[dim] == v), len(field)) or 0
            o_share = pct(g[v]["spend"], tot) if v in g else 0
            row = {"value": v, "our_spend_share": o_share, "field_share": f_share, "gap": round(f_share - o_share, 1),
                   "our_store_roas": g[v]["store_roas"] if v in g else None}
            rows.append(row)
            if row["gap"] >= 8:
                gaps.append(f"{dim}={v} (field {f_share}%, us {o_share}%)")
        out[dim] = sorted(rows, key=lambda r: -r["gap"])
    return {"window": [s, e], "field_ads": len(field), "dimensions": out, "gaps": gaps,
            "headline": f"Against {len(field)} long-running competitor ads, we under-index on: "
                        + (", ".join(gaps[:4]) or "nothing notable")}


@tool("foreplay.brief_create", "Build a creative brief from saved swipes (swipe_ids, comma separated) and our own "
      "winning patterns: objective, audience, angle, hook options, script beats, storyboard, do and don't, "
      "deliverables.", {"title": {"type": "string"}, "swipe_ids": {"type": "string"}, "family": {"type": "string"},
                        "objective": {"type": "string"}}, writes=True)
def brief_create(title=None, swipe_ids="", family="dino", objective="New customer sales"):
    from . import motion
    ids = [int(i) for i in str(swipe_ids).split(",") if i.strip().isdigit()]
    refs = [r for r in _swipes() if r["swipe_id"] in ids] or _swipes()[:3]
    nxt = motion.what_to_make_next()
    pick = lambda dim, d: next((m["value"] for m in nxt["make_more"] if m["dimension"] == dim), d)
    hook, fmt, angle = pick("hook", refs[0]["hook"] if refs else "testimonial"), pick("format", "ugc_video"), pick("angle", "screen_free")
    kit = db.kv_get("brand_kit")
    from ..seed import HOOK_LINES, ANGLE_LINES
    data = {
        "objective": objective, "product_family": family, "format": fmt, "angle": angle,
        "audience": "Parents of children aged 4 to 10 who want screen-free time at home",
        "why_this": [f"{m['dimension']}={m['value']}: store ROAS {m['store_roas']} ({m['vs_account_pct']:+}% vs account)"
                     for m in nxt["make_more"][:4]],
        "hook_options": [HOOK_LINES[hook]] + [r["headline"] for r in refs[:2]],
        "script": [{"beat": "Hook (0-3s)", "say": HOOK_LINES[hook], "show": "Child mid-activity, tablet face down"},
                   {"beat": "Problem (3-8s)", "say": "Parent names the daily struggle in one line", "show": "Real home, natural light"},
                   {"beat": "Product (8-18s)", "say": ANGLE_LINES[angle], "show": "Unbox, open paints, first brush stroke"},
                   {"beat": "Proof (18-24s)", "say": "One specific result: time spent, what they made", "show": "Finished painting held up"},
                   {"beat": "Offer and CTA (24-30s)", "say": kit["cta"], "show": "Kit and price on screen"}],
        "references": [{"swipe_id": r["swipe_id"], "brand": r["brand"], "headline": r["headline"], "format": r["format"],
                        "hook": r["hook"]} for r in refs],
        "must_say": kit["must_say"], "never_say": kit["never_say"],
        "deliverables": ["1 x 9:16 video, 20-30s", "1 x 4:5 cut", "3 hook variants", "Raw footage"],
        "avoid": [f"{m['dimension']}={m['value']}" for m in nxt["stop"][:3]]}
    title = title or f"{family.title()} | {fmt} | {hook}"
    bid = db.x("INSERT INTO briefs(title,status,data,created) VALUES(?,?,?,?)",
               (title, "draft", json.dumps(data), today().isoformat()))
    return {"id": bid, "title": title, "brief": data, "headline": f"Brief '{title}' drafted from {len(refs)} references"}


@tool("foreplay.briefs", "List briefs with status, or one brief in full with brief_id.", {"brief_id": {"type": "integer"}})
def briefs(brief_id=None):
    rows = db.q("SELECT * FROM briefs WHERE (? IS NULL OR id=?) ORDER BY id DESC", (brief_id, brief_id))
    for r in rows:
        r["data"] = json.loads(r["data"])
    return {"rows": rows, "headline": f"{len(rows)} briefs"}


EDITABLE = ("objective", "audience", "product_family", "format", "angle", "hook_options", "script", "must_say", "never_say", "deliverables")


@tool("foreplay.brief_update", "Edit a brief: change its status (draft, in_production, in_review, done), create its "
      "view-only share link, rename it, or change its content with 'changes', a JSON object holding any of objective, "
      "audience, product_family, format, angle, hook_options (list of hook lines), script (list of {beat, say, show}), "
      "must_say, never_say, deliverables.", {"brief_id": {"type": "integer"}, "status": {"type": "string"},
                                              "share": {"type": "boolean"}, "title": {"type": "string"}, "changes": {"type": "string"}}, writes=True)
def brief_update(brief_id, status=None, share=False, title=None, changes=None):
    b = db.one("SELECT * FROM briefs WHERE id=?", (brief_id,))
    if not b:
        return {"headline": "Brief not found"}
    data = json.loads(b["data"])
    if changes:
        ch = json.loads(changes) if isinstance(changes, str) else changes
        bad = [k for k in ch if k not in EDITABLE]
        if bad:
            return {"ok": False, "headline": "Cannot change: " + ", ".join(bad)}
        if "hook_options" in ch:
            ch["hook_options"] = [str(h).strip()[:200] for h in ch["hook_options"] if str(h).strip()]
        data.update(ch)
    token = b["share_token"] or (secrets.token_urlsafe(12) if share else None)
    db.x("UPDATE briefs SET status=COALESCE(?,status), share_token=?, title=COALESCE(?,title), data=? WHERE id=?",
         (status, token, title, json.dumps(data), brief_id))
    return {"ok": True, "brief": data, "url": f"/share/brief/{token}" if token else None, "headline": "Brief updated"}
