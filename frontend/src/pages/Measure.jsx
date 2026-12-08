import { useState } from "react";
import { Bars, Btn, Card, Drawer, Headline, Kpis, Line, Loader, Select, Table, Tag, f, tool, useTool } from "../ui.jsx";
import { Stat } from "./Insights.jsx";

const kindOf = (k) => (k === "pct" ? "pct" : k === "x" ? "x" : k === "money" ? "money" : "num");
const Unknown = ({ d }) => (d.unknown ? <div className="note">{d.unknown}</div> : null);

/** Summary board (Triple Whale): pinned tiles, edit to choose and order them. */
function Board() {
  const [name, setName] = useState("Main");
  const q = useTool("measure.board", { board: name });
  const [edit, setEdit] = useState(false);
  const [pins, setPins] = useState(null);
  const [newName, setNewName] = useState("");
  return (
    <Loader q={q}>{(d) => {
      const cur = pins || d.pinned.map((t) => t.key);
      const all = [...d.pinned, ...d.available];
      return (
        <>
          <div className="filters">
            <Select label="Board" value={d.board} onChange={(v) => { setName(v); setEdit(false); setPins(null); }} options={d.boards} />
            {!edit ? <><Btn onClick={() => { setPins(d.pinned.map((t) => t.key)); setEdit(true); }}>Edit board</Btn>
              <label className="select"><span>New board</span><input value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="e.g. Founder" /></label>
              <Btn disabled={!newName.trim()} onClick={async () => { await tool("measure.board_save", { board: newName.trim(), pins: JSON.stringify(d.pinned.map((t) => t.key)) }); setName(newName.trim()); setNewName(""); q.reload(); }}>Create</Btn>
              {d.boards.length > 1 && <Btn onClick={async () => { await tool("measure.board_save", { board: d.board, delete: true }); setName("Main"); q.reload(); }}>Delete this board</Btn>}</> : (
              <><Btn kind="primary" onClick={async () => { await tool("measure.board_save", { board: d.board, pins: JSON.stringify(cur) }); setEdit(false); setPins(null); q.reload(); }}>Save board</Btn>
                <Btn onClick={() => { setEdit(false); setPins(null); }}>Cancel</Btn></>)}
          </div>
          <Headline>{d.headline}</Headline>
          {edit ? (
            <Card title="Tiles on the board (tick to pin, arrows to reorder)">
              {all.map((t) => {
                const i = cur.indexOf(t.key);
                return (
                  <div key={t.key} className="check">
                    <label><input type="checkbox" checked={i >= 0} onChange={(e) => setPins(e.target.checked ? [...cur, t.key] : cur.filter((k) => k !== t.key))} /> {t.label}</label>
                    {i >= 0 && <span> <button className="ghost" disabled={i === 0} onClick={() => { const n = [...cur]; [n[i - 1], n[i]] = [n[i], n[i - 1]]; setPins(n); }}>↑</button>
                      <button className="ghost" disabled={i === cur.length - 1} onClick={() => { const n = [...cur]; [n[i + 1], n[i]] = [n[i], n[i + 1]]; setPins(n); }}>↓</button></span>}
                  </div>);
              })}
            </Card>
          ) : (
            <div className="stats">{d.pinned.map((t) => <Stat key={t.key} c={{ ...t, kind: kindOf(t.kind), note: "", low_good: ["ad_spend", "ncpa", "refunds", "meta_spend", "google_spend", "tiktok_spend"].includes(t.key) }} />)}</div>
          )}
          <p className="muted">Compared with the same number of days before ({d.previous_window[0]} to {d.previous_window[1]}).</p>
        </>
      );
    }}</Loader>
  );
}

