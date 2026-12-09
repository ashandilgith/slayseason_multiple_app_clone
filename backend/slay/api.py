"""HTTP surface: the tool manifest, tool calls, the agent, the pixel collector, share links and the built frontend.

There is no sign-in in this stage (left out on purpose). Do not load real store data or expose this server until
owner authentication is added in front of /api/tools and /api/agent.
"""
import base64
import hashlib
import json
import os
import secrets
import urllib.parse

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from . import agent, db, importer, registry
from .apps import cuttable, decisions, finaloop, foreplay, insights, ledger, marketer, measure, motion, paid, signal, toolkits  # noqa: F401  (registers the tools)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DIST = os.path.join(ROOT, "frontend", "dist")
PIXEL = os.path.join(ROOT, "pixel")
app = FastAPI(title="SlaySeason multi-app clone")
CORS = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "content-type",
        "Access-Control-Allow-Methods": "POST, OPTIONS"}


OPEN = ("/api/signal/collect", "/signal.js", "/pixel/", "/share/", "/api/share/", "/assets/", "/mcp/")


LOGIN = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SlaySeason test site</title><style>body{font:16px system-ui,sans-serif;background:#f6f4ef;color:#17181c;display:grid;place-items:center;min-height:100vh;margin:0}
form{background:#fff;border:1px solid #e4e0d6;border-radius:14px;padding:28px;width:min(360px,90vw);display:grid;gap:12px}h1{font-size:20px;margin:0}
input,button{font:inherit;padding:10px 12px;border-radius:8px;border:1px solid #cfcabd}button{background:#3b5bdb;border-color:#3b5bdb;color:#fff;font-weight:600;cursor:pointer}
p{margin:0;color:#6c6f7a;font-size:14px}.e{color:#d6336c}</style></head><body><form method="post" action="/gate"><h1>SlaySeason test site</h1>
<p>Invented demo data. Enter the test-site password (SLAY_ACCESS_PASSWORD in Render &gt; Environment).</p>__ERR__
<label for="p">Password</label><input id="p" name="password" type="password" autofocus required><button>Open</button></form></body></html>"""


def _cookie(pw):
    return hashlib.sha256(("slay-gate:" + pw).encode()).hexdigest()


@app.middleware("http")
async def gate(request: Request, call_next):
    """Test-site gate: when SLAY_ACCESS_PASSWORD is set, everything except the pixel, share links and the connector
    needs that password, entered once on a small page (kept in a cookie). A shared demo password, not owner sign-in."""
    pw = (os.environ.get("SLAY_ACCESS_PASSWORD") or "").strip()
    path = request.url.path
    if not pw or request.method == "OPTIONS" or any(path == o or path.startswith(o) for o in OPEN):
        return await call_next(request)
    page = lambda err="": Response(LOGIN.replace("__ERR__", err), status_code=401, media_type="text/html")
    if path == "/gate" and request.method == "POST":
        given = urllib.parse.parse_qs((await request.body()).decode(errors="ignore")).get("password", [""])[0].strip()
        if not secrets.compare_digest(given.encode(), pw.encode()):
            return page('<p class="e">That password is not right.</p>')
        r = Response(status_code=303, headers={"Location": "/"})
        r.set_cookie("slay_gate", _cookie(pw), httponly=True, secure=request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https",
                     samesite="lax", max_age=60 * 60 * 24 * 14)
        return r
    ok = secrets.compare_digest(request.cookies.get("slay_gate", "").encode(), _cookie(pw).encode())
    if not ok:
        try:
            kind, _, raw = request.headers.get("authorization", "").partition(" ")
            given = base64.b64decode(raw).decode().partition(":")[2] if kind.lower() == "basic" else ""
        except Exception:
            given = ""
        ok = secrets.compare_digest(given.encode(), pw.encode())
    if not ok:
        return JSONResponse({"detail": "Password needed"}, status_code=401) if path.startswith("/api/") else page()
    return await call_next(request)


@app.on_event("startup")
def _startup():
    db.init()


@app.get("/api/meta")
def meta():
    return {"store": db.kv_get("store"), "today": db.kv_get("today"), "agent_mode": agent.mode(),
            "workspace": (db.kv_get("workspace") or {"source": "demo"}).get("source"), "attribution": db.kv_get("attribution", "tagged"),
            "tools": len(registry.TOOLS), "apps": sorted({t["app"] for t in registry.TOOLS.values()})}


@app.get("/api/tools")
def tools():
    return registry.manifest()


@app.post("/api/tools/{name}")
def run_tool(name: str, args: dict = Body(default={})):
    if name not in registry.TOOLS:
        raise HTTPException(404, "Unknown tool")
    try:
        return registry.call(name, args)
    except TypeError as ex:
        raise HTTPException(422, f"Bad arguments: {ex}")


@app.post("/api/agent")
def ask(body: dict = Body(...)):
    q = str(body.get("question", "")).strip()
    if not q:
        raise HTTPException(422, "Ask a question")
    return agent.ask(q[:2000])


@app.post("/api/agent/standin/start")
def standin_start(body: dict = Body(...)):
    q = str(body.get("question", "")).strip()
    if not q:
        raise HTTPException(422, "Ask a question")
    return agent.standin_start(q[:2000], bool(body.get("writer_only")))


@app.post("/api/agent/standin/continue")
def standin_continue(body: dict = Body(...)):
    try:
        return agent.standin_continue(body.get("run_id"), str(body.get("reply", ""))[:60000], body.get("model") or "stand-in")
    except KeyError as ex:
        raise HTTPException(404, str(ex).strip("'"))


@app.get("/api/agent/runs")
def runs():
    rows = db.q("SELECT * FROM agent_runs ORDER BY id DESC LIMIT 20")
    for r in rows:
        r["trace"] = json.loads(r["trace"])
    return rows


# ---- workspace: import a store packet, or go back to the demo store. Owner only (behind the gate); never an agent tool ----
@app.get("/api/workspace")
def workspace():
    return {"workspace": db.kv_get("workspace", {"source": "demo", "name": "Doodle Den"}), "store": db.kv_get("store"), "today": db.kv_get("today"),
            "attribution": db.kv_get("attribution", "tagged")}


@app.post("/api/workspace/import")
async def workspace_import(request: Request, name: str | None = None):
    raw = await request.body()
    if not raw:
        raise HTTPException(422, "Send the packet .zip as the request body")
    if len(raw) > importer.MAX_BYTES:
        raise HTTPException(413, "Packet is larger than 40 MB")
    try:
        return importer.import_packet(raw, name)
    except importer.PacketError as ex:
        importer.reset_demo()  # never leave a half-loaded workspace
        raise HTTPException(422, f"{ex} The demo store was restored.")


@app.post("/api/workspace/reset")
def workspace_reset():
    return importer.reset_demo()


@app.get("/api/workspace/sample-packet.zip")
def sample_packet():
    return Response(importer.export_demo_packet(), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="sample-packet.zip"'})


# ---- pixel ---------------------------------------------------------------------------------------------------------
@app.get("/api/signal/collect-health")
def health():
    return {"ok": True}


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


# ---- connector (MCP): lets an AI assistant such as Claude call the same tools, so no model key is needed here ------
@app.post("/mcp/{token}")
async def mcp(token: str, request: Request):
    want = os.environ.get("SLAY_MCP_TOKEN")
    if not want or not secrets.compare_digest(token.encode(), want.encode()):
        raise HTTPException(404)
    msg = await request.json()
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if mid is None:  # a notification: nothing to answer
        return Response(status_code=202)
    ok = lambda result: JSONResponse({"jsonrpc": "2.0", "id": mid, "result": result})
    if method == "initialize":
        return ok({"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                   "serverInfo": {"name": "slayseason", "version": "0.1.0"},
                   "instructions": "Tools for one Shopify store: creatives, finance, research, production, marketing, "
                                   "pixel. Every number must come from a tool result. Platform-reported ROAS over-claims; "
                                   "prefer store_roas and contribution. Nothing here changes an ad platform."})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": [{"name": t["name"].replace(".", "__"), "description": t["description"],
                              "inputSchema": {"type": "object", "properties": t["parameters"]},
                              "annotations": {"readOnlyHint": not t["writes"]}} for t in registry.manifest(agent=True)]})
    if method == "tools/call":
        try:
            res = registry.call(str(params.get("name", "")).replace("__", "."), params.get("arguments") or {}, agent=True)
            return ok({"content": [{"type": "text", "text": json.dumps(res, default=str)[:60000]}], "isError": False})
        except Exception as ex:
            return ok({"content": [{"type": "text", "text": f"{type(ex).__name__}: {ex}"}], "isError": True})
    return JSONResponse({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "Method not found"}})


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
