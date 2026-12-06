"""Ad production (reference app: Cuttable).

Brand kit, a plan of what to make from performance and stock, batches of ad concepts with variations for every
placement size, brand checks, swap one component, review and approval, publishing prepared for the owner, and
learnings fed back from results.

Copy and storyboards are composed here; pixels are not. Rendering finished images or video needs a generation
model or templates connected, which this stage does not have. Nothing is ever published by this code.
"""
import json
from itertools import product

from .. import db, metrics
from ..registry import tool, today, money
from ..seed import HOOK_LINES, ANGLE_LINES, OFFER_LINES

SIZES = [{"placement": "Feed", "ratio": "4:5", "px": "1080x1350"}, {"placement": "Stories and Reels", "ratio": "9:16", "px": "1080x1920"},
         {"placement": "Square", "ratio": "1:1", "px": "1080x1080"}, {"placement": "Landscape", "ratio": "1.91:1", "px": "1200x628"}]
TITLES = {"dino": "Dino Paint Kit", "unicorn": "Unicorn Paint Kit", "space": "Space Paint Kit",
          "ocean": "Ocean Paint Kit", "bundle": "Family Bundle"}


@tool("cuttable.brand_kit", "The brand kit every generated ad is checked against: voice, colours, font, phrases "
      "that must appear, phrases that must never appear, logo position, call to action.")
def brand_kit():
    k = db.kv_get("brand_kit")
    return {"brand_kit": k, "headline": f"Brand kit for {k['name']}: {len(k['must_say'])} required phrases, "
            f"{len(k['never_say'])} banned phrases"}


@tool("cuttable.brand_kit_update", "Replace fields of the brand kit (owner action). Pass a JSON object in 'changes'.",
      {"changes": {"type": "string"}}, writes=True, owner_only=True)
def brand_kit_update(changes="{}"):
    k = db.kv_get("brand_kit")
    k.update(json.loads(changes) if isinstance(changes, str) else changes)
    db.kv_set("brand_kit", k)
    return {"brand_kit": k, "headline": "Brand kit updated"}


def _check(text, kit):
    low = text.lower()
    issues = [f"contains banned phrase '{p}'" for p in kit["never_say"] if p.lower() in low]
    issues += [f"missing required phrase '{p}'" for p in kit["must_say"] if p.lower() not in low]
    return issues


@tool("cuttable.brand_check", "Check a piece of ad copy against the brand kit.", {"copy": {"type": "string"}})
def brand_check(copy=""):
    issues = _check(copy, db.kv_get("brand_kit"))
    return {"ok": not issues, "issues": issues, "headline": "On brand" if not issues else "; ".join(issues)}


@tool("cuttable.plan", "What to make next, as a production plan: winning hooks, formats, angles and offers from our "
      "own results, the product families with stock to sell, fatigued ads needing replacements, and a suggested "
      "batch size.")
def plan():
    from . import motion, finaloop
    nxt, fat = motion.what_to_make_next(), motion.fatigue()
    inv = {r["sku"]: r for r in finaloop._inventory()}
    fams = {}
    for p in db.q("SELECT sku, family FROM products WHERE family NOT IN ('addon')"):
        r = inv[p["sku"]]
        f = fams.setdefault(p["family"], {"family": p["family"], "on_hand": 0, "min_cover": 9999, "warnings": []})
        f["on_hand"] += r["on_hand"]
        f["min_cover"] = min(f["min_cover"], r["days_of_cover"] or 0)
        if r["status"] in ("reorder now", "stockout before next delivery"):
            f["warnings"].append(f"{p['sku']} {r['status']}")
    for f in fams.values():
        f["push"] = not f["warnings"]
    def pick(dim):
        got = [m["value"] for m in nxt["make_more"] if m["dimension"] == dim][:3]
        if got:
            return got
        rows = [r for r in motion.comparative(dimension=dim)["rows"] if r["spend_share"] >= 5 and r["store_roas"]]
        return [r["group"] for r in sorted(rows, key=lambda r: -r["store_roas"])[:2]]
    return {"hooks": pick("hook"), "formats": pick("format"), "angles": pick("angle"), "offers": pick("offer"),
            "avoid": nxt["stop"][:5], "untested_combinations": nxt["untested_combinations"],
            "families": sorted(fams.values(), key=lambda f: -f["on_hand"]),
            "replace_fatigued": fat["rows"][:6], "suggested_batch": max(6, 2 * len(fat["rows"][:6])),
            "headline": f"Make {max(6, 2 * len(fat['rows'][:6]))} ads around {', '.join(pick('hook'))} "
                        f"hooks; hold back {', '.join(f['family'] for f in fams.values() if not f['push']) or 'no families'} "
                        f"until stock lands"}


