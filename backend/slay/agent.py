"""The agent: one loop over the whole tool surface.

There is no router, no per-app specialist and no rule that maps a question to a tool. The model is given the tool
manifest and decides, step by step, what to call; results go back in; it stops when it can answer. Guardrails are
structural instead: owner-only tools are not in its manifest, every figure in an answer must come from a tool
result, and anything that would change an ad platform only ever lands in the approvals queue.

Model access is off unless a key is set in the server environment:
  ANTHROPIC_API_KEY (+ SLAY_LLM_MODEL)   or   OPENAI_API_KEY + SLAY_LLM_MODEL (+ OPENAI_BASE_URL)
Without a key the loop runs on the simulated model in sim.py (no network call); that mode is labelled "simulated".
"""
import json
import os
import re
import secrets
import threading

import httpx

from . import db
from .registry import TOOLS, call, manifest, today

MAX_STEPS = 8
SYSTEM = """You are SlaySeason's operator for one Shopify store. You have tools covering creative analytics,
accounting, ad research, ad production, marketing and the storefront pixel. Work like an analyst: decide which
tools you need, call them, read the results, call more if the first results raise a question, then answer.

Rules:
- Every number you state must appear in a tool result from this conversation. If the tools cannot answer, say what is missing.
- Platform-reported figures (roas, purchases) over-claim; prefer store figures (store_roas, contribution) and say which you used.
- You can prepare actions (suggestions, briefs, generated ads, publish packages). You cannot approve or apply them; say they wait for the owner.
- Answer in plain language: the answer first, then the evidence as short bullets, then one recommended next step.
Today is {today}. Store: {store}. Owner's rules: {goals}."""


def _safe(name):
    return name.replace(".", "__")


def _schema(t):
    return {"type": "object", "properties": t["parameters"], "additionalProperties": False}


def _clip(result, n=6000):
    s = json.dumps(result, default=str)
    if len(s) <= n:
        return s
    slim = dict(result)
    for k, v in list(slim.items()):
        if isinstance(v, list) and len(v) > 8:
            slim[k] = v[:8] + [f"... {len(v) - 8} more rows"]
    s = json.dumps(slim, default=str)
    return s[:n] + ("...(truncated)" if len(s) > n else "")


RESULTS = {}  # per-thread: tool results of the run in progress, for the number check and the files-used list


def _run_tool(name, args, trace):
    name = name.replace("__", ".")
    try:
        res = call(name, args, agent=True)
        trace.append({"tool": name, "args": args, "headline": res.get("headline"), "ok": True})
        RESULTS.setdefault(threading.get_ident(), []).append(res)
        return res
    except Exception as ex:  # the model sees the error and can recover
        trace.append({"tool": name, "args": args, "headline": f"error: {ex}", "ok": False})
        return {"error": str(ex)}


def _system():
    return SYSTEM.format(today=today().isoformat(), store=json.dumps(db.kv_get("store")), goals=json.dumps(db.kv_get("goals")))


def _anthropic(question, trace):
    tools = [{"name": _safe(t["name"]), "description": t["description"], "input_schema": _schema(t)} for t in manifest(agent=True)]
    msgs = [{"role": "user", "content": question}]
    for _ in range(MAX_STEPS):
        r = httpx.post("https://api.anthropic.com/v1/messages", timeout=120, headers={
            "x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"}, json={
            "model": os.environ.get("SLAY_LLM_MODEL", "claude-sonnet-5-5"), "max_tokens": 2000, "system": _system(),
            "tools": tools, "messages": msgs})
        r.raise_for_status()
        content = r.json()["content"]
        msgs.append({"role": "assistant", "content": content})
        uses = [c for c in content if c["type"] == "tool_use"]
        if not uses:
            return "".join(c.get("text", "") for c in content if c["type"] == "text")
        msgs.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": u["id"], "content": _clip(_run_tool(u["name"], u["input"], trace))} for u in uses]})
    return "I ran out of steps before finishing. The steps so far are listed below."


