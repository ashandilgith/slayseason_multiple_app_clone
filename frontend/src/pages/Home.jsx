import { useEffect, useState } from "react";
import { Btn, Card, Copy, Headline, Kpis, Loader, Table, Tag, f, useTool } from "../ui.jsx";

const ASK = ["Which product is working?", "What is improving and what is deteriorating?", "What static images work?", "What copy is working?", "Where should I invest more?", "Is Meta tracking broken?", "Is growth coming from new or returning customers?", "Are retargeting orders incremental?"];

/** Bring your own model: copy the request into any frontier model, paste its reply back. No API key. */
function StandIn({ onDone }) {
  const [q, setQ] = useState("");
  const [writer, setWriter] = useState(false);
  const [model, setModel] = useState("");
  const [pkt, setPkt] = useState(null);
  const [reply, setReply] = useState("");
  const [err, setErr] = useState("");
  const post = async (url, body) => {
    setErr("");
    const r = await fetch(url, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
    const d = await r.json();
    if (!r.ok) { setErr(d.detail || "Failed"); return null; }
    return d;
  };
  const start = async () => { const d = await post("/api/agent/standin/start", { question: q, writer_only: writer }); if (d) { setPkt(d); setReply(""); } };
  const next = async () => {
    const d = await post("/api/agent/standin/continue", { run_id: pkt.run_id, reply, model: model || "stand-in" });
    if (!d) return;
    if (d.done) { onDone({ ...d, question: q }); setPkt(null); setQ(""); setReply(""); } else { setPkt(d); setReply(""); }
  };
  return (
    <Card title="Use your own model instead (no API key)">
      <p className="muted">SlaySeason writes out exactly what it would send to a model. Paste that into any frontier model, paste the model's reply back, and repeat until it answers. Every figure in the final answer is checked against the tool results.</p>
      {!pkt ? (
        <>
          <div className="ask"><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Question for the stand-in model" aria-label="Stand-in question" /><Btn kind="primary" disabled={!q.trim()} onClick={start}>Create request</Btn></div>
          <div className="filters">
            <label className="check"><input type="checkbox" checked={writer} onChange={(e) => setWriter(e.target.checked)} /> Writer only: SlaySeason picks and runs the tools, the model just writes the answer</label>
            <label className="select"><span>Model name (for the record)</span><input value={model} onChange={(e) => setModel(e.target.value)} placeholder="e.g. Fable, Astra6" /></label>
          </div>
        </>
      ) : (
        <>
          <p className="copy"><b>Step {pkt.step}.</b> Copy this into your model: <Copy text={pkt.paste_this} label={`Copy request (${Math.round(pkt.paste_this.length / 1000)}k characters)`} /> <Copy text={JSON.stringify(pkt.api_payload)} label="Copy as API payload" /></p>
          <pre>{pkt.paste_this.slice(0, 1200)}{pkt.paste_this.length > 1200 ? "\n…" : ""}</pre>
          {pkt.trace.length > 0 && <Table cols={[{ k: "tool", f: "label" }, { k: "args", f: (a) => <code>{JSON.stringify(a)}</code> }, { k: "headline", label: "Result", f: "label" }]} rows={pkt.trace} />}
          <textarea rows={6} value={reply} onChange={(e) => setReply(e.target.value)} placeholder="Paste the model's reply here" aria-label="Model reply" />
          <div className="filters"><Btn kind="primary" disabled={!reply.trim()} onClick={next}>Submit reply</Btn><Btn onClick={() => setPkt(null)}>Cancel</Btn></div>
        </>
      )}
      {err && <div className="note bad">{err}</div>}
    </Card>
  );
}

export function Agent({ compact, suggest }) {
  const [q, setQ] = useState("");
  const [runs, setRuns] = useState([]);
  const [busy, setBusy] = useState(false);
  const [tools, setTools] = useState([]);
  useEffect(() => { fetch("/api/tools").then((r) => r.json()).then(setTools); if (!compact) fetch("/api/agent/runs").then((r) => r.json()).then(setRuns); }, [compact]);
  const ask = async (question) => {
    if (!question.trim()) return;
    setBusy(true);
    try {
      const r = await fetch("/api/agent", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ question }) }).then((x) => x.json());
      setRuns((old) => [{ ...r, question }, ...old]);
      setQ("");
    } finally { setBusy(false); }
  };
  const apps = [...new Set(tools.map((t) => t.app))];
  return (
    <>
      <Card title="Ask SlaySeason" right={<span className="muted">{tools.length} tools across {apps.length} modules</span>}>
        <form className="ask" onSubmit={(e) => { e.preventDefault(); ask(q); }}>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask anything about the business" aria-label="Question" />
          <Btn kind="primary" disabled={busy || !q.trim()} onClick={() => ask(q)}>{busy ? "Working…" : "Ask"}</Btn>
        </form>
        <div className="tags">{[...(suggest || []), ...ASK.filter((a) => !(suggest || []).includes(a)).slice(0, suggest ? 3 : 99)].map((a) => <button key={a} className="chip" onClick={() => ask(a)}>{a}</button>)}</div>
      </Card>
      {!compact && <StandIn onDone={(r) => setRuns((old) => [r, ...old])} />}
      {runs.map((r, i) => (
        <Card key={r.id ?? i} title={r.question} right={<><Tag tone={r.mode === "simulated" ? "warn" : "good"}>{r.mode === "simulated" ? "simulated model" : r.mode}</Tag>{r.number_check && <Tag tone={r.number_check.not_found_in_tool_results.length ? "bad" : "good"}>{r.number_check.not_found_in_tool_results.length ? `${r.number_check.not_found_in_tool_results.length} figures not in tool results` : "numbers checked"}</Tag>}</>}>
          <pre className="answer">{r.answer}</pre>
          <details open={!compact}><summary>{r.trace.length} tool calls the agent chose</summary>
            <Table cols={[{ k: "tool", f: "label" }, { k: "args", f: (a) => <code>{JSON.stringify(a)}</code> }, { k: "headline", label: "Result", f: "label" }]} rows={r.trace} />
          </details>
        </Card>
      ))}
      {!compact && (
        <Card title="Everything the agent can call">
          <Table cols={[{ k: "app", label: "Module", f: "label" }, { k: "name", label: "Tool", f: (n) => <code>{n}</code> }, { k: "description", f: "label" }, { k: "writes", label: "Access", f: (w, r) => r.owner_only ? <Tag tone="bad">owner only</Tag> : w ? <Tag tone="warn">prepares</Tag> : <Tag tone="good">reads</Tag> }]} rows={tools} />
        </Card>
      )}
    </>
  );
}

