"""Toolkits (reference app: Semrush's organisation).

Semrush groups its features into purpose-built toolkits a customer switches on one by one, each with its own focused
navigation. Here every screen belongs to one toolkit; the owner turns toolkits on or off, and the navigation shows
only what is on. The screens live in the frontend; this module holds which toolkits exist and which are on.
"""
from .. import db
from ..registry import tool

TOOLKITS = [
    {"key": "v1", "name": "V1 · Leo's five screens", "for": "Paid Media, Creative Performance, Products, Competitors, Business Intelligence (Leo, 9 Dec)"},
    {"key": "home", "name": "Home", "for": "The business at a glance", "always_on": True},
    {"key": "measurement", "name": "Measurement", "for": "Summary board, attribution, journeys, cohorts, mix model (Triple Whale, Northbeam)"},
    {"key": "marketing", "name": "Marketing", "for": "Paid media, campaigns, suggestions, approvals, recap (Marketer)"},
    {"key": "creative", "name": "Creative", "for": "Creative analytics, fatigue, launches, leaderboard (Motion)"},
    {"key": "research", "name": "Research", "for": "Competitor ads, swipe file, boards, briefs (Foreplay)"},
    {"key": "production", "name": "Production", "for": "Ad drafts from briefs, review, packaging (Cuttable)"},
    {"key": "finance", "name": "Finance", "for": "P&L, ledger, cash forecast, reconciliation, products (Finaloop)"},
    {"key": "data", "name": "Data & pixel", "for": "Sources, imports, pixel and heat maps", "always_on": True},
]


def _on():
    saved = db.kv_get("toolkits_on")
    return set(saved) if saved is not None else {t["key"] for t in TOOLKITS}


@tool("toolkits.list", "The toolkits this workspace is organised into, what each is for, and which are switched on.")
def list_():
    on = _on()
    rows = [t | {"on": t.get("always_on", False) or t["key"] in on} for t in TOOLKITS]
    return {"rows": rows, "headline": f"{sum(r['on'] for r in rows)} of {len(rows)} toolkits on"}


@tool("toolkits.set", "Switch a toolkit on or off (owner only). Home and Data & pixel are always on.",
      {"key": {"type": "string"}, "on": {"type": "boolean"}}, writes=True, owner_only=True)
def set_(key=None, on=True):
    t = next((t for t in TOOLKITS if t["key"] == key), None)
    if not t:
        return {"ok": False, "headline": f"No toolkit {key}. Toolkits: {', '.join(x['key'] for x in TOOLKITS)}"}
    if t.get("always_on"):
        return {"ok": False, "headline": f"{t['name']} is always on"}
    cur = _on()
    cur = cur | {key} if on else cur - {key}
    db.kv_set("toolkits_on", sorted(cur))
    return {"ok": True, "headline": f"{t['name']} switched {'on' if on else 'off'}"}