/** Metrics explorer (Northbeam): two metrics on one chart, with the relationship explained in words every time. */
function Explorer() {
  const [x, setX] = useState("meta_spend");
  const [y, setY] = useState("net_sales");
  const q = useTool("measure.metrics_explorer", { x, y });
  return (
    <Loader q={q}>{(d) => {
      const opts = d.catalogue.map((c) => [c.key, c.label]);
      return (
        <>
          <div className="filters">
            <Select label="Metric 1 (blue)" value={x} onChange={setX} options={opts} />
            <Select label="Metric 2 (orange)" value={y} onChange={setY} options={opts} />
          </div>
          <Headline>{d.headline}</Headline>
          {d.series && <Card title={`${d.x.label} and ${d.y.label}, by day (each on its own scale)`}>
            <Line data={d.series} x="date" independent series={[{ k: "x", label: d.x.label, color: "#3A86FF", f: kindOf(d.x.kind) }, { k: "y", label: d.y.label, color: "#E4572E", f: kindOf(d.y.kind) }]} height={220} />
          </Card>}
          <Card title="What this means"><p className="copy">{d.explanation}</p></Card>
          {d.series && <div className="two">
            <Card title="Each day as a point"><Scatter pts={d.series} xl={d.x.label} yl={d.y.label} /></Card>
            <Card title="Delay: correlation when metric 2 is read later"><Table cols={[{ k: "lag_days", label: "Days later", f: "num" }, { k: "r", label: "Correlation", f: "num" }]} rows={d.lags} /></Card>
          </div>}
        </>
      );
    }}</Loader>
  );
}

function Scatter({ pts, xl, yl }) {
  const p = pts.filter((d) => d.x != null && d.y != null);
  if (p.length < 2) return <div className="note">Not enough days.</div>;
  const W = 420, H = 240, P = 30;
  const [x0, x1] = [Math.min(...p.map((d) => d.x)), Math.max(...p.map((d) => d.x))];
  const [y0, y1] = [Math.min(...p.map((d) => d.y)), Math.max(...p.map((d) => d.y))];
  const X = (v) => P + ((v - x0) * (W - 2 * P)) / (x1 - x0 || 1), Y = (v) => H - P - ((v - y0) * (H - 2 * P)) / (y1 - y0 || 1);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%" }} role="img" aria-label={`${yl} against ${xl}`}>
      <line x1={P} x2={W - P} y1={H - P} y2={H - P} stroke="var(--line)" /><line x1={P} x2={P} y1={P / 2} y2={H - P} stroke="var(--line)" />
      {p.map((d, i) => <circle key={i} cx={X(d.x)} cy={Y(d.y)} r="3.2" fill="#E4572E" fillOpacity="0.6"><title>{`${d.date}: ${d.x} / ${d.y}`}</title></circle>)}
      <text x={W - P} y={H - 8} textAnchor="end" className="ax">{xl} →</text>
      <text x={P + 4} y={P / 2 + 8} className="ax">↑ {yl}</text>
    </svg>
  );
}

const MODEL_OPTS = [["linear", "Linear (clicks)"], ["last_click", "Last click"], ["first_click", "First click"], ["position", "Position-based 40/20/40"],
  ["time_decay", "Time decay"], ["clicks_views", "Clicks + 1-day views"], ["platform", "Platform-reported"]];

/** Attribution (Triple Whale + Northbeam): switch model, level and window; compare models side by side. */
function Attribution() {
  const [model, setModel] = useState("linear");
  const [level, setLevel] = useState("channel");
  const [win, setWin] = useState("7");
  const q = useTool("measure.attribution", { model, level, window_days: Number(win), compare: level === "channel" });
  return (
    <>
      <div className="filters">
        <Select label="Model" value={model} onChange={setModel} options={MODEL_OPTS} />
        <Select label="Level" value={level} onChange={setLevel} options={[["channel", "Channel"], ["campaign", "Campaign"], ["ad", "Ad"]]} />
        <Select label="Click window" value={win} onChange={setWin} options={[["1", "1 day"], ["7", "7 days"], ["14", "14 days"], ["28", "28 days"]]} />
      </div>
      <Loader q={q}>{(d) => (
        <>
          <Unknown d={d} />
          <Headline>{d.headline}</Headline>
          {d.model_description && <p className="muted">{d.model_description}. {d.note}</p>}
          {d.coverage && <Kpis items={[{ label: "Shopify orders", value: d.coverage.orders }, { label: "With a tracked visit in the window", value: d.coverage.pct, f: "pct" },
            { label: "Unattributed revenue", value: d.coverage.unattributed_revenue, f: "money" }]} />}
          <Card title={`Credit by ${level}`}>
            <Table initialSort={{ k: "revenue", desc: true }} cols={[{ k: "key", label: level, f: "label" }, { k: "spend", f: "money" }, { k: "orders", label: "Credited orders", f: "num" },
              { k: "revenue", label: "Credited revenue", f: "money" }, { k: "roas", label: "ROAS", f: "x" }, { k: "cpa", label: "CPA", f: "money" },
              { k: "new_customer_orders", label: "New-customer orders", f: "num" }, { k: "nc_roas", label: "New-customer ROAS", f: "x" },
              { k: "platform_claimed_orders", label: "Platform claims", f: "num" }, { k: "platform_roas", label: "Platform ROAS", f: "x" }]} rows={d.rows} />
          </Card>
          {d.comparison && <Card title="Same orders, every model: credited revenue by channel">
            <Table cols={[{ k: "key", label: "Channel", f: "label" }, ...Object.keys(d.models).map((m) => ({ k: m, label: MODEL_OPTS.find((o) => o[0] === m)?.[1] || m, f: "money" }))]} rows={d.comparison} />
          </Card>}
        </>
      )}</Loader>
    </>
  );
}

