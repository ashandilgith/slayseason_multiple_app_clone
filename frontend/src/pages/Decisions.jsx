import { useState } from "react";
import { Btn, Card, Headline, Loader, Select, Table, Tag, f, tool, useTool } from "../ui.jsx";

const CONF = { high: "good", medium: "warn", low: "bad" };
const AREA_GO = { marketing: "paid-media", finance: "finance", product: "products" };

/** Decision inbox (Marketer context and decisions): a few ranked decisions or a justified hold. */
export default function Decisions({ go }) {
  const [month, setMonth] = useState("");
  const q = useTool("decisions.inbox", { month: month || null, show_decided: true });
  const [msg, setMsg] = useState(null);
  const act = async (id, decision) => { setMsg(await tool("decisions.decide", { id, decision, month: month || null })); q.reload(); };
  return (
    <Loader q={q}>{(d) => {
      const open = d.decide;
      const watch = d.watch.filter((c) => c.status === "open");
      return (<>
        <div className="filters"><Select label="Month" value={d.month} onChange={setMonth} options={d.months} />
          <span className="muted">Read-only view · bound to {d.binding.month}, data revision <code>{d.binding.data_revision}</code></span></div>
        <Headline>{d.headline}</Headline>
        <p className="muted">Up to three decisions for {d.month}, ranked by money at stake across marketing, finance and product. Budgets, stock and alerts are live, so they appear only in the current month. Doing a budget or pause item adds it to the approvals queue; nothing is applied to any platform, bank or supplier.</p>
        {msg && <div className={`note ${msg.ok ? "good" : "bad"}`}>{msg.headline}</div>}
        {d.hold && <Card title={d.hold.title}><p className="copy">{d.hold.why}</p><p className="muted">{d.hold.revisit}</p></Card>}
        <div className="insights">
          {open.map((c) => (
            <article key={c.id} className="insight risk">
              <header><span className="pill area">{c.area}</span><Tag tone={CONF[c.confidence]}>{`${c.confidence} confidence`}</Tag>{c.impact != null && <span className="impact">{f.money(c.impact)} at stake</span>}</header>
              <h4>{c.title}</h4>
              <p>{c.why}</p>
              <p className="based">Based on: <code>{c.source}</code></p>
              <footer>
                <Btn kind="primary" onClick={() => act(c.id, "do")}>{c.options[0]}</Btn>
                <Btn onClick={() => act(c.id, "hold")}>Hold</Btn>
                <Btn onClick={() => act(c.id, "dismiss")}>Dismiss</Btn>
                {go && <button className="ghost" onClick={() => go(AREA_GO[c.area])}>Open {c.area}</button>}
              </footer>
            </article>))}
        </div>
        {watch.length > 0 && <Card title="Watch (below the bar, or holds already justified)">
          <Table cols={[{ k: "area", f: "label" }, { k: "title", f: "label" }, { k: "impact", label: "At stake", f: "money" }, { k: "confidence", f: "label" }, { k: "why", f: "label" }]} rows={watch} />
        </Card>}
        {d.history.length > 0 && <Card title="Decided (with the evidence as it was when decided)">
          <Table cols={[{ k: "title", f: "label" }, { k: "status", f: (v) => <Tag tone={v === "accepted" ? "good" : "warn"}>{v}</Tag> }, { k: "label", label: "Month and data", f: "label" },
            { k: "evidence_when_decided", label: "Evidence when decided", f: (v) => (v ? `${v.why}${v.impact != null ? ` (${f.money(v.impact)})` : ""}` : "") },
            { k: "id", label: "", f: (v, r) => (r.current_month ? <button className="ghost" onClick={(e) => { e.stopPropagation(); act(v, "reopen"); }}>Reopen</button> : null) }]} rows={d.history} />
        </Card>}
      </>);
    }}</Loader>
  );
}

export function AmazonSettlements() {
  const q = useTool("finaloop.amazon_reconciliation", {}, false);
  return (
    <Loader q={q}>{(d) => (<>
      <Headline>{d.headline}</Headline>
      {d.unknown ? <div className="note">{d.unknown}</div> :
        <Table cols={[{ k: "settled", f: "label" }, { k: "covers_from", label: "Orders from", f: "label" }, { k: "covers_to", label: "to", f: "label" }, { k: "expected", f: "money" },
          { k: "received", f: "money" }, { k: "difference", f: "money" }, { k: "status", f: (v) => <Tag tone={v === "matched" ? "good" : "bad"}>{v}</Tag> }]} rows={d.rows} />}
    </>)}</Loader>
  );
}
