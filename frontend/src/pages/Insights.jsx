import { useState } from "react";
import { Card, Headline, Line, Loader, Select, Table, f, useTool } from "../ui.jsx";

const AREAS = [["", "All areas"], ["finance", "Finance"], ["products", "Products and stock"], ["paid_media", "Paid media"], ["creatives", "Creatives"], ["competitors", "Competitors"], ["storefront", "Storefront"]];
const GO = { finance: "finance", products: "products", paid_media: "paid-media", creatives: "creatives", competitors: "competitors", storefront: "data" };
const KIND = { risk: "Risk", opportunity: "Opportunity", info: "Observation" };

export function Spark({ data, color = "var(--accent)" }) {
  if (!data || data.length < 2) return null;
  const lo = Math.min(...data), hi = Math.max(...data), W = 240, H = 34;
  const pts = data.map((v, i) => `${(i * W) / (data.length - 1)},${H - 3 - ((v - lo) * (H - 6)) / (hi - lo || 1)}`).join(" ");
  return <svg className="spark" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" aria-hidden="true"><polyline fill="none" stroke={color} strokeWidth="1.6" points={pts} /></svg>;
}

export function Stat({ c, color, onClick }) {
  const good = c.change_pct == null ? null : (c.change_pct >= 0) !== !!c.low_good;
  return (
    <div className={`stat ${onClick ? "click" : ""}`} onClick={onClick}>
      <span className="sl">{c.label}</span>
      <strong>{c.value == null ? "Unavailable" : f[c.kind](c.value)}</strong>
      <span className="sn">{c.note}</span>
      {c.change_pct != null && <em className={good ? "up" : "down"}>{f.signed(c.change_pct)} vs previous period</em>}
      <Spark data={c.series} color={color} />
    </div>
  );
}

export function InsightList({ rows, go, max }) {
  return (
    <div className="insights">
      {rows.slice(0, max || rows.length).map((x, i) => (
        <article key={i} className={`insight ${x.kind}`}>
          <header><span className={`pill ${x.kind}`}>{KIND[x.kind]}</span><span className="pill area">{f.label(x.area)}</span>{x.impact != null && <span className="impact">{f.money(x.impact)} {x.kind === "opportunity" ? "earned" : "at stake"}</span>}</header>
          <h4>{x.title}</h4>
          <p>{x.detail}</p>
          <p className="based">Based on: <code>{x.source}</code></p>
          <footer><span><b>Do:</b> {x.action}</span>{go && <button className="ghost" onClick={() => go(GO[x.area])}>Open {f.label(x.area)}</button>}</footer>
        </article>
      ))}
    </div>
  );
}

export function Feed({ go }) {
  const [area, setArea] = useState("");
  const [kind, setKind] = useState("");
  const q = useTool("insights.feed", { area });
  return (
    <>
      <div className="filters">
        <Select label="Area" value={area} onChange={setArea} options={AREAS} />
        <Select label="Show" value={kind} onChange={setKind} options={[["", "Everything"], ["risk", "Risks"], ["opportunity", "Opportunities"], ["info", "Observations"]]} />
      </div>
      <Loader q={q}>{(d) => (<><Headline>{d.headline}</Headline><InsightList rows={d.rows.filter((x) => !kind || x.kind === kind)} go={go} /></>)}</Loader>
    </>
  );
}

export function Overview({ go }) {
  const q = useTool("insights.business_overview");
  const feed = useTool("insights.feed");
  return (
    <>
      <Loader q={q}>{(d) => (
        <>
          <p className="meta"><b>{d.store.name}</b> (invented test store) <span className="pill area">Test data · not live</span> {d.window[0]} to {d.window[1]} · {d.store.currency} · <button className="ghost" onClick={() => go("data")}>{d.sources.filter((s) => s.state === "available").length}/{d.sources.length} sources available</button></p>
          <h5>Shopify sales</h5>
          <div className="stats">{d.sales.map((c) => <Stat key={c.key} c={c} onClick={() => go("daily")} />)}</div>
          <h5>Ad spend · as each platform reports it</h5>
          <div className="stats">{d.spend.map((c) => <Stat key={c.key} c={c} color="var(--c2)" onClick={() => go("paid-media")} />)}</div>
          <h5>Derived · from store orders, product costs and ad spend</h5>
          <div className="stats">{d.derived.map((c) => <Stat key={c.key} c={c} onClick={() => go("finance")} />)}</div>
        </>
      )}</Loader>
      <h5>What needs your attention</h5>
      <Loader q={feed}>{(d) => (<><InsightList rows={d.rows} go={go} max={6} /><p><button onClick={() => go("intelligence")}>All {d.rows.length} insights</button></p></>)}</Loader>
    </>
  );
}

export function Daily() {
  const q = useTool("insights.daily");
  return (
    <Loader q={q}>{(d) => (
      <>
        <Headline>{d.headline}</Headline>
        <Card title="Net sales, ad spend and contribution per day"><Line data={d.rows} x="date" height={220} series={[{ k: "net_sales", label: "Net sales", color: "var(--accent)", f: "money" }, { k: "ad_spend", label: "Ad spend", color: "var(--bad)", f: "money" }, { k: "contribution", label: "Contribution", color: "var(--good)", f: "money" }]} /></Card>
        <Card><Table initialSort={{ k: "date", desc: true }} cols={[{ k: "date", f: "label" }, { k: "orders", f: "num" }, { k: "net_sales", f: "money" }, { k: "meta_spend", label: "Meta", f: "money" }, { k: "google_spend", label: "Google", f: "money" }, { k: "tiktok_spend", label: "TikTok", f: "money" }, { k: "ad_spend", f: "money" }, { k: "mer", label: "MER", f: "x" }, { k: "contribution", f: "money" }]} rows={d.rows} /></Card>
      </>
    )}</Loader>
  );
}

export function Sources() {
  const q = useTool("insights.sources", {}, false);
  return <Loader q={q}>{(d) => (<><Headline>{d.headline}</Headline><Card><Table cols={[{ k: "source", f: "label" }, { k: "state", f: (s) => <span className={`pill ${s === "available" ? "opportunity" : "risk"}`}>{s}</span> }, { k: "rows", f: "num" }, { k: "latest", label: "Latest day", f: "label" }, { k: "kind", f: "label" }]} rows={d.rows} /></Card></>)}</Loader>;
}