function Journeys() {
  const q = useTool("measure.journeys");
  const [one, setOne] = useState(null);
  return (
    <Loader q={q}>{(d) => (
      <>
        <Unknown d={d} />
        <Headline>{d.headline}</Headline>
        {d.touches && <>
          <div className="two">
            <Card title="Touches before the order"><Bars rows={d.touches} label="touches" value="orders" sub={(r) => `${r.pct}%`} /></Card>
            <Card title="Days from first touch to purchase"><Bars rows={d.days_to_convert} label="bucket" value="orders" sub={(r) => `${r.pct}%`} /></Card>
          </div>
          <Card title="Most common paths"><Table cols={[{ k: "path", f: "label" }, { k: "orders", f: "num" }, { k: "revenue", f: "money" }]} rows={d.top_paths} /></Card>
          <Card title="Recent orders and their path (click one)"><Table onRow={async (r) => setOne(await tool("measure.journeys", { order_id: r.order_id }))}
            cols={[{ k: "order_id", label: "Order", f: "label" }, { k: "date", f: "label" }, { k: "revenue", f: "money" }, { k: "path", f: "label" }]} rows={d.recent} /></Card>
        </>}
        {one && <Drawer title={`Order ${one.order.id}`} onClose={() => setOne(null)}>
          <Headline>{one.headline}</Headline>
          <Table cols={[{ k: "seq", label: "#", f: "num" }, { k: "date", f: "label" }, { k: "channel", f: "label" }, { k: "platform", f: "label" }, { k: "campaign", f: "label" }, { k: "ad_name", label: "Ad", f: "label" }, { k: "kind", f: "label" }]} rows={one.touchpoints} />
          <p className="muted">Customer {one.customer_id} · {one.order.new_customer ? "first order" : "returning"} · {f.money(one.order.rev)}</p>
        </Drawer>}
      </>
    )}</Loader>
  );
}

function Cohorts() {
  const [by, setBy] = useState("month");
  const q = useTool("measure.cohorts", { by }, false);
  return (
    <>
      <div className="filters"><Select label="Group customers by" value={by} onChange={setBy} options={[["month", "Month of first order"], ["channel", "First channel"]]} /></div>
      <Loader q={q}>{(d) => (<>
        <Unknown d={d} />
        <Headline>{d.headline}</Headline>
        <Card title="Lifetime value per customer and repeat rate"><Table cols={[{ k: "cohort", f: "label" }, { k: "customers", f: "num" }, { k: "orders_per_customer", label: "Orders each", f: "num" },
          { k: "ltv_first_order", label: "First order", f: "money" }, { k: "ltv_30d", label: "LTV 30 days", f: "money" }, { k: "ltv_60d", label: "LTV 60 days", f: "money" }, { k: "ltv_90d", label: "LTV 90 days", f: "money" },
          { k: "repeat_30d_pct", label: "Repeat in 30d", f: "pct" }, { k: "repeat_60d_pct", label: "Repeat in 60d", f: "pct" }, { k: "repeat_90d_pct", label: "Repeat in 90d", f: "pct" }]} rows={d.rows} /></Card>
        {d.note && <p className="muted">{d.note}</p>}
      </>)}</Loader>
    </>
  );
}

