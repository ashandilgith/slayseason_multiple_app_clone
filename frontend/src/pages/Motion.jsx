import { useState } from "react";
import { Bars, Btn, Card, Copy, Creative, Drawer, Headline, Line, Loader, Select, Table, Tabs, Tag, f, tool, useTool } from "../ui.jsx";

const DIMS = ["ad", "format", "hook", "angle", "offer", "creator", "family", "platform", "landing_page"];
const METRICS = ["spend", "store_roas", "roas", "contribution", "cpa", "ctr", "hook_rate", "hold_rate", "purchases"];
const CARD = [{ k: "spend", label: "Spend", f: "money" }, { k: "roas", label: "Platform ROAS", f: "x" }, { k: "store_roas", label: "Store ROAS", f: "x" }, { k: "contribution", label: "Contribution", f: "money" }, { k: "ctr", label: "CTR", f: "pct" }, { k: "hook_rate", label: "Hook rate", f: "pct" }];
const GROUP_COLS = [{ k: "group", f: "label" }, { k: "ads", f: "num" }, { k: "spend", f: "money" }, { k: "spend_share", label: "Share", f: "pct" }, { k: "roas", label: "Platform ROAS", f: "x" }, { k: "store_roas", label: "Store ROAS", f: "x" }, { k: "roas_vs_avg", label: "vs account", f: "signed" }, { k: "contribution", f: "money" }, { k: "cpa", label: "CPA", f: "money" }, { k: "ctr", label: "CTR", f: "pct" }, { k: "hook_rate", f: "pct" }, { k: "hold_rate", f: "pct" }];

function Detail({ id, onClose }) {
  const q = useTool("motion.creative_detail", { ad_id: id }, false);
  return (
    <Drawer title="Creative detail" onClose={onClose}>
      <Loader q={q}>{(d) => !d.ad ? <Headline>{d.headline}</Headline> : (
        <>
          <Creative ad={d.ad} metrics={CARD} />
          <p className="copy">{d.ad.body}</p>
          <Card title="Daily spend and platform revenue"><Line data={d.daily} x="date" series={[{ k: "spend", label: "Spend", color: "var(--accent)", f: "money" }, { k: "revenue", label: "Platform revenue", color: "var(--c2)", f: "money" }]} /></Card>
          {d.retention.length > 0 && <Card title="Video retention (share of impressions still watching)"><Bars rows={d.retention} label="point" value="viewers_pct" fmtv="pct" /></Card>}
          <Card title="What this ad sold (store orders with its tag)"><Table cols={[{ k: "sku", f: "label" }, { k: "units", f: "num" }, { k: "revenue", f: "money" }]} rows={d.products} /></Card>
          <Btn onClick={() => tool("foreplay.swipe_save", { own_ad_id: id, tags: "ours,winner" })}>Save to swipe file</Btn>
        </>
      )}</Loader>
    </Drawer>
  );
}

function Top({ open }) {
  const [group, setGroup] = useState("ad");
  const [metric, setMetric] = useState("spend");
  const [platform, setPlatform] = useState("");
  const q = useTool("motion.top_performing", { group_by: group, metric, platform, limit: 36 });
  return (
    <>
      <div className="filters">
        <Select label="Group by" value={group} onChange={setGroup} options={DIMS} />
        <Select label="Rank by" value={metric} onChange={setMetric} options={METRICS} />
        <Select label="Platform" value={platform} onChange={setPlatform} options={["", "meta", "tiktok", "google"]} />
      </div>
      <Loader q={q}>{(d) => (
        <>
          <Headline>{d.headline}</Headline>
          {group === "ad"
            ? <div className="grid">{d.rows.map((a) => <Creative key={a.id} ad={a} metrics={CARD} onClick={() => open(a.id)} />)}</div>
            : <Card><Table cols={GROUP_COLS.filter((c) => !["spend_share", "roas_vs_avg"].includes(c.k))} rows={d.rows} /></Card>}
        </>
      )}</Loader>
    </>
  );
}

function Compare() {
  const [dim, setDim] = useState("hook");
  const q = useTool("motion.comparative", { dimension: dim });
  return (
    <>
      <div className="filters"><Select label="Compare" value={dim} onChange={setDim} options={DIMS.slice(1, 8)} /></div>
      <Loader q={q}>{(d) => (
        <>
          <Headline>{d.headline}</Headline>
          <div className="two">
            <Card title="Store ROAS"><Bars rows={d.rows} label="group" value="store_roas" fmtv="x" /></Card>
            <Card title="Contribution after product costs and ad spend"><Bars rows={d.rows} label="group" value="contribution" fmtv="money" color="var(--good)" /></Card>
          </div>
          <Card><Table cols={GROUP_COLS} rows={d.rows} /></Card>
        </>
      )}</Loader>
    </>
  );
}

function Launches({ open }) {
  const [days, setDays] = useState("14");
  const q = useTool("motion.launch_analysis", { days: Number(days) }, false);
  const tone = { scale: "good", cut: "bad" };
  return (
    <>
      <div className="filters"><Select label="Launched in last" value={days} onChange={setDays} options={[["7", "7 days"], ["14", "14 days"], ["30", "30 days"]]} /></div>
      <Loader q={q}>{(d) => (
        <>
          <Headline>{d.headline}</Headline>
          <div className="grid">{d.rows.map((a) => <Creative key={a.id} ad={a} metrics={CARD.slice(0, 4)} onClick={() => open(a.id)} footer={<Tag tone={tone[a.verdict]}>{a.verdict}</Tag>} />)}</div>
        </>
      )}</Loader>
    </>
  );
}

