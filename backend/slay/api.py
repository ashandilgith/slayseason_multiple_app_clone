"""HTTP surface: the tool manifest, tool calls, the agent, the pixel collector, share links and the built frontend.

There is no sign-in in this stage (left out on purpose). Do not load real store data or expose this server until
owner authentication is added in front of /api/tools and /api/agent.
"""
import json
import os

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from . import agent, db, registry
from .apps import cuttable, finaloop, foreplay, marketer, motion, signal  # noqa: F401  (registers the tools)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DIST = os.path.join(ROOT, "frontend", "dist")
PIXEL = os.path.join(ROOT, "pixel")
app = FastAPI(title="SlaySeason multi-app clone")
CORS = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "content-type",
        "Access-Control-Allow-Methods": "POST, OPTIONS"}


@app.on_event("startup")
def _startup():
    db.init()


@app.get("/api/meta")
def meta():
    return {"store": db.kv_get("store"), "today": db.kv_get("today"), "agent_mode": agent.mode(),
            "tools": len(registry.TOOLS), "apps": sorted({t["app"] for t in registry.TOOLS.values()})}


@app.get("/api/tools")
def tools():
    return registry.manifest()


@app.post("/api/tools/{name}")
def run_tool(name: str, args: dict = Body(default={})):
    try:
        return registry.call(name, args)
    except KeyError:
        raise HTTPException(404, "Unknown tool")
    except TypeError as ex:
        raise HTTPException(422, f"Bad arguments: {ex}")


@app.post("/api/agent")
def ask(body: dict = Body(...)):
    q = str(body.get("question", "")).strip()
    if not q:
        raise HTTPException(422, "Ask a question")
    return agent.ask(q[:2000])


@app.get("/api/agent/runs")
def runs():
    rows = db.q("SELECT * FROM agent_runs ORDER BY id DESC LIMIT 20")
    for r in rows:
        r["trace"] = json.loads(r["trace"])
    return rows


# ---- pixel ---------------------------------------------------------------------------------------------------------
@app.options("/api/signal/collect")
def collect_preflight():
    return Response(status_code=204, headers=CORS)


@app.post("/api/signal/collect")
async def collect(request: Request):
    raw = await request.body()
    if len(raw) > 4000:
        return Response(status_code=413, headers=CORS)
    try:
        body = json.loads(raw)
    except ValueError:
        return Response(status_code=400, headers=CORS)
    ok = signal.collect(body, body.get("key"))
    return Response(status_code=204 if ok else 403, headers=CORS)


def _js(name, request, origin=None):
    with open(os.path.join(PIXEL, name), encoding="utf-8") as f:
        src = f.read()
    origin = origin or str(request.base_url).rstrip("/")
    src = src.replace("__COLLECTOR__", origin + "/api/signal/collect").replace("__SITE_KEY__", signal.site_key_value())
    return PlainTextResponse(src, media_type="application/javascript", headers={"Access-Control-Allow-Origin": "*"})


@app.get("/signal.js")
def signal_js(request: Request):
    return _js("signal.js", request)


@app.get("/pixel/shopify-custom-pixel.js")
def shopify_pixel(request: Request, origin: str | None = None):
    return _js("shopify-custom-pixel.js", request, origin)


@app.get("/demo-store")
def demo_store():
    return FileResponse(os.path.join(PIXEL, "demo_store.html"))


# ---- view-only share links ---------------------------------------------------------------------------------------
@app.get("/api/share/{kind}/{token}")
def share(kind: str, token: str):
    if kind == "snapshot":
        r = db.one("SELECT title, data, created FROM snapshots WHERE token=?", (token,))
        if r:
            return {"kind": kind, "title": r["title"], "created": r["created"], "data": json.loads(r["data"])}
    elif kind == "board":
        b = db.one("SELECT * FROM boards WHERE share_token=?", (token,))
        if b:
            return {"kind": kind, "title": b["name"], "data": {"rows": foreplay._swipes(b["id"])}}
    elif kind == "brief":
        b = db.one("SELECT * FROM briefs WHERE share_token=?", (token,))
        if b:
            return {"kind": kind, "title": b["title"], "data": json.loads(b["data"])}
    elif kind == "pixel":
        if db.one("SELECT 1 FROM pixel_shares WHERE token=? AND revoked=0", (token,)):
            pages = signal.pages()
            return {"kind": kind, "title": "Pixel (read-only)", "data": {
                "health": signal.health(), "pages": pages, "funnel": signal.funnel(),
                "heatmaps": [signal.heatmap(page=p["page"]) for p in pages["rows"][:4]]}}
    raise HTTPException(404, "This link does not exist or was revoked")


# ---- frontend ----------------------------------------------------------------------------------------------------
if os.path.isdir(os.path.join(DIST, "assets")):
    app.mount("/assets", StaticFiles(directory=os.path.join(DIST, "assets")), name="assets")


@app.get("/{path:path}")
def spa(path: str):
    if path.startswith("api/"):
        raise HTTPException(404)
    index = os.path.join(DIST, "index.html")
    if os.path.isfile(index):
        return FileResponse(index)
    return JSONResponse({"detail": "Frontend not built. Run: cd frontend && npm install && npm run build"}, status_code=503)