export default function Home({ go }) {
  const fin = useTool("finaloop.dashboard");
  const recap = useTool("marketer.weekly_recap", {}, false);
  const inv = useTool("finaloop.inventory", {}, false);
  const nxt = useTool("motion.what_to_make_next");
  const att = useTool("marketer.attribution");
  const act = useTool("marketer.actions", { status: "pending" }, false);
  const label = { net_revenue: "Net revenue", gross_margin_pct: "Gross margin", contribution_margin: "Contribution margin", contribution_margin_pct: "Contribution %", operating_profit: "Operating profit", orders: "Orders" };
  const kind = { net_revenue: "money", gross_margin_pct: "pct", contribution_margin: "money", contribution_margin_pct: "pct", operating_profit: "money", orders: "num" };
  return (
    <>
      <Loader q={fin}>{(d) => (<><Headline>{d.headline}</Headline><Kpis items={[...d.kpis.filter((k) => label[k.key]).map((k) => ({ label: label[k.key], f: kind[k.key], value: k.value, change: k.change_pct })), { label: "Cash", f: "money", value: d.cash }]} /></>)}</Loader>
      <div className="two">
        <Card title="This week" right={<Btn kind="ghost" onClick={() => go("marketing")}>Marketing</Btn>}><Loader q={recap}>{(d) => (<><p className="copy">{d.headline}</p>{d.biggest_changes.map((c, i) => <p className="copy" key={i}><Tag tone={c.severity}>{f.signed(c.change_pct)}</Tag> {c.where} {c.metric}</p>)}</>)}</Loader></Card>
        <Card title="Attribution" right={<Btn kind="ghost" onClick={() => go("marketing")}>Details</Btn>}><Loader q={att}>{(d) => <p className="copy">{d.headline}</p>}</Loader></Card>
        <Card title="Creative" right={<Btn kind="ghost" onClick={() => go("creatives")}>Creatives</Btn>}><Loader q={nxt}>{(d) => (<><p className="copy">{d.headline}</p></>)}</Loader></Card>
        <Card title="Stock" right={<Btn kind="ghost" onClick={() => go("finance")}>Finance</Btn>}><Loader q={inv}>{(d) => <Table cols={[{ k: "sku", f: "label" }, { k: "days_of_cover", label: "Cover (days)", f: "num" }, { k: "status", f: (s) => <Tag tone={s === "overstocked" ? "warn" : "bad"}>{s}</Tag> }]} rows={d.rows.filter((r) => r.status !== "ok")} />}</Loader></Card>
      </div>
      <Loader q={act}>{(d) => d.rows.length ? <div className="note">{d.headline}. <a href="#/marketing">Open approvals</a></div> : null}</Loader>
      <Agent compact />
    </>
  );
}


