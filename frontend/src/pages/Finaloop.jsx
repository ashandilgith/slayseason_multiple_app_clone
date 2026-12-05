import { useState } from "react";
import { Bars, Btn, Card, Headline, Kpis, Line, Loader, Select, Table, Tabs, Tag, f, tool, useTool } from "../ui.jsx";

const KPI = { net_revenue: ["Net revenue", "money"], gross_profit: ["Gross profit", "money"], gross_margin_pct: ["Gross margin", "pct"], contribution_margin: ["Contribution margin", "money"], contribution_margin_pct: ["Contribution %", "pct"], operating_profit: ["Operating profit", "money"], orders: ["Orders", "num"] };

function Dashboard() {
  const q = useTool("finaloop.dashboard");
  return (
    <Loader q={q}>{(d) => (
      <>
        <Headline>{d.headline}</Headline>
        <Kpis items={[...d.kpis.map((k) => ({ label: KPI[k.key][0], f: KPI[k.key][1], value: k.value, change: k.change_pct })), { label: "Cash", f: "money", value: d.cash }, { label: "Inventory at cost", f: "money", value: d.inventory }]} />
        <Card title="Net revenue and contribution per day"><Line data={d.daily} x="date" height={220} series={[{ k: "net_revenue", label: "Net revenue", color: "var(--accent)", f: "money" }, { k: "contribution", label: "Contribution after ads", color: "var(--good)", f: "money" }]} /></Card>
      </>
    )}</Loader>
  );
}

const LADDER = [["gross_sales", "Gross sales"], ["discounts", "Discounts"], ["refunds", "Refunds"], ["shipping_income", "Shipping income"], ["net_revenue", "Net revenue", 1], ["cogs", "Cost of goods (FIFO)"], ["gross_profit", "Gross profit", 1], ["gross_margin_pct", "Gross margin", 2], ["fulfilment", "Fulfilment"], ["merchant_fees", "Merchant and marketplace fees"], ["contribution_after_fulfilment", "Contribution after fulfilment", 1], ["ad_spend", "Ad spend"], ["contribution_margin", "Contribution margin", 1], ["contribution_margin_pct", "Contribution margin %", 2], ["operating_expenses_total", "Operating expenses"], ["operating_profit", "Operating profit", 1], ["operating_margin_pct", "Operating margin", 2]];

function Pnl() {
  const [by, setBy] = useState("month");
  const q = useTool("finaloop.pnl", { by });
  const csv = async () => {
    const r = await tool("finaloop.export_csv");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([r.csv], { type: "text/csv" }));
    a.download = r.filename;
    a.click();
  };
  return (
    <>
      <div className="filters"><Select label="Columns" value={by} onChange={setBy} options={[["month", "By month"], ["channel", "By channel"], ["total", "Total only"]]} /><Btn onClick={csv}>Export CSV</Btn></div>
      <Loader q={q}>{(d) => {
        const cols = Object.keys(d.columns);
        const cell = (p, k, kind) => (kind === 2 ? f.pct(p[k]) : f.money(p[k]));
        return (
          <>
            <Headline>{d.headline}</Headline>
            <Card>
              <div className="tablewrap"><table className="pnl">
                <thead><tr><th></th>{cols.map((c) => <th key={c} className="r">{f.label(c)}</th>)}<th className="r">Total</th></tr></thead>
                <tbody>{LADDER.map(([k, label, kind]) => (
                  <tr key={k} className={kind === 1 ? "sub" : kind === 2 ? "ratio" : ""}>
                    <td>{label}</td>
                    {cols.map((c) => <td key={c} className={`r ${d.columns[c][k] < 0 && kind !== 2 ? "neg" : ""}`}>{cell(d.columns[c], k, kind)}</td>)}
                    <td className={`r ${d.total[k] < 0 && kind !== 2 ? "neg" : ""}`}>{cell(d.total, k, kind)}</td>
                  </tr>))}</tbody>
              </table></div>
              <p className="muted">{d.note}</p>
            </Card>
            <div className="two">
              <Card title="Ad spend by platform"><Bars rows={Object.entries(d.total.ad_spend_by_platform).map(([k, v]) => ({ k, v }))} label="k" value="v" fmtv="money" /></Card>
              <Card title="Operating expenses"><Bars rows={Object.entries(d.total.operating_expenses).map(([k, v]) => ({ k, v: -v }))} label="k" value="v" fmtv="money" color="var(--c2)" /></Card>
            </div>
          </>
        );
      }}</Loader>
    </>
  );
}