def _compose(family, fmt, hook, angle, offer, kit):
    title = TITLES.get(family, family.title())
    must = (kit.get("must_say") or []) + ["", ""]
    kit = dict(kit, must_say=[must[0] or "everything you need", must[1] or "the whole family"])
    primary = (f"{HOOK_LINES[hook]} {ANGLE_LINES[angle]} The {title} comes with {kit['must_say'][0]} and is made "
               f"for {kit['must_say'][1]}. {OFFER_LINES[offer]}").strip()
    ad = {"family": family, "format": fmt, "hook": hook, "angle": angle, "offer": offer,
          "headline": HOOK_LINES[hook], "primary_text": primary, "description": title,
          "cta": kit["cta"], "colors": kit["colors"], "logo_position": kit["logo_position"], "sizes": SIZES,
          "landing_page": "/pages/bundle" if family == "bundle" else f"/products/{family}-paint-kit",
          "utm": {"utm_source": "meta", "utm_medium": "paid", "utm_campaign": "creative_testing",
                  "utm_content": f"{family}_{fmt}_{hook}_{offer}_gen"}}
    if fmt.endswith("video"):
        ad["scenes"] = [
            {"t": "0-3s", "visual": "Tablet face down on the sofa; child reaching for the paint box", "on_screen": HOOK_LINES[hook], "voice": HOOK_LINES[hook]},
            {"t": "3-9s", "visual": f"Unboxing the {title}: paints, brushes, canvases laid out", "on_screen": "Everything in one box", "voice": ANGLE_LINES[angle]},
            {"t": "9-18s", "visual": "Time-lapse of the painting coming together", "on_screen": kit["must_say"][0].capitalize(), "voice": f"It's {kit['must_say'][0]}, so the table survives."},
            {"t": "18-24s", "visual": "Child holds up the finished painting", "on_screen": f"For {kit['must_say'][1]}", "voice": "Two hours. No screen."},
            {"t": "24-28s", "visual": "Kit on a plain background, logo " + kit["logo_position"], "on_screen": (OFFER_LINES[offer] or title), "voice": kit["cta"] + "."}]
    else:
        ad["layout"] = {"background": kit["colors"][(len(hook) + len(angle)) % 3], "image": f"{title} flat lay, child's hands painting",
                        "headline_overlay": HOOK_LINES[hook], "badge": OFFER_LINES[offer] or None}
    ad["brand_issues"] = _check(primary + " " + ad["headline"], kit)
    return ad


def _assemble(ad, kit):
    """Primary text for an ad built from a brief: the brief's own hook line, then angle, required phrases and offer."""
    must = [m for m in (kit.get("must_say") or []) if m]
    parts = [ad["headline"], ANGLE_LINES.get(ad.get("angle"), ""),
             (f"The {ad['description']} comes with {must[0]}" + (f" and is made for {must[1]}." if len(must) > 1 else ".")) if must else "",
             OFFER_LINES.get(ad.get("offer"), "")]
    return " ".join(p.strip() for p in parts if p and p.strip())