function Tags() {
  const q = useTool("motion.tag_glossary");
  return (
    <Loader q={q}>{(d) => (
      <>
        <Headline>{d.headline}</Headline>
        {d.under_tested.length > 0 && <div className="note">Under-tested: {d.under_tested.join(" · ")}</div>}
        <div className="three">{Object.entries(d.dimensions).map(([dim, rows]) => (
          <Card key={dim} title={f.label(dim)}><Bars rows={rows} label="value" value="spend_share" fmtv="pct" sub={(r) => `${r.ads} ads · ${f.x(r.store_roas)}`} /></Card>
        ))}</div>
      </>
    )}</Loader>
  );
}

function Fatigue({ open }) {
  const q = useTool("motion.fatigue", {}, false);
  return (
    <Loader q={q}>{(d) => (
      <>
        <Headline>{d.headline}</Headline>
        <Card><Table onRow={(r) => open(r.id)} cols={[{ k: "name", f: "label" }, { k: "format", f: "label" }, { k: "age_days", f: "num" }, { k: "ctr_first_14d", label: "CTR first 14d", f: "pct" }, { k: "ctr_last_7d", label: "CTR last 7d", f: "pct" }, { k: "drop_pct", label: "Drop", f: "pct" }, { k: "spend_last_7d", f: "money" }]} rows={d.rows} /></Card>
      </>
    )}</Loader>
  );
}

function Leaderboard() {
  const q = useTool("motion.leaderboard");
  return (
    <Loader q={q}>{(d) => (
      <>
        <Headline>{d.headline}</Headline>
        <Card><Table cols={[{ k: "group", label: "Made by", f: "label" }, { k: "ads", f: "num" }, { k: "hits", label: "Beat break-even", f: "num" }, { k: "hit_rate", f: "pct" }, { k: "spend", f: "money" }, { k: "store_roas", f: "x" }, { k: "contribution", f: "money" }, { k: "best_ad", f: "label" }]} rows={d.rows} /></Card>
      </>
    )}</Loader>
  );
}

function Next() {
  const q = useTool("motion.what_to_make_next");
  const cols = [{ k: "dimension", f: "label" }, { k: "value", f: "label" }, { k: "ads", f: "num" }, { k: "spend", f: "money" }, { k: "store_roas", f: "x" }, { k: "vs_account_pct", label: "vs account", f: "signed" }, { k: "contribution", f: "money" }, { k: "contribution_margin_pct", label: "Margin", f: "pct" }];
  return (
    <Loader q={q}>{(d) => (
      <>
        <Headline>{d.headline}</Headline>
        <div className="two">
          <Card title="Make more of"><Table cols={cols} rows={d.make_more} /></Card>
          <Card title="Stop or fix"><Table cols={cols} rows={d.stop} /></Card>
        </div>
        {d.untested_combinations.length > 0 && <Card title="Winning pieces never combined">{d.untested_combinations.map((c, i) => <Tag key={i}>{c.hook} + {c.format}</Tag>)}</Card>}
      </>
    )}</Loader>
  );
}

function Snapshots() {
  const q = useTool("motion.snapshots", {}, false);
  const [hide, setHide] = useState(true);
  const make = async () => { await tool("motion.snapshot_create", { title: `Creative report ${new Date().toLocaleDateString()}`, hide_money: hide }); q.reload(); };
  return (
    <>
      <div className="filters">
        <label className="check"><input type="checkbox" checked={hide} onChange={(e) => setHide(e.target.checked)} /> Hide spend, revenue and contribution</label>
        <Btn kind="primary" onClick={make}>Create share link</Btn>
      </div>
      <Loader q={q}>{(d) => <Card><Table cols={[{ k: "title", f: "label" }, { k: "created", f: "label" }, { k: "token", label: "Link", f: (t) => <><a href={`/share/snapshot/${t}`} target="_blank" rel="noreferrer">Open</a> <Copy text={`${location.origin}/share/snapshot/${t}`} /></> }]} rows={d.rows} /></Card>}</Loader>
    </>
  );
}

const TABS = ["Top performing", "Compare", "Launches", "Tags", "Fatigue", "Leaderboard", "Make next", "Share"];

export default function Motion({ only }) {
  const tabs = only || TABS;
  const [tab, setTab] = useState(tabs[0]);
  const [ad, open] = useState(null);
  return (
    <>
      {tabs.length > 1 && <Tabs tabs={tabs} value={tab} onChange={setTab} />}
      {tab === "Top performing" && <Top open={open} />}
      {tab === "Compare" && <Compare />}
      {tab === "Launches" && <Launches open={open} />}
      {tab === "Tags" && <Tags />}
      {tab === "Fatigue" && <Fatigue open={open} />}
      {tab === "Leaderboard" && <Leaderboard />}
      {tab === "Make next" && <Next />}
      {tab === "Share" && <Snapshots />}
      {ad && <Detail id={ad} onClose={() => open(null)} />}
    </>
  );
}