function Products() {
  const [g, setG] = useState("sku");
  const q = useTool("finaloop.sku_margins", { group_by: g });
  return (
    <>
      <div className="filters"><Select label="Group by" value={g} onChange={setG} options={[["sku", "SKU"], ["family", "Product"], ["variant", "Size"]]} /></div>
      <Loader q={q}>{(d) => (
        <>
          <Headline>{d.headline}</Headline>
          <div className="two">
            <Card title="Contribution"><Bars rows={d.rows} label="key" value="contribution" fmtv="money" color="var(--good)" /></Card>
            <Card title="Contribution per unit"><Bars rows={d.rows} label="key" value="contribution_per_unit" fmtv="money" /></Card>
          </div>
          <Card><Table cols={[{ k: "key", label: g, f: "label" }, { k: "variant", f: "label" }, { k: "units", f: "num" }, { k: "net_revenue", f: "money" }, { k: "cogs", label: "COGS", f: "money" }, { k: "gross_margin_pct", label: "Gross margin", f: "pct" }, { k: "fulfilment_and_fees", f: "money" }, { k: "ad_spend", f: "money" }, { k: "contribution", f: "money" }, { k: "contribution_margin_pct", label: "Margin", f: "pct" }, { k: "refund_rate_pct", label: "Refunds", f: "pct" }]} rows={d.rows} />
            <p className="muted">Ad spend follows each ad's own store-tracked sales mix. {f.money(d.unallocated_ad_spend)} of spend had no tracked order and is not allocated.</p></Card>
        </>
      )}</Loader>
    </>
  );
}

const tone = (s) => (s === "ok" ? "good" : s === "overstocked" ? "warn" : "bad");

function Inventory() {
  const q = useTool("finaloop.inventory", {}, false);
  return (
    <Loader q={q}>{(d) => (
      <>
        <Headline>{d.headline}</Headline>
        <Card title="Stock"><Table cols={[{ k: "sku", f: "label" }, { k: "title", f: "label" }, { k: "variant", f: "label" }, { k: "on_hand", f: "num" }, { k: "inventory_value", label: "Value", f: "money" }, { k: "avg_unit_cost", label: "Unit cost", f: "money" }, { k: "sold_per_day_28d", label: "Sold/day", f: "num" }, { k: "days_of_cover", label: "Cover (days)", f: "num" }, { k: "incoming_units", label: "Incoming", f: "num" }, { k: "next_eta", label: "ETA", f: "label" }, { k: "status", f: (s) => <Tag tone={tone(s)}>{s}</Tag> }]} rows={d.rows} /></Card>
        <Card title="Purchase orders"><Table cols={[{ k: "id", label: "PO", f: "label" }, { k: "sku", f: "label" }, { k: "qty", f: "num" }, { k: "unit_cost", f: "money" }, { k: "ordered", f: "label" }, { k: "eta", f: "label" }, { k: "status", f: (s) => <Tag tone={s === "received" ? "good" : "warn"}>{s}</Tag> }]} rows={d.purchase_orders} /></Card>
      </>
    )}</Loader>
  );
}

