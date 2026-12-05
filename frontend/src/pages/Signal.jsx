import { useEffect, useState } from "react";
import { Bars, Btn, Card, Copy, Headline, Kpis, Loader, Select, Table, Tabs, Tag, f, tool, useTool } from "../ui.jsx";

/** The page is drawn as a wireframe of its tagged sections; click density is laid over it. */
export function HeatmapView({ d }) {
  const W = 360, H = 1000;
  const cw = W / d.cols, ch = H / d.rows;
  const half = d.scroll.find((s) => s.reached_pct < 50);
  return (
    <div className="heat">
      <svg viewBox={`0 0 ${W + 70} ${H}`} role="img" aria-label={`Click heat map for ${d.page}`}>
        <rect width={W} height={H} fill="var(--panel)" stroke="var(--line)" />
        {d.layout.map((e) => (
          <g key={e.element}>
            <rect x={e.x0 * W} y={e.y0 * H} width={(e.x1 - e.x0) * W} height={(e.y1 - e.y0) * H} fill="none" stroke="var(--muted)" strokeDasharray="4 3" rx="4" />
            <text x={e.x0 * W + 5} y={e.y0 * H + 12} className="ax">{f.label(e.element)}</text>
          </g>
        ))}
        {d.grid.map((g) => <rect key={`${g.cx}-${g.cy}`} x={g.cx * cw} y={g.cy * ch} width={cw + 0.5} height={ch + 0.5} fill={`hsl(${Math.round(55 - 55 * Math.sqrt(g.n / d.max_cell))} 95% 50%)`} opacity={0.25 + 0.7 * Math.sqrt(g.n / d.max_cell)} />)}
        {d.scroll.map((s) => (
          <g key={s.depth_pct}>
            <line x1={W} x2={W + 8} y1={(s.depth_pct / 100) * H} y2={(s.depth_pct / 100) * H} stroke="var(--muted)" />
            <text x={W + 12} y={(s.depth_pct / 100) * H + 4} className="ax">{s.reached_pct}% reach</text>
          </g>
        ))}
        {half && <line x1="0" x2={W} y1={(half.depth_pct / 100) * H} y2={(half.depth_pct / 100) * H} stroke="var(--bad)" strokeDasharray="6 4" />}
      </svg>
      <div>
        <Card title="Clicks by section"><Bars rows={d.elements} label="element" value="share" fmtv="pct" sub={(r) => (r.visitors_reaching_pct != null ? `${r.visitors_reaching_pct}% see it` : "")} /></Card>
        <Card title="How far visitors scroll"><Bars rows={d.scroll} label="depth_pct" value="reached_pct" fmtv="pct" color="var(--c2)" /></Card>
        <p className="muted">Red dashed line: half of visitors have left above it. Yellow to red cells: more clicks.</p>
      </div>
    </div>
  );
}

function Heatmaps() {
  const pages = useTool("signal.pages");
  const ads = useTool("signal.by_ad", { limit: 40 });
  const [page, setPage] = useState("/products/dino-paint-kit");
  const [ad, setAd] = useState("");
  const q = useTool("signal.heatmap", { page, utm_content: ad });
  return (
    <>
      <div className="filters">
        <Select label="Page" value={page} onChange={(p) => { setPage(p); setAd(""); }} options={(pages.data?.rows || [{ page }]).map((p) => [p.page, p.page])} />
        <Select label="Visitors from ad" value={ad} onChange={setAd} options={[["", "All visitors"], ...(ads.data?.rows || []).filter((a) => a.page === page).map((a) => [a.ad, a.ad])]} />
      </div>
      <Loader q={q}>{(d) => (<><Headline>{d.headline}</Headline>{d.visits ? <HeatmapView d={d} /> : <div className="note">No visits for this selection.</div>}</>)}</Loader>
    </>
  );
}

function Funnel() {
  const q = useTool("signal.funnel");
  const p = useTool("signal.pages");
  return (
    <>
      <Loader q={q}>{(d) => (
        <>
          <Headline>{d.headline}</Headline>
          <Card title="Storefront funnel"><Bars rows={d.steps} label="step" value="sessions" sub={(r) => (r.of_previous_pct != null ? `${r.of_previous_pct}% of previous step` : "")} /></Card>
        </>
      )}</Loader>
      <Loader q={p}>{(d) => <Card title="Pages"><Table cols={[{ k: "page", f: "label" }, { k: "visits", f: "num" }, { k: "avg_scroll_pct", label: "Avg scroll", f: "pct" }, { k: "atc_rate", label: "Add to cart", f: "pct" }, { k: "purchase_rate", label: "Purchase", f: "pct" }, { k: "dead_click_pct", label: "Dead clicks", f: "pct" }]} rows={d.rows} /></Card>}</Loader>
    </>
  );
}

