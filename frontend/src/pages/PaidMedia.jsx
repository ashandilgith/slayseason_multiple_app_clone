import { useState } from "react";
import { Card, Headline, Kpis, Line, Loader, Select, Table, Tag, f, useTool } from "../ui.jsx";

/** Paid Media V1 (Leo, 9 Dec): store sales beside each platform's own claims, coverage marked, a campaign traced daily. */
export default function PaidMedia() {
  const [month, setMonth] = useState("");
  const [model, setModel] = useState("last_click");
  const [camp, setCamp] = useState("");
  const q = useTool("paid.monthly", { month: month || null, model });
  const cq = useTool("paid.campaigns", { month: month || null });
  const tq = useTool("paid.campaign_trace", { campaign_id: camp ? Number(camp) : null, month: month || null });
  return (
    <Loader q={q}>{(d) => (<>
      <div className="filters">
        <Select label="Month" value={d.month} onChange={(v) => { setMonth(v); setCamp(""); }} options={d.months} />
        <Select label="Store credit model" value={d.credit.model} onChange={setModel} options={Object.entries(d.models).map(([k, v]) => [k, v.split(":")[0]])} />
      </div>
      <Headline>{d.headline}</Headline>
      <Kpis items={[{ label: "Shopify net sales (the store's own)", value: d.store.shopify_net_sales, f: "money" }, { label: "Shopify orders", value: d.store.shopify_orders },
        { label: "Platform claims, all platforms (not sales)", value: d.platform_claims.sum_of_reported_value, f: "money", sub: `${d.platform_claims.times_store_sales}x store sales, overlapping` }]} />
      <Card title="What each platform reports (kept separate; never added to store sales)">
        <Table cols={[{ k: "platform", f: "label" }, { k: "spend", f: "money" }, { k: "reported_purchases", label: "Reported purchases", f: "num" }, { k: "reported_value", label: "Reported value", f: "money" },
          { k: "days_with_spend", label: "Days with spend", f: "num" }, { k: "days_not_reported", label: "Days not reported", f: "num" },
          { k: "coverage_pct", label: "Coverage", f: (v, r) => <Tag tone={r.complete ? "good" : "bad"}>{`${v}%`}</Tag> },
          { k: "cpa", label: "CPA", f: (v, r) => (r.complete ? f.money(v) : <span className="muted">withheld</span>) },
          { k: "roas", label: "ROAS", f: (v, r) => (r.complete ? f.x(v) : <span className="muted">withheld</span>) }]} rows={d.platforms} />
        {d.platforms.filter((p) => !p.complete).map((p) => <div key={p.platform} className="note">{p.platform}: {p.withheld} ({p.missing_dates.join(", ")}).</div>)}
        <p className="muted">{d.platform_claims.note}</p>
      </Card>
      <Card title={`Store channel credit · ${d.credit.model_name}`}>
        <Table cols={[{ k: "channel", f: "label" }, { k: "orders", label: "Credited orders", f: "num" }, { k: "revenue", label: "Credited store revenue", f: "money" }]} rows={d.credit.rows} />
        {d.credit.coverage && <p className="muted">{d.credit.coverage.orders} Shopify orders; {d.credit.coverage.unattributed_orders} without a click in the 7-day window are left uncredited.</p>}
      </Card>
      <Loader q={cq}>{(c) => (
        <Card title="Trace a campaign day by day">
          <div className="filters"><Select label="Campaign" value={camp} onChange={setCamp} options={[["", "Pick a campaign"], ...c.rows.map((r) => [String(r.id), `${r.platform} · ${r.name}${r.complete ? "" : " (days not reported)"}`])]} /></div>
          {camp && <Loader q={tq}>{(t) => (<>
            <Headline>{t.headline}</Headline>
            <Line data={t.rows} x="date" series={[{ k: "spend", label: "Spend", color: "#E4572E", f: "money" }, { k: "reported_value", label: "Platform-reported value", color: "#3A86FF", f: "money" }, { k: "store_tagged_revenue", label: "Store revenue tagged to it", color: "#17BEBB", f: "money" }]} />
            <Table cols={[{ k: "date", f: "label" }, { k: "spend", f: "money" }, { k: "impressions", f: "num" }, { k: "clicks", f: "num" },
              { k: "reported_purchases", label: "Reported purchases", f: (v, r) => (r.status === "reported" ? f.num(v) : <Tag tone="bad">not reported</Tag>) },
              { k: "reported_value", label: "Reported value", f: "money" }, { k: "cpa", label: "CPA", f: "money" },
              { k: "store_tagged_orders", label: "Store orders tagged", f: "num" }, { k: "store_tagged_revenue", label: "Store revenue tagged", f: "money" }]} rows={t.rows} />
          </>)}</Loader>}
        </Card>
      )}</Loader>
    </>)}</Loader>
  );
}