function Balance() {
  const b = useTool("finaloop.balance_sheet", {}, false);
  const c = useTool("finaloop.cash_flow");
  const rows = (o) => Object.entries(o).map(([k, v]) => ({ k, v }));
  return (
    <>
      <Loader q={b}>{(d) => (
        <>
          <Headline>{d.headline} (as of {d.as_of})</Headline>
          <div className="three">
            <Card title="Assets"><Table cols={[{ k: "k", label: "Line", f: "label" }, { k: "v", label: "Amount", f: "money" }]} rows={rows(d.assets)} /></Card>
            <Card title="Liabilities"><Table cols={[{ k: "k", label: "Line", f: "label" }, { k: "v", label: "Amount", f: "money" }]} rows={rows(d.liabilities)} /></Card>
            <Card title="Equity"><Kpis items={[{ label: "Balancing figure", f: "money", value: d.equity }]} /><p className="muted">{d.note}</p></Card>
          </div>
        </>
      )}</Loader>
      <Loader q={c}>{(d) => {
        const months = Object.keys(d.months);
        const cats = [...new Set(months.flatMap((m) => Object.keys(d.months[m])))];
        return (
          <Card title="Cash flow from the bank feed">
            <Headline>{d.headline}</Headline>
            <div className="tablewrap"><table className="pnl">
              <thead><tr><th>Category</th>{months.map((m) => <th key={m} className="r">{m}</th>)}</tr></thead>
              <tbody>
                {cats.map((cat) => <tr key={cat}><td>{cat}</td>{months.map((m) => <td key={m} className={`r ${(d.months[m][cat] || 0) < 0 ? "neg" : ""}`}>{f.money(d.months[m][cat] || 0)}</td>)}</tr>)}
                <tr className="sub"><td>Net change in cash</td>{months.map((m) => <td key={m} className="r">{f.money(d.net_by_month[m])}</td>)}</tr>
              </tbody>
            </table></div>
          </Card>
        );
      }}</Loader>
    </>
  );
}

function Recon() {
  const q = useTool("finaloop.reconciliation");
  const t = { matched: "good", pending: "warn", missing: "bad", short: "bad" };
  return (
    <Loader q={q}>{(d) => (
      <>
        <Headline>{d.headline}</Headline>
        <Kpis items={[{ label: "Payouts matched", f: "pct", value: d.matched_pct }, { label: "Open issues", value: d.issues.length }]} />
        <Card><Table cols={[{ k: "sales_date", f: "label" }, { k: "expected", label: "Sales net of fees", f: "money" }, { k: "payout", label: "Bank payout", f: "money" }, { k: "payout_date", f: "label" }, { k: "difference", f: "money" }, { k: "status", f: (s) => <Tag tone={t[s]}>{s}</Tag> }]} rows={[...d.rows].reverse()} /></Card>
      </>
    )}</Loader>
  );
}

function Bank() {
  const [review, setReview] = useState(true);
  const q = useTool("finaloop.transactions", { needs_review: review }, false);
  const [pick, setPick] = useState({});
  return (
    <>
      <div className="filters"><label className="check"><input type="checkbox" checked={review} onChange={(e) => setReview(e.target.checked)} /> Only lines that need a category</label></div>
      <Loader q={q}>{(d) => (
        <>
          <Headline>{d.headline}</Headline>
          <Card><Table cols={[{ k: "date", f: "label" }, { k: "account", f: "label" }, { k: "description", f: "label" }, { k: "amount", f: "money" },
            { k: "category", f: (c, r) => c ? <Tag>{c}</Tag> : (
              <span className="inline">
                <select value={pick[r.id] ?? r.suggested ?? ""} onChange={(e) => setPick({ ...pick, [r.id]: e.target.value })}><option value="">Choose…</option>{d.categories.map((x) => <option key={x}>{x}</option>)}</select>
                <Btn disabled={!(pick[r.id] ?? r.suggested)} onClick={async () => { await tool("finaloop.categorise", { txn_id: r.id, category: pick[r.id] ?? r.suggested }); q.reload(); }}>File</Btn>
                {r.suggested && !pick[r.id] && <small className="muted">suggested</small>}
              </span>) }]} rows={d.rows} /></Card>
        </>
      )}</Loader>
    </>
  );
}

const TABS = ["Dashboard", "P&L", "Products", "Inventory", "Balance and cash", "Reconciliation", "Bank feed"];

export default function Finaloop({ only }) {
  const tabs = only || TABS;
  const [tab, setTab] = useState(tabs[0]);
  return (
    <>
      {tabs.length > 1 && <Tabs tabs={tabs} value={tab} onChange={setTab} />}
      {tab === "Dashboard" && <Dashboard />}
      {tab === "P&L" && <Pnl />}
      {tab === "Products" && <Products />}
      {tab === "Inventory" && <Inventory />}
      {tab === "Balance and cash" && <Balance />}
      {tab === "Reconciliation" && <Recon />}
      {tab === "Bank feed" && <Bank />}
    </>
  );
}