function Products() {
  const [level, setLevel] = useState("family");
  const q = useTool("measure.product_analytics", { level });
  return (
    <>
      <div className="filters"><Select label="Level" value={level} onChange={setLevel} options={[["family", "Product family"], ["sku", "SKU"]]} /></div>
      <Loader q={q}>{(d) => (<>
        <Headline>{d.headline}</Headline>
        <Table initialSort={{ k: "revenue", desc: true }} cols={[{ k: "key", label: level === "sku" ? "SKU" : "Product", f: "label" }, { k: "orders", f: "num" }, { k: "units", f: "num" }, { k: "revenue", f: "money" },
          { k: "new_customer_pct", label: "Bought by new customers", f: "pct" }, { k: "repeat_rate_pct", label: "Buyers who came back", f: "pct" },
          { k: "ad_spend", label: "Spend on its ads", f: "money" }, { k: "ad_store_roas", label: "Its ads' store ROAS", f: "x" }, { k: "ad_store_cpa", label: "Its ads' CPA", f: "money" }]} rows={d.rows} />
      </>)}</Loader>
    </>
  );
}

function Benchmarks() {
  const [level, setLevel] = useState("campaign");
  const q = useTool("measure.benchmarks", { level });
  const tone = { "above target": "good", "near target": "warn", "below target": "bad", "no orders": "bad" };
  return (
    <>
      <div className="filters"><Select label="Level" value={level} onChange={setLevel} options={[["campaign", "Campaign"], ["ad", "Ad"]]} /></div>
      <Loader q={q}>{(d) => (<>
        <Headline>{d.headline}</Headline>
        <p className="muted">Targets: break-even ROAS {d.targets.breakeven_roas}x, target CPA {f.money(d.targets.target_cpa)} (from Marketing › goals).</p>
        <Table cols={[{ k: "key", label: level, f: "label" }, { k: "spend", f: "money" }, { k: "store_roas", label: "Store ROAS", f: "x" }, { k: "target_roas", label: "Target", f: "x" },
          { k: "store_cpa", label: "Store CPA", f: "money" }, { k: "target_cpa", label: "Target CPA", f: "money" }, { k: "contribution", f: "money" },
          { k: "status", f: (v) => <Tag tone={tone[v]}>{v}</Tag> }]} rows={d.rows} />
      </>)}</Loader>
    </>
  );
}

function Survey() {
  const q = useTool("measure.survey");
  return (
    <Loader q={q}>{(d) => (<>
      <Unknown d={d} />
      <Headline>{d.headline}</Headline>
      {d.rows?.length > 0 && <>
        <Kpis items={[{ label: "Answers", value: d.responses }, { label: "Response rate", value: d.response_rate_pct, f: "pct" }, { label: "Sources no click can track", value: d.untracked_pct, f: "pct" }]} />
        <div className="two">
          <Card title="How did you hear about us?"><Bars rows={d.rows} label="answer" value="responses" sub={(r) => `${r.pct}%${r.first_click_agrees_pct != null ? ` · first click agrees ${r.first_click_agrees_pct}%` : " · not trackable"}`} /></Card>
          <Card title="First click the pixel saw, same orders"><Bars rows={d.first_click} label="channel" value="responses" sub={(r) => `${r.pct}%`} /></Card>
        </div>
        <p className="muted">{d.note}</p>
      </>}
    </>)}</Loader>
  );
}

function Mix() {
  const [carry, setCarry] = useState("0.5");
  const q = useTool("measure.mix", { carryover: Number(carry) });
  return (
    <>
      <div className="filters"><Select label="Carry-over to the next day" value={carry} onChange={setCarry} options={["0", "0.3", "0.5", "0.7"]} /></div>
      <Loader q={q}>{(d) => (<>
        <Headline>{d.headline}</Headline>
        {d.rows && <>
          <Kpis items={[{ label: "Days modelled", value: d.days }, { label: "Sales explained (R²)", value: Math.round(d.r_squared * 100), f: "pct" }, { label: "Baseline (sales without ads)", value: d.baseline_sales, f: "money", sub: `${d.baseline_pct}% of sales` }]} />
          <Card title="Estimated contribution per platform"><Table cols={[{ k: "platform", f: "label" }, { k: "spend", f: "money" }, { k: "estimated_sales", label: "Estimated sales from it", f: "money" },
            { k: "estimated_return_per_dollar", label: "Return per $1", f: "x" }, { k: "share_of_sales_pct", label: "Share of sales", f: "pct" }]} rows={d.rows} /></Card>
          {d.shift && <div className="note">{d.shift.text}</div>}
          <Card title="Read this before acting">{d.caveats.map((c) => <p key={c} className="copy">{c}</p>)}</Card>
        </>}
      </>)}</Loader>
    </>
  );
}

