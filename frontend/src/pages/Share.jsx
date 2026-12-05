import { useEffect, useState } from "react";
import { Bars, Card, Creative, Headline, Table, f } from "../ui.jsx";
import { BriefBody } from "./Foreplay.jsx";
import { HeatmapView } from "./Signal.jsx";

export default function Share({ kind, token }) {
  const [s, set] = useState({});
  useEffect(() => { fetch(`/api/share/${kind}/${token}`).then(async (r) => (r.ok ? set({ d: await r.json() }) : set({ err: (await r.json()).detail }))); }, [kind, token]);
  if (s.err) return <main className="share"><div className="note bad">{s.err}</div></main>;
  if (!s.d) return <main className="share"><div className="note">Loading…</div></main>;
  const { title, data } = s.d;
  return (
    <main className="share">
      <header><span className="logo">SlaySeason</span><span className="muted">View-only link</span></header>
      <h1>{title}</h1>
      {kind === "snapshot" && (
        <>
          <Headline>{data.window[0]} to {data.window[1]} · ranked by {f.label(data.metric)}{data.hide_money ? " · money figures hidden" : ""}</Headline>
          {data.group_by === "ad"
            ? <div className="grid">{data.rows.map((a) => <Creative key={a.id} ad={a} metrics={[["roas", "Platform ROAS", "x"], ["store_roas", "Store ROAS", "x"], ["ctr", "CTR", "pct"], ["hook_rate", "Hook rate", "pct"], ["spend", "Spend", "money"]].filter(([k]) => a[k] != null).map(([k, label, ff]) => ({ k, label, f: ff }))} />)}</div>
            : <Card><Table cols={Object.keys(data.rows[0] || {}).filter((k) => !["color", "id"].includes(k)).map((k) => ({ k, f: k === "group" ? "label" : "num" }))} rows={data.rows} /></Card>}
        </>
      )}
      {kind === "board" && <div className="grid">{data.rows.map((a) => <Creative key={a.swipe_id} ad={a} footer={a.notes ? <p className="muted">{a.notes}</p> : null} />)}</div>}
      {kind === "brief" && <BriefBody data={data} />}
      {kind === "pixel" && (
        <>
          <Headline>{data.health.headline}</Headline>
          <Card title="Funnel"><Bars rows={data.funnel.steps} label="step" value="sessions" sub={(r) => (r.of_previous_pct != null ? `${r.of_previous_pct}% of previous` : "")} /></Card>
          {data.heatmaps.map((h) => <Card key={h.page} title={h.page}><Headline>{h.headline}</Headline><HeatmapView d={h} /></Card>)}
        </>
      )}
    </main>
  );
}