def _from_brief(brief_row, hook_text, fmt, kit, offer="none"):
    """One draft that carries the selected brief: its objective, audience, hook line, references and script."""
    b = json.loads(brief_row["data"])
    family = b.get("product_family") or "dino"
    title = TITLES.get(family, str(family).title())
    hook_key = next((k for k, v in HOOK_LINES.items() if v.strip().lower() == hook_text.strip().lower()), "custom")
    ad = {"family": family, "format": fmt, "hook": hook_key, "angle": b.get("angle") or "creativity", "offer": offer,
          "headline": hook_text, "description": title, "cta": kit["cta"], "colors": kit["colors"], "logo_position": kit["logo_position"],
          "sizes": SIZES, "landing_page": "/pages/bundle" if family == "bundle" else f"/products/{family}-paint-kit",
          "source_brief": {"id": brief_row["id"], "title": brief_row["title"]}, "objective": b.get("objective"), "audience": b.get("audience"),
          "references": b.get("references", []), "deliverables": b.get("deliverables", []),
          "utm": {"utm_source": "meta", "utm_medium": "paid", "utm_campaign": "creative_testing",
                  "utm_content": f"{family}_{fmt}_{hook_key}_{offer}_brief{brief_row['id']}"}}
    ad["primary_text"] = _assemble(ad, kit)
    script = b.get("script") or []
    if fmt.endswith("video") and script:
        ad["scenes"] = [{"t": beat.get("beat", ""), "visual": beat.get("show", ""), "on_screen": hook_text if i == 0 else "",
                         "voice": hook_text if i == 0 else beat.get("say", "")} for i, beat in enumerate(script)]
    elif fmt.endswith("video"):
        ad["scenes"] = [{"t": "0-3s", "visual": "Opening shot", "on_screen": hook_text, "voice": hook_text}]
    else:
        ad["layout"] = {"background": kit["colors"][len(hook_text) % 3], "image": f"{title}, for: {b.get('audience', '')}".strip(", for: "),
                        "headline_overlay": hook_text, "badge": OFFER_LINES.get(offer) or None}
    banned = (b.get("never_say") or []) + (kit.get("never_say") or [])
    ad["brand_issues"] = _check(ad["primary_text"] + " " + ad["headline"], dict(kit, never_say=list(dict.fromkeys(banned))))
    return ad


@tool("cuttable.generate", "Generate a batch of ad concepts with variations. Give comma-separated lists for hooks, "
      "formats, angles and offers (defaults come from cuttable.plan) and a product family; one ad is drafted per "
      "combination up to 'count', each brand-checked, sized for every placement and tagged with UTMs.",
      {"family": {"type": "string"}, "hooks": {"type": "string"}, "formats": {"type": "string"},
       "angles": {"type": "string"}, "offers": {"type": "string"}, "count": {"type": "integer"},
       "brief_id": {"type": "integer"}}, writes=True)
def generate(family=None, hooks=None, formats=None, angles=None, offers=None, count=8, brief_id=None):
    if brief_id:
        row = db.one("SELECT * FROM briefs WHERE id=?", (brief_id,))
        if not row:
            return {"ads": [], "headline": f"Brief {brief_id} not found; nothing was generated"}
        b, kit = json.loads(row["data"]), db.kv_get("brand_kit")
        lines = [h for h in (b.get("hook_options") or []) if str(h).strip()]
        if not lines:
            return {"ads": [], "headline": f"Brief '{row['title']}' has no hook lines; add one before sending it to production"}
        fmts = [f.strip() for f in formats.split(",") if f.strip()] if formats else [b.get("format") or "ugc_video"]
        offer = (offers or "none").split(",")[0].strip() or "none"
        batch = f"B{today().strftime('%m%d')}-{(db.one('SELECT COUNT(DISTINCT batch) n FROM gen_ads')['n'] + 1):02d}"
        out = []
        for hook_text in lines:
            for fmt in fmts:
                if len(out) >= int(count):
                    break
                ad = _from_brief(row, str(hook_text).strip(), fmt, kit, offer if offer in OFFER_LINES else "none")
                ad["id"] = db.x("INSERT INTO gen_ads(batch,brief_id,family,format,data,status,created) VALUES(?,?,?,?,?,?,?)",
                                (batch, brief_id, ad["family"], fmt, json.dumps(ad), "draft", today().isoformat()))
                out.append(ad)
        db.x("UPDATE briefs SET status='in_production' WHERE id=? AND status='draft'", (brief_id,))
        return {"batch": batch, "ads": out, "source_brief": {"id": row["id"], "title": row["title"]}, "stock_warning": [],
                "headline": f"Batch {batch}: {len(out)} drafts from brief '{row['title']}', one per hook line ({len(lines)}) and format ({', '.join(fmts)})"}
    p, kit = plan(), db.kv_get("brand_kit")
    family = family or next((f["family"] for f in p["families"] if f["push"]), "dino")
    sp = lambda v, d: [s.strip() for s in v.split(",") if s.strip()] if v else d
    combos = list(product(sp(hooks, p["hooks"]), sp(formats, p["formats"]), sp(angles, p["angles"][:2]), sp(offers, p["offers"][:1])))
    batch = f"B{today().strftime('%m%d')}-{(db.one('SELECT COUNT(DISTINCT batch) n FROM gen_ads')['n'] + 1):02d}"
    out = []
    for hook, fmt, angle, offer in combos[:int(count)]:
        if hook not in HOOK_LINES or angle not in ANGLE_LINES or offer not in OFFER_LINES:
            continue
        ad = _compose(family, fmt, hook, angle, offer, kit)
        ad["id"] = db.x("INSERT INTO gen_ads(batch,brief_id,family,format,data,status,created) VALUES(?,?,?,?,?,?,?)",
                        (batch, brief_id, family, fmt, json.dumps(ad), "draft", today().isoformat()))
        out.append(ad)
    stock = next((f for f in p["families"] if f["family"] == family), None)
    return {"batch": batch, "ads": out, "stock_warning": stock["warnings"] if stock else [],
            "headline": f"Batch {batch}: {len(out)} {family} ads drafted"
                        + (f"; stock warning: {', '.join(stock['warnings'])}" if stock and stock["warnings"] else "")}


