import { useState } from "react";
import { Btn, Card, Creative, Drawer, Headline, Loader, Select, Table, Tabs, Tag, f, tool, useHashParams, useTool } from "../ui.jsx";

const HOOKS = ["screen_time_guilt", "unboxing", "problem_question", "testimonial", "gift_idea", "bold_claim"];
const ANGLES = ["screen_free", "gift", "creativity", "mess_free", "value"];
const OFFERS = ["none", "free_shipping", "bundle_save", "20_off", "bogo"];
const FORMATS = ["ugc_video", "founder_video", "product_demo_video", "static_image", "carousel"];

function Multi({ label, options, value, onChange }) {
  return (
    <div className="multi"><span>{label}</span>
      <div>{options.map((o) => <button key={o} className={value.includes(o) ? "chip on" : "chip"} onClick={() => onChange(value.includes(o) ? value.filter((x) => x !== o) : [...value, o])}>{f.label(o)}</button>)}</div>
    </div>
  );
}

function Plan({ go }) {
  const q = useTool("cuttable.plan", {}, false);
  const [s, setS] = useState(null);
  return (
    <Loader q={q}>{(d) => {
      const v = s || { family: d.families.find((x) => x.push)?.family || d.families[0].family, hooks: d.hooks, formats: d.formats, angles: d.angles.slice(0, 2), offers: d.offers.slice(0, 1), count: d.suggested_batch };
      const up = (k) => (val) => setS({ ...v, [k]: val });
      const n = Math.min(v.count, v.hooks.length * v.formats.length * v.angles.length * v.offers.length);
      return (
        <>
          <Headline>{d.headline}</Headline>
          <div className="two">
            <Card title="Products: stock decides what to push">
              <Table cols={[{ k: "family", label: "Product", f: "label" }, { k: "on_hand", f: "num" }, { k: "min_cover", label: "Lowest cover (days)", f: "num" }, { k: "push", f: (p, r) => p ? <Tag tone="good">push</Tag> : <Tag tone="bad">{r.warnings.join("; ")}</Tag> }]} rows={d.families} />
            </Card>
            <Card title="Fatigued ads to replace">
              <Table cols={[{ k: "name", f: "label" }, { k: "drop_pct", label: "CTR drop", f: "pct" }, { k: "spend_last_7d", f: "money" }]} rows={d.replace_fatigued} />
            </Card>
          </div>
          <Card title="Build a batch (pre-filled from what is working)">
            <div className="filters"><Select label="Product" value={v.family} onChange={up("family")} options={d.families.map((x) => x.family)} /><Select label="Up to" value={String(v.count)} onChange={(x) => up("count")(Number(x))} options={["4", "6", "8", "12", "16", "24"]} /></div>
            <Multi label="Hooks" options={HOOKS} value={v.hooks} onChange={up("hooks")} />
            <Multi label="Formats" options={FORMATS} value={v.formats} onChange={up("formats")} />
            <Multi label="Angles" options={ANGLES} value={v.angles} onChange={up("angles")} />
            <Multi label="Offers" options={OFFERS} value={v.offers} onChange={up("offers")} />
            <p className="muted">Avoid: {d.avoid.map((a) => `${a.dimension}=${a.value}`).join(", ") || "nothing flagged"}</p>
            <Btn kind="primary" disabled={!n} onClick={async () => { await tool("cuttable.generate", { family: v.family, hooks: v.hooks.join(","), formats: v.formats.join(","), angles: v.angles.join(","), offers: v.offers.join(","), count: v.count }); go(); }}>Generate {n} ads</Btn>
          </Card>
        </>
      );
    }}</Loader>
  );
}