function ByAd() {
  const q = useTool("signal.by_ad");
  return (
    <Loader q={q}>{(d) => (
      <>
        <Headline>{d.headline}</Headline>
        <Card><Table cols={[{ k: "ad", f: "label" }, { k: "page", f: "label" }, { k: "visits", f: "num" }, { k: "avg_scroll_pct", label: "Avg scroll", f: "pct" }, { k: "atc_rate", label: "Add to cart", f: "pct" }, { k: "purchase_rate", label: "Purchase", f: "pct" }]} rows={d.rows} /></Card>
      </>
    )}</Loader>
  );
}

function Install() {
  const q = useTool("signal.install", { collector_origin: location.origin }, false);
  const h = useTool("signal.health", {}, false);
  const [pixel, setPixel] = useState("");
  useEffect(() => { fetch(`/pixel/shopify-custom-pixel.js?origin=${encodeURIComponent(location.origin)}`).then((r) => r.text()).then(setPixel); }, []);
  return (
    <>
      <Loader q={h}>{(d) => (
        <Card title="Pixel health" right={<Btn onClick={h.reload}>Refresh</Btn>}>
          <Headline>{d.headline}</Headline>
          <Kpis items={[{ label: "Last event", f: "label", value: d.last_event?.replace("T", " ") }, { label: "Visits with an ad tag", f: "pct", value: d.tagged_visit_pct }]} />
          {d.checks.map((c) => <p className="copy" key={c.check}><Tag tone={c.ok ? "good" : "bad"}>{c.ok ? "ok" : "check"}</Tag> {c.check}</p>)}
          <Table cols={[{ k: "type", label: "Event", f: "label" }, { k: "d1", label: "Last day", f: "num" }, { k: "d7", label: "7 days", f: "num" }, { k: "d30", label: "30 days", f: "num" }]} rows={d.events} />
        </Card>)}</Loader>
      <Loader q={q}>{(d) => (
        <>
          {d.steps.map((s, i) => (
            <Card key={s.title} title={`${i + 1}. ${s.title}`} right={<Copy text={s.code || pixel} label="Copy code" />}>
              <p className="copy"><b>Where:</b> {s.where}</p>
              <pre>{s.code || pixel}</pre>
              <p className="muted">{s.detail}</p>
            </Card>
          ))}
          <div className="note">Try it without a store: open the <a href="/demo-store" target="_blank" rel="noreferrer">invented demo product page</a>, click around, then press Refresh above.</div>
        </>
      )}</Loader>
    </>
  );
}

function Share() {
  const q = useTool("signal.shares", {}, false);
  const [label, setLabel] = useState("");
  return (
    <>
      <div className="filters">
        <label className="select grow"><span>Who is it for</span><input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="e.g. Agency, media buyer" /></label>
        <Btn kind="primary" disabled={!label} onClick={async () => { await tool("signal.share_create", { label }); setLabel(""); q.reload(); }}>Create read-only link</Btn>
      </div>
      <div className="note">A share link shows pixel health, the funnel and heat maps. It shows no revenue, costs or customer data and can be revoked at any time.</div>
      <Loader q={q}>{(d) => <Card><Table cols={[{ k: "label", f: "label" }, { k: "created", f: "label" }, { k: "token", label: "Link", f: (t, r) => r.revoked ? <Tag tone="bad">revoked</Tag> : <span className="inline"><a href={`/share/pixel/${t}`} target="_blank" rel="noreferrer">Open</a><Copy text={`${location.origin}/share/pixel/${t}`} /><Btn onClick={async () => { await tool("signal.share_revoke", { token: t }); q.reload(); }}>Revoke</Btn></span> }]} rows={d.rows} /></Card>}</Loader>
    </>
  );
}

const TABS = ["Heat maps", "Funnel and pages", "By ad", "Install and health", "Share pixel"];

export default function Signal({ only }) {
  const tabs = only || TABS;
  const [tab, setTab] = useState(tabs[0]);
  return (
    <>
      {tabs.length > 1 && <Tabs tabs={tabs} value={tab} onChange={setTab} />}
      {tab === "Heat maps" && <Heatmaps />}
      {tab === "Funnel and pages" && <Funnel />}
      {tab === "By ad" && <ByAd />}
      {tab === "Install and health" && <Install />}
      {tab === "Share pixel" && <Share />}
    </>
  );
}