@tool("cuttable.ads", "Generated ads with their status (draft, approved, rejected, ready_to_publish), newest first.",
      {"status": {"type": "string"}, "batch": {"type": "string"}, "brief_id": {"type": "integer"}})
def ads(status=None, batch=None, brief_id=None):
    rows = db.q("""SELECT * FROM gen_ads WHERE (? IS NULL OR status=?) AND (? IS NULL OR batch=?) AND (? IS NULL OR brief_id=?)
                   ORDER BY id DESC""", (status, status, batch, batch, brief_id, brief_id))
    for r in rows:
        r["data"] = json.loads(r["data"])
    n = {s: sum(1 for r in rows if r["status"] == s) for s in ("draft", "approved", "ready_to_publish")}
    return {"rows": rows, "headline": f"{len(rows)} generated ads: {n['draft']} drafts, {n['approved']} approved, "
            f"{n['ready_to_publish']} ready to publish"}


@tool("cuttable.edit", "Swap one component of a generated ad (hook, angle, offer, headline, primary_text or cta) "
      "and keep the rest. The ad is re-checked against the brand kit and returns to draft.",
      {"ad_id": {"type": "integer"}, "component": {"type": "string"}, "value": {"type": "string"}}, writes=True)
def edit(ad_id, component, value):
    r = db.one("SELECT * FROM gen_ads WHERE id=?", (ad_id,))
    if not r:
        return {"headline": "Ad not found"}
    ad, kit = json.loads(r["data"]), db.kv_get("brand_kit")
    if ad.get("source_brief") and component in ("hook", "angle", "offer", "headline"):
        # a draft made from a brief keeps its brief; only the swapped piece changes
        if component == "hook":
            if value not in HOOK_LINES:
                return {"headline": f"Unknown hook '{value}'; use 'headline' to write a custom hook line"}
            ad["hook"], ad["headline"] = value, HOOK_LINES[value]
        elif component == "headline":
            ad["hook"], ad["headline"] = "custom", value
        else:
            ad[component] = value
        ad["primary_text"] = _assemble(ad, kit)
        if ad.get("scenes"):
            ad["scenes"][0]["voice"] = ad["scenes"][0]["on_screen"] = ad["headline"]
        if ad.get("layout"):
            ad["layout"]["headline_overlay"] = ad["headline"]
        ad["brand_issues"] = _check(ad["primary_text"] + " " + ad["headline"], kit)
        ad["id"] = ad_id
        db.x("UPDATE gen_ads SET data=?, status='draft' WHERE id=?", (json.dumps(ad), ad_id))
        return {"ad": ad, "headline": f"Ad {ad_id}: {component} swapped; still from brief '{ad['source_brief']['title']}'"
                + ("; brand issues: " + "; ".join(ad["brand_issues"]) if ad["brand_issues"] else "")}
    if component in ("hook", "angle", "offer"):
        ad[component] = value
        new = _compose(ad["family"], ad["format"], ad["hook"], ad["angle"], ad["offer"], kit)
    elif component in ("headline", "primary_text", "cta"):
        new = dict(ad, **{component: value})
        new["brand_issues"] = _check(new["primary_text"] + " " + new["headline"], kit)
    else:
        return {"headline": f"Cannot swap '{component}'"}
    new["id"] = ad_id
    db.x("UPDATE gen_ads SET data=?, status='draft' WHERE id=?", (json.dumps(new), ad_id))
    return {"ad": new, "headline": f"Ad {ad_id}: {component} swapped" + ("; brand issues: " + "; ".join(new["brand_issues"]) if new["brand_issues"] else "")}


