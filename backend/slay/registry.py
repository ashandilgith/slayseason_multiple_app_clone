"""The tool surface. Every feature of every cloned app is one tool.

The screens call tools over HTTP and the agent calls the same tools in its loop, so there is one implementation of
each number and no routing table: the model reads the manifest and decides what to call.
"""
from datetime import date, timedelta

from . import db

TOOLS = {}
PLATFORM_BASIS_APPS = {"motion", "marketer", "cuttable", "insights", "foreplay"}
PLATFORM_BASIS_NOTE = ("Orders in this workspace carry no ad tags, so 'store' orders, store ROAS and contribution per ad, campaign or channel use the "
                       "purchases each platform reports (which over-claim) and the store's average cost ratio. Treat them as upper limits. "
                       "Store-wide figures (revenue, margins, MER) are unaffected.")

DATE_PARAMS = {
    "start": {"type": "string", "description": "First day, YYYY-MM-DD. Default: 30 days before the last day of data."},
    "end": {"type": "string", "description": "Last day, YYYY-MM-DD. Default: the last day of data."},
}


def tool(name, description, params=None, dates=False, writes=False, owner_only=False):
    """Register a tool. writes=True changes stored data; owner_only=True can never be called by the agent."""
    def deco(fn):
        p = dict(params or {})
        if dates:
            p.update(DATE_PARAMS)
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
    if t["app"] in PLATFORM_BASIS_APPS and isinstance(res, dict) and db.kv_get("attribution") == "platform":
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


def prev_window(s, e):
    s_, e_ = date.fromisoformat(s), date.fromisoformat(e)
    n = (e_ - s_).days + 1
    return (s_ - timedelta(days=n)).isoformat(), (s_ - timedelta(days=1)).isoformat()


def div(a, b, nd=2):
    return round(a / b, nd) if b else None


def pct(a, b, nd=1):
    return round(100 * a / b, nd) if b else None


def money(v):
    return f"${v:,.0f}" if v is not None else "n/a"
