import { useState } from "react";
import { Bars, Btn, Card, Copy, Creative, Drawer, Headline, Kpis, Loader, Select, Table, Tabs, Tag, f, tool, useTool } from "../ui.jsx";
import { productionLink } from "../routes.js";

function AdDrawer({ ad, onClose, onSaved }) {
  const boards = useTool("foreplay.swipe_file", {}, false);
  const [board, setBoard] = useState("");
  const [tags, setTags] = useState("");
  const [rating, setRating] = useState("4");
  return (
    <Drawer title={`${ad.brand} · ${f.label(ad.platform)}`} onClose={onClose}>
      <Creative ad={ad} />
      <p className="copy">{ad.body}</p>
      <Kpis items={[{ label: "Days running", value: ad.days_running }, { label: "First seen", f: "label", value: ad.first_seen }, { label: "Status", f: "label", value: ad.active ? "Live" : "Ended" }, { label: "Emotion", f: "label", value: ad.emotion }]} />
      {ad.transcript && <Card title="Transcript" right={<Copy text={ad.transcript} />}><p className="copy">{ad.transcript}</p></Card>}
      <Card title="Landing page"><code>{ad.landing}</code></Card>
      <Card title="Save to swipe file">
        <div className="filters">
          <Select label="Board" value={board} onChange={setBoard} options={[["", "No board"], ...(boards.data?.boards || []).map((b) => [b.id, b.name])]} />
          <Select label="Rating" value={rating} onChange={setRating} options={["1", "2", "3", "4", "5"]} />
          <label className="select"><span>Tags</span><input value={tags} onChange={(e) => setTags(e.target.value)} placeholder="hook,ugc" /></label>
          <Btn kind="primary" onClick={async () => { await tool("foreplay.swipe_save", { comp_ad_id: ad.id, board_id: board ? Number(board) : null, tags, rating: Number(rating) }); onSaved?.(); onClose(); }}>Save</Btn>
        </div>
      </Card>
    </Drawer>
  );
}

function Discovery() {
  const [flt, setFlt] = useState({ sort: "longest_running" });
  const [query, setQuery] = useState("");
  const [ad, setAd] = useState(null);
  const q = useTool("foreplay.discovery", { ...flt, query }, false);
  const set = (k) => (v) => setFlt({ ...flt, [k]: v });
  const fac = q.data?.facets || {};
  return (
    <>
      <div className="filters">
        <label className="select grow"><span>Search copy and transcripts</span><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="e.g. rainy day, tablet, gift" /></label>
        {["brand", "platform", "format", "hook", "angle", "offer", "emotion"].map((k) => <Select key={k} label={k} value={flt[k] || ""} onChange={set(k)} options={["", ...(fac[k] || [])]} />)}
        <Select label="Running at least" value={flt.min_days_running || ""} onChange={set("min_days_running")} options={[["", "Any"], ["14", "14 days"], ["30", "30 days"], ["60", "60 days"], ["90", "90 days"]]} />
        <Select label="Sort" value={flt.sort} onChange={set("sort")} options={[["longest_running", "Longest running"], ["newest", "Newest"]]} />
        <label className="check"><input type="checkbox" checked={!!flt.active_only} onChange={(e) => set("active_only")(e.target.checked)} /> Live only</label>
      </div>
      <Loader q={q}>{(d) => (
        <>
          <Headline>{d.headline}</Headline>
          <div className="grid">{d.rows.map((a) => <Creative key={a.id} ad={a} onClick={() => setAd(a)} metrics={[{ k: "days_running", label: "Days running", f: "num" }, { k: "first_seen", label: "First seen" }]} footer={<>{a.saved && <Tag tone="good">saved</Tag>}{!a.active && <Tag>ended</Tag>}</>} />)}</div>
        </>
      )}</Loader>
      {ad && <AdDrawer ad={ad} onClose={() => setAd(null)} onSaved={q.reload} />}
    </>
  );
}

