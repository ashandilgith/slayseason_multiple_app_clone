"""The agent: one loop over the whole tool surface.

There is no router, no per-app specialist and no rule that maps a question to a tool. The model is given the tool
manifest and decides, step by step, what to call; results go back in; it stops when it can answer. Guardrails are
structural instead: owner-only tools are not in its manifest, every figure in an answer must come from a tool
result, and anything that would change an ad platform only ever lands in the approvals queue.

Model access is off unless a key is set in the server environment:
  ANTHROPIC_API_KEY (+ SLAY_LLM_MODEL)   or   OPENAI_API_KEY + SLAY_LLM_MODEL (+ OPENAI_BASE_URL)
Without a key the loop still runs with a keyword-overlap planner so the product can be shown; that mode is labelled.
"""
import json
import os
import re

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


def _run_tool(name, args, trace):
    name = name.replace("__", ".")
    try:
        res = call(name, args, agent=True)
        trace.append({"tool": name, "args": args, "headline": res.get("headline"), "ok": True})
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


def _offline(question, trace):
    """No model: rank read-only tools by word overlap with the question and report their headlines."""
    words = set(re.findall(r"[a-z]{3,}", question.lower()))
    stem = lambda w: w[:-1] if w.endswith("s") else w
    words = {stem(w) for w in words}
    scored = []
    for t in manifest(agent=True):
        if t["writes"]:
            continue
        text = {stem(w) for w in re.findall(r"[a-z]{3,}", (t["name"] + " " + t["description"]).lower())}
        name = {stem(w) for w in re.findall(r"[a-z]{3,}", t["name"].lower())}
        score = len(words & text) + 2 * len(words & name)
        if score:
            scored.append((score, t["name"]))
    scored.sort(reverse=True)
    picks = [n for _, n in scored[:3]] or ["marketer.weekly_recap"]
    lines = [f"- {n}: {_run_tool(n, {}, trace).get('headline', 'no headline')}" for n in picks]
    return ("No AI model is connected, so this is a keyword match over the tools, not a reasoned answer.\n"
            + "\n".join(lines))


def mode():
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    if os.environ.get("OPENAI_API_KEY") and os.environ.get("SLAY_LLM_MODEL"):
        return "openai"
    return "offline"


def ask(question):
    trace, m = [], mode()
    try:
        answer = {"anthropic": _anthropic, "openai": _openai, "offline": _offline}[m](question, trace)
    except httpx.HTTPError as ex:
        answer, m = f"The model call failed ({type(ex).__name__}). Falling back.\n" + _offline(question, trace), "offline"
    rid = db.x("INSERT INTO agent_runs(created,question,mode,answer,trace) VALUES(?,?,?,?,?)",
               (today().isoformat(), question, m, answer, json.dumps(trace)))
    return {"id": rid, "mode": m, "answer": answer, "trace": trace, "tools_available": len(manifest(agent=True))}