@tool("cuttable.review", "Approve or reject a generated ad (owner action). Ads with brand issues cannot be approved.",
      {"ad_id": {"type": "integer"}, "decision": {"type": "string", "description": "approve or reject"}},
      writes=True, owner_only=True)
def review(ad_id, decision="approve"):
    r = db.one("SELECT * FROM gen_ads WHERE id=?", (ad_id,))
    if not r:
        return {"ok": False, "headline": "Ad not found"}
    if decision == "approve" and json.loads(r["data"]).get("brand_issues"):
        return {"ok": False, "headline": "Fix the brand issues before approving"}
    db.x("UPDATE gen_ads SET status=? WHERE id=?", ("approved" if decision == "approve" else "rejected", ad_id))
    return {"ok": True, "headline": f"Ad {ad_id} {'approved' if decision == 'approve' else 'rejected'}"}


@tool("cuttable.prepare_publish", "Prepare approved ads for publishing: campaign, ad set, budget, names, UTMs and "
      "sizes as a package for the owner to push. Nothing is sent to any ad platform.",
      {"campaign": {"type": "string"}, "daily_budget_per_ad": {"type": "number"},
       "batch": {"type": "string", "description": "Only package approved ads from this batch"}}, writes=True)
def prepare_publish(campaign="Prospecting | Creative testing", daily_budget_per_ad=25, batch=None):
    # With a batch, only that batch's approved drafts go in the package; approved drafts elsewhere stay approved.
    if batch:
        rows = db.q("SELECT * FROM gen_ads WHERE status='approved' AND batch=?", (batch,))
    else:
        rows = db.q("SELECT * FROM gen_ads WHERE status='approved'")
    scope = f" from batch {batch}" if batch else ""
    pack = []
    for r in rows:
        ad = json.loads(r["data"])
        pack.append({"ad_id": r["id"], "ad_name": ad["utm"]["utm_content"] + f"_{r['id']}", "campaign": campaign,
                     "ad_set": f"Broad | {ad['family']}", "daily_budget": daily_budget_per_ad,
                     "headline": ad["headline"], "primary_text": ad["primary_text"], "cta": ad["cta"],
                     "url": ad["landing_page"] + "?" + "&".join(f"{k}={v}" for k, v in ad["utm"].items()),
                     "sizes": [s["ratio"] for s in ad["sizes"]]})
        db.x("UPDATE gen_ads SET status='ready_to_publish' WHERE id=?", (r["id"],))
    if pack:
        db.x("INSERT INTO actions(created,app,kind,title,detail,status) VALUES(?,?,?,?,?,?)",
             (today().isoformat(), "cuttable", "publish_ads", f"Publish {len(pack)} ads{scope} to '{campaign}'",
              json.dumps({"ads": pack, "batch": batch, "added_daily_budget": daily_budget_per_ad * len(pack)}), "pending"))
    return {"package": pack, "batch": batch,
            "headline": f"{len(pack)} ads{scope} packaged for '{campaign}' at {money(daily_budget_per_ad)}/day "
            f"each; waiting for the owner. Nothing was published." if pack else f"No approved ads{scope} to package"}


@tool("cuttable.learnings", "Feedback loop: how past ads with each hook, format and offer performed, phrased as "
      "learnings the next batch should follow.")
def learnings():
    from . import motion
    nxt = motion.what_to_make_next()
    out = [{"type": "do", "text": f"Use {m['dimension']} '{m['value']}': store ROAS {m['store_roas']}, "
            f"{m['vs_account_pct']:+}% vs account, across {m['ads']} ads"} for m in nxt["make_more"][:6]]
    out += [{"type": "dont", "text": f"Avoid {m['dimension']} '{m['value']}': contribution {money(m['contribution'])} "
             f"on {money(m['spend'])} spend"} for m in nxt["stop"][:6]]
    return {"learnings": out, "headline": f"{sum(1 for o in out if o['type'] == 'do')} things to repeat, "
            f"{sum(1 for o in out if o['type'] == 'dont')} to avoid"}