function Spyder() {
  const brands = useTool("foreplay.spyder_brands", {}, false);
  const [id, setId] = useState(1);
  const [ad, setAd] = useState(null);
  const q = useTool("foreplay.spyder", { brand_id: id }, false);
  return (
    <>
      <Loader q={brands}>{(d) => (
        <>
          <Headline>{d.headline}</Headline>
          <Card><Table onRow={(r) => setId(r.id)} cols={[{ k: "name", label: "Brand", f: (n, r) => <b className={r.id === id ? "sel" : ""}>{n}</b> }, { k: "niche", f: "label" }, { k: "active_ads", label: "Live ads", f: "num" }, { k: "launched_14d", label: "Launched in 14d", f: "num" }, { k: "video_pct", label: "Video share", f: "pct" },
            { k: "tracked", f: (t, r) => <Btn onClick={async () => { await tool("foreplay.spyder_track", { brand_id: r.id, tracked: !t }); brands.reload(); }}>{t ? "Tracking" : "Track"}</Btn> }]} rows={d.rows} /></Card>
        </>
      )}</Loader>
      <Loader q={q}>{(d) => !d.brand ? null : (
        <>
          <h2>{d.brand.name}</h2>
          <Headline>{d.headline}</Headline>
          <div className="three">
            <Card title="Ads launched per week"><Bars rows={d.timeline.map((t) => ({ w: t.weeks_ago ? `${t.weeks_ago}w ago` : "this week", n: t.launched }))} label="w" value="n" /></Card>
            <Card title="Hooks on ads running 30+ days"><Bars rows={d.top_hooks} label="value" value="share" fmtv="pct" color="var(--good)" /></Card>
            <Card title="Live format mix"><Bars rows={d.format_mix} label="value" value="share" fmtv="pct" color="var(--c2)" /></Card>
          </div>
          <div className="two">
            <Card title="Live offer mix"><Bars rows={d.offer_mix} label="value" value="share" fmtv="pct" /></Card>
            <Card title="Landing pages"><Bars rows={d.landing_pages} label="value" value="ads" /></Card>
          </div>
          <Card title="Longest-running live ads (likely winners)"><div className="grid">{d.longest_running.map((a) => <Creative small key={a.id} ad={a} onClick={() => setAd(a)} metrics={[{ k: "days_running", label: "Days running", f: "num" }]} />)}</div></Card>
          <Card title="New tests (launched in the last 10 days)"><div className="grid">{d.new_tests.map((a) => <Creative small key={a.id} ad={a} onClick={() => setAd(a)} metrics={[{ k: "first_seen", label: "First seen" }]} />)}</div></Card>
        </>
      )}</Loader>
      {ad && <AdDrawer ad={ad} onClose={() => setAd(null)} />}
    </>
  );
}