function AdView({ row, onClose, reload }) {
  const ad = row.data;
  const [comp, setComp] = useState("hook");
  const opts = { hook: HOOKS, angle: ANGLES, offer: OFFERS };
  const [val, setVal] = useState("");
  const swap = async () => { await tool("cuttable.edit", { ad_id: row.id, component: comp, value: val }); reload(); };
  return (
    <Drawer title={`Ad ${row.id} · ${row.batch}`} onClose={onClose}>
      <div className="adpreview" style={{ background: ad.layout?.background || ad.colors[3], color: ad.layout ? "#111" : "#fff" }}>
        <small>{f.label(ad.format)} · {ad.description}</small>
        <b>{ad.headline}</b>
        {ad.layout?.badge && <span className="badge">{ad.layout.badge}</span>}
        <span className="cta" style={{ background: ad.colors[0] }}>{ad.cta}</span>
      </div>
      {ad.brand_issues.length > 0 ? <div className="note bad">Brand check: {ad.brand_issues.join("; ")}</div> : <div className="note good">Brand check passed</div>}
      {ad.source_brief && (
        <Card title={`Source brief #${ad.source_brief.id}: ${ad.source_brief.title}`}>
          <p className="copy"><b>Objective:</b> {ad.objective}</p>
          <p className="copy"><b>Audience:</b> {ad.audience}</p>
          {ad.references?.length > 0 && <Table cols={[{ k: "brand", label: "Reference", f: "label" }, { k: "headline", f: "label" }, { k: "format", f: "label" }]} rows={ad.references} />}
        </Card>
      )}
      <Card title="Primary text"><p className="copy">{ad.primary_text}</p></Card>
      {ad.scenes && <Card title="Storyboard"><Table cols={[{ k: "t", label: "Time", f: "label" }, { k: "visual", f: "label" }, { k: "on_screen", label: "On screen", f: "label" }, { k: "voice", label: "Voiceover", f: "label" }]} rows={ad.scenes} /></Card>}
      {ad.layout && <Card title="Layout"><p className="copy">Image: {ad.layout.image}. Logo {ad.logo_position}.</p></Card>}
      <Card title="Sizes">{ad.sizes.map((s) => <Tag key={s.ratio}>{s.placement} {s.ratio} · {s.px}</Tag>)}</Card>
      <Card title="Swap one piece, keep the rest">
        <div className="filters">
          <Select label="Component" value={comp} onChange={(c) => { setComp(c); setVal(""); }} options={["hook", "angle", "offer", "headline", "primary_text", "cta"]} />
          {opts[comp] ? <Select label="New value" value={val} onChange={setVal} options={["", ...opts[comp]]} /> : <label className="select grow"><span>New text</span><input value={val} onChange={(e) => setVal(e.target.value)} /></label>}
          <Btn disabled={!val} onClick={swap}>Swap</Btn>
        </div>
      </Card>
      <div className="filters">
        <Btn kind="primary" disabled={ad.brand_issues.length > 0 || row.status !== "draft"} onClick={async () => { await tool("cuttable.review", { ad_id: row.id, decision: "approve" }); reload(); onClose(); }}>Approve</Btn>
        <Btn disabled={row.status !== "draft"} onClick={async () => { await tool("cuttable.review", { ad_id: row.id, decision: "reject" }); reload(); onClose(); }}>Reject</Btn>
      </div>
    </Drawer>
  );
}

const TONE = { draft: "warn", approved: "good", rejected: "bad", ready_to_publish: "good" };