def _openai(question, trace):
    tools = [{"type": "function", "function": {"name": _safe(t["name"]), "description": t["description"],
                                                "parameters": _schema(t)}} for t in manifest(agent=True)]
    msgs = [{"role": "system", "content": _system()}, {"role": "user", "content": question}]
    base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
    for _ in range(MAX_STEPS):
        r = httpx.post(base + "/chat/completions", timeout=120, headers={
            "Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]}, json={
            "model": os.environ["SLAY_LLM_MODEL"], "messages": msgs, "tools": tools})
        r.raise_for_status()
        m = r.json()["choices"][0]["message"]
        msgs.append(m)
        if not m.get("tool_calls"):
            return m.get("content") or ""
        for tc in m["tool_calls"]:
            args = json.loads(tc["function"]["arguments"] or "{}")
            msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": _clip(_run_tool(tc["function"]["name"], args, trace))})
    return "I ran out of steps before finishing. The steps so far are listed below."


def _simulated(question, trace):
    """No cloud model: the built-in simulated model plans, calls tools, follows up and writes the answer."""
    from . import sim
    e = sim.understand(question)
    done = [(n, a, _run_tool(n, a, trace)) for n, a in sim.plan(question, e)]
    done += [(n, a, _run_tool(n, a, trace)) for n, a in sim.followups(done, e)]
    return sim.compose(question, e, done)


def mode():
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    if os.environ.get("OPENAI_API_KEY") and os.environ.get("SLAY_LLM_MODEL"):
        return "openai"
    return "simulated"


def check_numbers(answer, results):
    """Every figure in an answer should appear in a tool result. Returns the ones that do not (they may be the model's own
    arithmetic, or invented). Dates, list numbering and counts up to 12 are ignored."""
    blob = json.dumps(results, default=str)
    have = set()
    for m in re.findall(r"-?\d[\d,]*\.?\d*", blob):
        try:
            have.add(round(abs(float(m.replace(",", ""))), 4))
        except ValueError:
            pass
    text = re.sub(r"\b20\d\d-\d\d(-\d\d)?\b", " ", answer)
    text = re.sub(r"(?m)^\s*\d+[.)]\s", " ", text)
    found, missing = 0, []
    for m in re.findall(r"(?<![\w.])-?\$?\d[\d,]*\.?\d*", text):
        m = m.rstrip(".,")
        raw = m.replace("$", "").replace(",", "")
        try:
            v = abs(float(raw))
        except ValueError:
            continue
        if v <= 12 and float(v).is_integer():
            continue
        dec = len(raw.split(".")[1]) if "." in raw else 0
        ok = any(round(h, dec) == round(v, dec) for h in have) or any(abs(h - v) <= 0.5 for h in have if dec == 0 and abs(h) >= 100)
        found += 1
        if not ok and m not in missing:
            missing.append(m)
    return {"figures_checked": found, "not_found_in_tool_results": missing[:20]}


def _finish(question, mode_, answer, trace, results):
    """Shared end of every run: number check, files-and-fields list, save."""
    check = check_numbers(answer, results) if mode_ != "simulated" else None
    seen, lines = set(), []
    for r in results:
        for src in (r.get("sources") or []) if isinstance(r, dict) else []:
            key = (src["file"], src["fields"])
            if key not in seen:
                seen.add(key)
                lines.append(f"- {src['file']}: {src['fields']}")
    if lines:
        answer += "\n\nFiles and fields used:\n" + "\n".join(lines)
    if check is not None:
        answer += ("\n\nNumber check: all " + str(check["figures_checked"]) + " figures appear in the tool results." if not check["not_found_in_tool_results"]
                   else "\n\nNumber check: these figures are NOT in the tool results (the model's own arithmetic, or invented): "
                        + ", ".join(check["not_found_in_tool_results"]))
    rid = db.x("INSERT INTO agent_runs(created,question,mode,answer,trace) VALUES(?,?,?,?,?)",
               (today().isoformat(), question, mode_, answer, json.dumps(trace)))
    return {"id": rid, "mode": mode_, "answer": answer, "trace": trace, "number_check": check, "tools_available": len(manifest(agent=True))}


# ---- stand-in model: a frontier model in a chat window plays the model, by copy and paste, with no API key -------------
STANDIN_RULES = """Reply with exactly one JSON object and nothing else.
To call tools (at most 4 per step): {"tool_calls": [{"name": "<tool name>", "arguments": {...}}]}
When you can answer the owner:      {"answer": "<plain-language answer: the answer first, then the evidence as short bullets, then one next step>"}
Use tool names exactly as listed. Pass dates as YYYY-MM-DD. Do not state any number that is not in a tool result below."""