export function Workspace() {
  const [ws, setWs] = useState(null);
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");
  const [report, setReport] = useState(null);
  const load = () => fetch("/api/workspace").then((r) => r.json()).then((d) => { setWs(d); setReport(d.workspace.report || null); });
  useEffect(() => { load(); }, []);
  const upload = async (file) => {
    if (!file) return;
    if (!window.confirm(`Replace the whole workspace with "${file.name}"? Everything in the current workspace is cleared.`)) return;
    setBusy("Importing…"); setErr("");
    const r = await fetch("/api/workspace/import", { method: "POST", headers: { "content-type": "application/zip" }, body: file });
    const d = await r.json();
    setBusy("");
    if (!r.ok) { setErr(d.detail || "Import failed"); load(); return; }
    setReport(d); load();
  };
  const reset = async () => {
    if (!window.confirm("Clear this workspace and go back to the invented Doodle Den demo store?")) return;
    setBusy("Resetting…"); setErr("");
    await fetch("/api/workspace/reset", { method: "POST" });
    setBusy(""); location.reload();
  };
  if (!ws) return <div className="note">Loading…</div>;
  const c = report?.shopify_check;
  return (
    <>
      <Card title="Workspace" right={<Tag tone={ws.workspace.source === "import" ? "good" : "warn"}>{ws.workspace.source === "import" ? "imported packet" : "demo store"}</Tag>}>
        <p className="copy"><b>{ws.store.name}</b> · data to {ws.today}{ws.attribution === "platform" ? " · orders carry no ad tags, so per-ad figures are platform-reported" : ""}</p>
        <div className="filters">
          <label className="select"><span>Import a store packet (.zip)</span><input type="file" accept=".zip" disabled={!!busy} onChange={(e) => upload(e.target.files[0])} /></label>
          <a href="/api/workspace/sample-packet.zip"><button type="button">Download a sample packet</button></a>
          <Btn onClick={reset}>Reset to demo store</Btn>
          {report && <button onClick={() => location.reload()}>Reload screens</button>}
        </div>
        {busy && <div className="note">{busy}</div>}
        {err && <div className="note bad">{err}</div>}
        <p className="muted">A packet holds exports/ (Shopify orders and products, Meta ads, Google campaign report) and optional owner/ files. Importing replaces the whole workspace; nothing is merged. On this free host the workspace returns to the demo store when the server restarts.</p>
      </Card>
      {report && (
        <Card title={`Import report: ${report.store}, ${report.period[0]} to ${report.period[1]}`}>
          <Table cols={[{ k: "k", label: "Loaded", f: "label" }, { k: "v", label: "Count", f: "num" }]} rows={Object.entries(report.counts).map(([k, v]) => ({ k, v }))} />
          {c && (c.days_checked ? (
            <p className="copy"><Tag tone={c.status === "matched" ? "good" : "bad"}>{c.status}</Tag> Against Shopify's own daily report: {c.days_matching} of {c.days_checked} days match on orders, gross sales and discounts. Gross sales {f.money(c.gross_sales.imported)} imported, {f.money(c.gross_sales.shopify_report)} reported. Refunds {f.money(c.refunds.imported)} imported, {f.money(c.refunds.shopify_report)} reported.</p>
          ) : <p className="copy">{c.status}</p>)}
          {c?.days_off?.length > 0 && <Table cols={[{ k: "day", f: "label" }, { k: "shopify_orders", f: "num" }, { k: "imported_orders", f: "num" }, { k: "shopify_gross", f: "money" }, { k: "imported_gross", f: "money" }]} rows={c.days_off} />}
          <p className="copy"><b>Files used:</b> {report.files_used.join(", ")}{report.files_ignored.length ? ` · ignored: ${report.files_ignored.join(", ")}` : ""}</p>
          {report.warnings.map((w, i) => <p className="copy" key={i}><Tag tone="warn">limit</Tag> {w}</p>)}
        </Card>
      )}
    </>
  );
}