function Review() {
  const [status, setStatus] = useState("");
  const { batch } = useHashParams();  // set when a brief was just sent here; kept in the address so a reload shows the same drafts
  const q = useTool("cuttable.ads", { status, batch: batch || null }, false);
  const [open, setOpen] = useState(null);
  const [pack, setPack] = useState(null);
  const row = open && q.data?.rows.find((r) => r.id === open);
  return (
    <>
      <div className="filters">
        <Select label="Status" value={status} onChange={setStatus} options={["", "draft", "approved", "ready_to_publish", "rejected"]} />
        <Btn kind="primary" onClick={async () => { setPack(await tool("cuttable.prepare_publish", batch ? { batch } : {})); q.reload(); }}>{batch ? `Package approved ads in batch ${batch}` : "Package approved ads for publishing"}</Btn>
      </div>
      {batch && <div className="note">Showing batch <b>{batch}</b>{q.data?.rows[0]?.data.source_brief ? <> from brief <b>{q.data.rows[0].data.source_brief.title}</b></> : null}. <a href={location.hash.split("?")[0]}>Show all drafts</a></div>}
      {pack && <div className="note">{pack.headline}</div>}
      {pack?.package.length > 0 && <Card title="Publish package (for the owner to push; nothing was sent)"><Table cols={[{ k: "ad_name", f: "label" }, { k: "campaign", f: "label" }, { k: "ad_set", f: "label" }, { k: "daily_budget", f: "money" }, { k: "url", label: "URL with UTMs", f: "label" }]} rows={pack.package} /></Card>}
      <Loader q={q}>{(d) => (
        <>
          <Headline>{d.headline}</Headline>
          <div className="grid">{d.rows.map((r) => <Creative key={r.id} ad={{ ...r.data, color: r.data.colors[r.id % 3], name: `${r.batch} · #${r.id}` }} onClick={() => setOpen(r.id)} footer={<><Tag tone={TONE[r.status]}>{r.status}</Tag>{r.data.brand_issues.length > 0 && <Tag tone="bad">brand issue</Tag>}{r.data.source_brief && <Tag>from brief: {r.data.source_brief.title}</Tag>}</>} />)}</div>
        </>
      )}</Loader>
      {row && <AdView row={row} onClose={() => setOpen(null)} reload={q.reload} />}
    </>
  );
}

function Kit() {
  const q = useTool("cuttable.brand_kit", {}, false);
  const [copy, setCopy] = useState("");
  const [res, setRes] = useState(null);
  const edit = (k, list) => async (e) => { await tool("cuttable.brand_kit_update", { changes: JSON.stringify({ [k]: list ? e.target.value.split(",").map((s) => s.trim()).filter(Boolean) : e.target.value }) }); q.reload(); };
  return (
    <Loader q={q}>{(d) => {
      const k = d.brand_kit;
      return (
        <div className="two">
          <Card title={`Brand kit: ${k.name}`}>
            <div className="swatches">{k.colors.map((c) => <i key={c} style={{ background: c }} title={c} />)}</div>
            {[["voice", "Voice"], ["font", "Font"], ["cta", "Call to action"], ["logo_position", "Logo position"]].map(([key, label]) => <label className="select wide" key={key}><span>{label}</span><input defaultValue={k[key]} onBlur={edit(key)} /></label>)}
            <label className="select wide"><span>Must say (comma separated)</span><input defaultValue={k.must_say.join(", ")} onBlur={edit("must_say", true)} /></label>
            <label className="select wide"><span>Never say (comma separated)</span><input defaultValue={k.never_say.join(", ")} onBlur={edit("never_say", true)} /></label>
          </Card>
          <Card title="Check any copy against the kit">
            <textarea rows={6} value={copy} onChange={(e) => setCopy(e.target.value)} placeholder="Paste ad copy" />
            <Btn onClick={async () => setRes(await tool("cuttable.brand_check", { copy }))}>Check</Btn>
            {res && <div className={`note ${res.ok ? "good" : "bad"}`}>{res.headline}</div>}
          </Card>
        </div>
      );
    }}</Loader>
  );
}

function Learnings() {
  const q = useTool("cuttable.learnings", {}, false);
  return <Loader q={q}>{(d) => (<><Headline>{d.headline}</Headline><Card>{d.learnings.map((l, i) => <p key={i} className="copy"><Tag tone={l.type === "do" ? "good" : "bad"}>{l.type === "do" ? "repeat" : "avoid"}</Tag> {l.text}</p>)}</Card></>)}</Loader>;
}

const TABS = ["Plan", "Review and publish", "Brand kit", "Learnings"];

const parseHashBatch = () => new URLSearchParams(location.hash.split("?")[1] || "").get("batch");

export default function Cuttable({ only }) {
  const tabs = only || TABS;
  const [tab, setTab] = useState(parseHashBatch() && tabs.includes("Review and publish") ? "Review and publish" : tabs[0]);
  return (
    <>
      {tabs.length > 1 && <Tabs tabs={tabs} value={tab} onChange={setTab} />}
      {tab === "Plan" && <Plan go={() => setTab("Review and publish")} />}
      {tab === "Review and publish" && <Review />}
      {tab === "Brand kit" && <Kit />}
      {tab === "Learnings" && <Learnings />}
    </>
  );
}