function Swipe({ toBriefs }) {
  const [board, setBoard] = useState("");
  const [tag, setTag] = useState("");
  const [sel, setSel] = useState([]);
  const [name, setName] = useState("");
  const [share, setShare] = useState(null);
  const q = useTool("foreplay.swipe_file", { board_id: board ? Number(board) : null, tag }, false);
  const toggle = (id) => setSel(sel.includes(id) ? sel.filter((x) => x !== id) : [...sel, id]);
  return (
    <Loader q={q}>{(d) => (
      <>
        <div className="filters">
          <Select label="Board" value={board} onChange={setBoard} options={[["", "All saved ads"], ...d.boards.map((b) => [b.id, `${b.name} (${b.ads})`])]} />
          <Select label="Tag" value={tag} onChange={setTag} options={["", ...d.tags]} />
          <label className="select"><span>New board</span><input value={name} onChange={(e) => setName(e.target.value)} placeholder="Board name" /></label>
          <Btn disabled={!name} onClick={async () => { await tool("foreplay.board_create", { name }); setName(""); q.reload(); }}>Create</Btn>
          {board && <Btn onClick={async () => setShare((await tool("foreplay.board_share", { board_id: Number(board) })).url)}>Share board</Btn>}
          <Btn kind="primary" disabled={!sel.length} onClick={async () => { await tool("foreplay.brief_create", { swipe_ids: sel.join(",") }); toBriefs(); }}>Brief from {sel.length || "selected"}</Btn>
        </div>
        {share && <div className="note">View-only link: <a href={share} target="_blank" rel="noreferrer">{location.origin + share}</a> <Copy text={location.origin + share} /></div>}
        <Headline>{d.headline}</Headline>
        <div className="grid">{d.rows.map((a) => (
          <Creative key={a.swipe_id} ad={a} onClick={() => toggle(a.swipe_id)}
            footer={<div className="tags">{sel.includes(a.swipe_id) && <Tag tone="good">selected</Tag>}{a.rating ? <Tag>{"★".repeat(a.rating)}</Tag> : null}{(a.tags || "").split(",").filter(Boolean).map((t) => <Tag key={t}>#{t}</Tag>)}
              <Btn kind="ghost" onClick={async () => { await tool("foreplay.swipe_remove", { swipe_id: a.swipe_id }); q.reload(); }}>Remove</Btn></div>} />
        ))}</div>
      </>
    )}</Loader>
  );
}

function Lens() {
  const q = useTool("foreplay.lens");
  return (
    <Loader q={q}>{(d) => (
      <>
        <Headline>{d.headline}</Headline>
        <div className="two">{Object.entries(d.dimensions).map(([dim, rows]) => (
          <Card key={dim} title={`${f.label(dim)}: us against ${d.field_ads} long-running competitor ads`}>
            <Table cols={[{ k: "value", f: "label" }, { k: "our_spend_share", label: "Our spend share", f: "pct" }, { k: "field_share", label: "Field share", f: "pct" }, { k: "gap", label: "Gap (pts)", f: "num" }, { k: "our_store_roas", label: "Our store ROAS", f: "x" }]} rows={rows} />
          </Card>))}</div>
      </>
    )}</Loader>
  );
}

function Briefs() {
  const q = useTool("foreplay.briefs", {}, false);
  const [open, setOpen] = useState(null);
  const [url, setUrl] = useState(null);
  const [hooks, setHooks] = useState(null);
  const [audience, setAudience] = useState(null);
  const [sendErr, setSendErr] = useState("");
  const [editing, setEditing] = useState(null);  // id of the brief the unsaved edits belong to; edits never carry to another brief
  const b = open && q.data?.rows.find((r) => r.id === open);
  return (
    <>
      <div className="filters"><Btn kind="primary" onClick={async () => { await tool("foreplay.brief_create", {}); q.reload(); }}>New brief from top swipes</Btn></div>
      <Loader q={q}>{(d) => <Card><Table onRow={(r) => { setOpen(r.id); setUrl(null); setHooks(null); setAudience(null); setEditing(null); setSendErr(""); }} cols={[{ k: "title", f: "label" }, { k: "created", f: "label" }, { k: "status", f: (s) => <Tag tone={s === "done" ? "good" : "warn"}>{s}</Tag> }]} rows={d.rows} /></Card>}</Loader>
      {b && (
        <Drawer title={b.title} onClose={() => { setOpen(null); setHooks(null); setAudience(null); }}>
          <div className="filters">
            <Select label="Status" value={b.status} onChange={async (s) => { await tool("foreplay.brief_update", { brief_id: b.id, status: s }); q.reload(); }} options={["draft", "in_production", "in_review", "done"]} />
            <Btn onClick={async () => setUrl((await tool("foreplay.brief_update", { brief_id: b.id, share: true })).url)}>Share link</Btn>
            <Btn kind="primary" onClick={async () => {
              setSendErr("");
              const r = await tool("cuttable.generate", { brief_id: b.id, count: 6 });
              if (!r.ads.length) { setSendErr(r.headline); return; }
              location.hash = productionLink(r.batch);
            }}>Send to production</Btn>
          </div>
          {url && <div className="note"><a href={url} target="_blank" rel="noreferrer">{location.origin + url}</a> <Copy text={location.origin + url} /></div>}
          {sendErr && <div className="note bad">{sendErr}</div>}
          <Card title="Edit hook lines (one per line). Each line becomes a draft in production.">
            <textarea key={b.id + JSON.stringify(b.data.hook_options)} rows={4} defaultValue={b.data.hook_options.join("\n")} aria-label="Hook lines" onChange={(e) => { setEditing(b.id); setHooks(e.target.value); }} />
            <label className="select wide"><span>Audience</span><input key={"a" + b.id + b.data.audience} defaultValue={b.data.audience} aria-label="Audience" onChange={(e) => { setEditing(b.id); setAudience(e.target.value); }} /></label>
            <Btn onClick={async () => {
              const changes = {};
              const mine = editing === b.id;
              if (mine && hooks != null) changes.hook_options = hooks.split("\n").map((x) => x.trim()).filter(Boolean);
              if (mine && audience != null) changes.audience = audience;
              await tool("foreplay.brief_update", { brief_id: b.id, changes: JSON.stringify(changes) });
              setHooks(null); setAudience(null); setEditing(null); q.reload();
            }}>Save brief</Btn>
          </Card>
          <BriefBody data={b.data} />
        </Drawer>
      )}
    </>
  );
}

export function BriefBody({ data }) {
  return (
    <>
      <Kpis items={[{ label: "Objective", f: "label", value: data.objective }, { label: "Product", f: "label", value: data.product_family }, { label: "Format", f: "label", value: data.format }, { label: "Angle", f: "label", value: data.angle }]} />
      <Card title="Audience"><p className="copy">{data.audience}</p></Card>
      <Card title="Why this brief">{data.why_this.map((w) => <p className="copy" key={w}>{w}</p>)}</Card>
      <Card title="Hook options">{data.hook_options.map((h, i) => <p className="copy" key={i}>{i + 1}. {h}</p>)}</Card>
      <Card title="Script and storyboard"><Table cols={[{ k: "beat", f: "label" }, { k: "say", f: "label" }, { k: "show", f: "label" }]} rows={data.script} /></Card>
      <Card title="References"><Table cols={[{ k: "brand", f: "label" }, { k: "headline", f: "label" }, { k: "format", f: "label" }, { k: "hook", f: "label" }]} rows={data.references} /></Card>
      <div className="two">
        <Card title="Must say">{data.must_say.map((m) => <Tag key={m} tone="good">{m}</Tag>)}</Card>
        <Card title="Never say / avoid">{[...data.never_say, ...data.avoid].map((m) => <Tag key={m} tone="bad">{m}</Tag>)}</Card>
      </div>
      <Card title="Deliverables">{data.deliverables.map((m) => <p className="copy" key={m}>{m}</p>)}</Card>
    </>
  );
}

const TABS = ["Discovery", "Spyder", "Swipe file", "Lens", "Briefs"];

export default function Foreplay({ only }) {
  const tabs = only || TABS;
  const [tab, setTab] = useState(tabs[0]);
  return (
    <>
      {tabs.length > 1 && <Tabs tabs={tabs} value={tab} onChange={setTab} />}
      {tab === "Discovery" && <Discovery />}
      {tab === "Spyder" && <Spyder />}
      {tab === "Swipe file" && <Swipe toBriefs={() => setTab("Briefs")} />}
      {tab === "Lens" && <Lens />}
      {tab === "Briefs" && <Briefs />}
    </>
  );
}
