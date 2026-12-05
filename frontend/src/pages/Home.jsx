import { useEffect, useState } from "react";
import { Btn, Card, Headline, Kpis, Loader, Table, Tag, f, useTool } from "../ui.jsx";

const ASK = ["Which products and sizes make the most money after ad spend?", "Which hooks and formats are working, and what should we make next?", "Are Meta and Google over-claiming, and by how much?", "What is fatiguing and what should replace it?", "What are competitors running that we are not?", "Where do visitors drop off on the dino product page?"];

export function Agent({ compact }) {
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
        <div className="tags">{ASK.map((a) => <button key={a} className="chip" onClick={() => ask(a)}>{a}</button>)}</div>
      </Card>
      {runs.map((r, i) => (
        <Card key={r.id ?? i} title={r.question} right={<Tag tone={r.mode === "offline" ? "warn" : "good"}>{r.mode === "offline" ? "no AI model connected" : r.mode}</Tag>}>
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