function Alerts() {
  const q = useTool("measure.alerts", {}, false);
  const a = useTool("measure.automations", {}, false);
  const [form, setForm] = useState({ metric: "mer", op: "below", threshold: "2", window_days: "7" });
  const [auto, setAuto] = useState({ report: "weekly_recap", cadence: "weekly", day: "Monday" });
  const [ran, setRan] = useState(null);
  return (
    <>
      <Loader q={q}>{(d) => (<>
        <Headline>{d.headline}</Headline>
        <Card title="Alert rules">
          <Table cols={[{ k: "name", f: "label" }, { k: "rule", f: "label" }, { k: "value", label: "Latest", f: "num" }, { k: "change_pct", label: "Change", f: "signed" },
            { k: "fired", label: "Status", f: (v) => <Tag tone={v ? "bad" : "good"}>{v ? "firing" : "ok"}</Tag> },
            { k: "id", label: "", f: (v) => <button className="ghost" onClick={async (e) => { e.stopPropagation(); await tool("measure.alert_save", { id: v, delete: true }); q.reload(); }}>Delete</button> }]} rows={d.rules} />
          <div className="filters">
            <Select label="Metric" value={form.metric} onChange={(v) => setForm({ ...form, metric: v })} options={Object.entries(d.metrics)} />
            <Select label="When it" value={form.op} onChange={(v) => setForm({ ...form, op: v })} options={Object.entries(d.ops)} />
            <label className="select"><span>Threshold</span><input value={form.threshold} onChange={(e) => setForm({ ...form, threshold: e.target.value })} /></label>
            <Select label="Over" value={form.window_days} onChange={(v) => setForm({ ...form, window_days: v })} options={[["1", "1 day"], ["3", "3 days"], ["7", "7 days"], ["14", "14 days"]]} />
            <Btn kind="primary" onClick={async () => { await tool("measure.alert_save", { ...form, threshold: Number(form.threshold), window_days: Number(form.window_days) }); q.reload(); }}>Add rule</Btn>
          </div>
        </Card>
      </>)}</Loader>
      <Loader q={a}>{(d) => (
        <Card title="Scheduled reports">
          <Table cols={[{ k: "name", f: "label" }, { k: "report_name", label: "Report", f: "label" }, { k: "cadence", f: "label" }, { k: "day", f: "label" }, { k: "next_run", label: "Next run", f: "label" },
            { k: "id", label: "", f: (v) => <button className="ghost" onClick={async (e) => { e.stopPropagation(); setRan(await tool("measure.automation_run", { id: v })); }}>Run now</button> }]} rows={d.rows} />
          <div className="filters">
            <Select label="Report" value={auto.report} onChange={(v) => setAuto({ ...auto, report: v })} options={Object.entries(d.reports)} />
            <Select label="Cadence" value={auto.cadence} onChange={(v) => setAuto({ ...auto, cadence: v })} options={["daily", "weekly", "monthly"]} />
            {auto.cadence === "weekly" && <Select label="Day" value={auto.day} onChange={(v) => setAuto({ ...auto, day: v })} options={["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]} />}
            <Btn kind="primary" onClick={async () => { await tool("measure.automation_save", auto); a.reload(); }}>Add schedule</Btn>
          </div>
          <p className="muted">{d.headline}. "Run now" shows the report here.</p>
          {ran && <div className="note">{ran.headline}</div>}
        </Card>
      )}</Loader>
    </>
  );
}

export const MEASURE_TABS = { "Summary board": Board, Attribution, "Customer journeys": Journeys, "Metrics explorer": Explorer, "Cohorts & LTV": Cohorts,
  "Product analytics": Products, "Profit benchmarks": Benchmarks, "Post-purchase survey": Survey, "Marketing mix": Mix, "Alerts & schedules": Alerts };