def _packet(state):
    tools = [{"name": t["name"], "description": t["description"], "parameters": t["parameters"]} for t in manifest(agent=True)]
    payload = {"model": "<your model>", "messages": [{"role": "system", "content": _system() + "\n\n" + STANDIN_RULES},
                                                      {"role": "user", "content": state["question"]}] + state["messages"],
               "tools_available": tools}
    text = ("SLAYSEASON STAND-IN REQUEST  run " + state["id"] + "  step " + str(state["step"]) + "\n"
            "You are standing in for the model inside SlaySeason. Everything the real API call would carry is below.\n\n"
            "=== SYSTEM ===\n" + _system() + "\n\n=== HOW TO REPLY ===\n" + STANDIN_RULES + "\n\n"
            + ("=== TOOLS ===\n" + json.dumps(tools) + "\n\n" if not state["writer_only"] else "")
            + "=== OWNER'S QUESTION ===\n" + state["question"] + "\n\n=== TOOL RESULTS SO FAR ===\n"
            + ("\n".join(m["content"] for m in state["messages"]) or "(none yet)")
            + ("\n\nThe tools have already been run for you. Write the answer now: reply {\"answer\": \"...\"}." if state["writer_only"] else ""))
    return {"run_id": state["id"], "step": state["step"], "done": False, "paste_this": text, "api_payload": payload, "trace": state["trace"]}


def standin_start(question, writer_only=False):
    """Begin a run where a person pastes the request into their own model. writer_only: SlaySeason picks and runs the
    tools itself (simulated planner) and the outside model only writes the answer."""
    state = {"id": secrets.token_hex(6), "question": question, "messages": [], "trace": [], "results": [], "step": 1, "writer_only": bool(writer_only)}
    if writer_only:
        from . import sim
        e = sim.understand(question)
        RESULTS[threading.get_ident()] = []
        done = [(n, a, _run_tool(n, a, state["trace"])) for n, a in sim.plan(question, e)]
        done += [(n, a, _run_tool(n, a, state["trace"])) for n, a in sim.followups(done, e)]
        for n, a, r in done:
            state["results"].append(r)
            state["messages"].append({"role": "tool", "content": f"[{n} {json.dumps(a)}] " + _clip(r)})
        if not done:
            state["messages"].append({"role": "tool", "content": "[no tool matched the question; say plainly what cannot be answered]"})
    db.kv_set("standin:" + state["id"], state)
    return _packet(state)


def standin_continue(run_id, reply, model_name="stand-in"):
    state = db.kv_get("standin:" + str(run_id))
    if not state:
        raise KeyError("No stand-in run with that id; it may have been cleared by an import or reset")
    text = re.sub(r"^```(?:json)?|```$", "", reply.strip(), flags=re.M).strip()
    obj = None
    try:
        obj = json.loads(text[text.index("{"): text.rindex("}") + 1])
    except ValueError:
        pass
    calls = (obj or {}).get("tool_calls") if isinstance(obj, dict) else None
    if calls and not state["writer_only"] and state["step"] < MAX_STEPS:
        RESULTS[threading.get_ident()] = []
        for c in calls[:4]:
            name, args = str(c.get("name", "")), c.get("arguments") or {}
            res = _run_tool(name, args, state["trace"])
            state["results"].append(res)
            state["messages"].append({"role": "tool", "content": f"[{name} {json.dumps(args)}] " + _clip(res)})
        state["step"] += 1
        db.kv_set("standin:" + state["id"], state)
        return _packet(state)
    answer = (obj or {}).get("answer") if isinstance(obj, dict) and (obj or {}).get("answer") else reply.strip()
    out = _finish(state["question"], f"stand-in ({str(model_name)[:40]})", str(answer), state["trace"], state["results"])
    db.x("DELETE FROM kv WHERE key=?", ("standin:" + state["id"],))
    return dict(out, done=True, run_id=state["id"])


def ask(question):
    trace, m = [], mode()
    RESULTS[threading.get_ident()] = []
    try:
        answer = {"anthropic": _anthropic, "openai": _openai, "simulated": _simulated}[m](question, trace)
    except httpx.HTTPError as ex:
        RESULTS[threading.get_ident()] = []
        trace.clear()
        answer, m = f"The model call failed ({type(ex).__name__}); the simulated model answered instead.\n\n" + _simulated(question, trace), "simulated"
    return _finish(question, m, answer, trace, RESULTS.pop(threading.get_ident(), []))
