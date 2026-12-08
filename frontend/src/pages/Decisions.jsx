import { useState } from "react";
import { Btn, Card, Headline, Loader, Table, Tag, f, tool, useTool } from "../ui.jsx";

const CONF = { high: "good", medium: "warn", low: "bad" };
const AREA_GO = { marketing: "paid-media", finance: "finance", product: "products" };

/** Decision inbox (Marketer context and decisions): a few ranked decisions or a justified hold. */
export default function Decisions({ go }) {
  const q = useTool("decisions.inbox", { show_decided: true });
  const [msg, setMsg] = useState(null);
  const act = async (id, decision) => { setMsg(await tool("decisions.decide", { id, decision })); q.reload(); };
  return (
    <Loader q={q}>{(d) => {
      const open = d.decide;
      const decided = [...d.decide, ...d.watch].filter((c) => c.status !== "open");
      const watch = d.watch.filter((c) => c.status === "open");
      return (<>
        <Headline>{d.headline}</Headline>
        <p className="muted">Ranked by money at stake over the last 14 days, across marketing, finance and product. Doing a budget or pause item adds it to the approvals queue; nothing is applied to any platform, bank or supplier.</p>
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
        {decided.length > 0 && <Card title="Decided">
          <Table cols={[{ k: "title", f: "label" }, { k: "status", f: (v) => <Tag tone={v === "accepted" ? "good" : "warn"}>{v}</Tag> },
            { k: "id", label: "", f: (v) => <button className="ghost" onClick={(e) => { e.stopPropagation(); act(v, "reopen"); }}>Reopen</button> }]} rows={decided} />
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
