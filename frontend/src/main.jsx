import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import "./slay.css";
import { Ctx, Drawer, Tabs } from "./ui.jsx";
import { Agent, Workspace } from "./pages/Home.jsx";
import Motion from "./pages/Motion.jsx";
import Finaloop from "./pages/Finaloop.jsx";
import Foreplay from "./pages/Foreplay.jsx";
import Cuttable from "./pages/Cuttable.jsx";
import Marketer from "./pages/Marketer.jsx";
import Signal from "./pages/Signal.jsx";
import Share from "./pages/Share.jsx";
import { Daily, Feed, Overview, Sources } from "./pages/Insights.jsx";
import { MEASURE_TABS } from "./pages/Measure.jsx";
import Ledger from "./pages/Ledger.jsx";
import Decisions, { AmazonSettlements } from "./pages/Decisions.jsx";
import PaidMedia from "./pages/PaidMedia.jsx";
import { Btn, tool, useTool } from "./ui.jsx";

function Creatives() {
  const fromBrief = new URLSearchParams(location.hash.split("?")[1] || "");  // a brief just sent to production lands on the board
  const [t, setT] = useState(fromBrief.get("board") === "production" || fromBrief.get("batch") ? "Production board" : "Performance");
  return (<><Tabs tabs={["Performance", "Production board"]} value={t} onChange={setT} />{t === "Performance" ? <Motion /> : <Cuttable />}</>);
}
function Intelligence({ go }) {
  const [t, setT] = useState("Insights");
  return (<><Tabs tabs={["Insights", "Weekly recap", "Month comparison"]} value={t} onChange={setT} />
    {t === "Insights" && <Feed go={go} />}{t === "Weekly recap" && <Marketer only={["Weekly recap"]} />}{t === "Month comparison" && <Finaloop only={["P&L"]} />}</>);
}
function Data() {
  const [t, setT] = useState("Sources");
  return (<><Tabs tabs={["Sources", "Workspace", "Pixel and heat maps"]} value={t} onChange={setT} />{t === "Sources" ? <Sources /> : t === "Workspace" ? <Workspace /> : <Signal />}</>);
}
function Reviews() {
  return (<><Marketer only={["Approvals"]} /><h5>Questions asked and the evidence behind each answer</h5><Agent /></>);
}

function Toolkits({ refresh }) {
  const q = useTool("toolkits.list", {}, false);
  return q.data ? (
    <>
      <p className="headline">{q.data.headline}. Like Semrush, each toolkit is a focused set of screens with its own menu; switch off what you do not use and it leaves the navigation.</p>
      <div className="tablewrap"><table><tbody>{q.data.rows.map((t) => (
        <tr key={t.key}><td><b>{t.name}</b></td><td>{t.for}</td><td>{t.always_on ? <span className="muted">Always on</span> :
          <Btn kind={t.on ? "" : "primary"} onClick={async () => { await tool("toolkits.set", { key: t.key, on: !t.on }); q.reload(); refresh(); }}>{t.on ? "Switch off" : "Switch on"}</Btn>}</td></tr>))}</tbody></table></div>
    </>) : <div className="note">Loading…</div>;
}

// Toolkits (Semrush-style): every screen belongs to one toolkit; the switcher picks the toolkit, the menu shows its screens.
const NAV = [
  ["v1", "V1 · Leo's five screens", [["v1-paid", "Paid Media", PaidMedia], ["v1-creative", "Creative Performance", Motion],
    ["v1-products", "Products", MEASURE_TABS["Product analytics"]], ["v1-competitors", "Competitors", Foreplay], ["v1-bi", "Business Intelligence", Decisions]]],
  ["home", "Home", [["overview", "Business overview", Overview], ["decisions", "Decision inbox", Decisions], ["daily", "Daily performance", Daily], ["reviews", "Reviews & decisions", Reviews],
    ["intelligence", "Business intelligence", Intelligence]]],
  ["measurement", "Measurement", Object.entries(MEASURE_TABS).map(([label, C], i) => [`measure-${i}`, label, C])],
  ["marketing", "Marketing", [["paid-v1", "Paid media by month", PaidMedia], ["paid-media", "Paid media", () => <Marketer only={["Overview", "Attribution", "Campaigns", "Anomalies", "Suggestions"]} />],
    ["clone-marketer", "All marketing screens", Marketer]]],
  ["creative", "Creative", [["creatives", "Creatives", Creatives], ["clone-motion", "Creative analytics (all)", Motion]]],
  ["research", "Research", [["competitors", "Competitors & swipe file", Foreplay]]],
  ["production", "Production", [["clone-cuttable", "Production", Cuttable]]],
  ["finance", "Finance", [["finance", "Finance", () => <Finaloop only={["P&L", "Dashboard", "Balance and cash", "Reconciliation", "Bank feed"]} />],
    ["ledger", "Ledger & books", Ledger], ["amazon", "Amazon settlements", AmazonSettlements], ["products", "Products & stock", () => <Finaloop only={["Products", "Inventory"]} />], ["clone-finaloop", "All finance screens", Finaloop]]],
  ["data", "Data & pixel", [["data", "Data & sources", Data], ["clone-pixel", "Pixel and heat maps", Signal], ["toolkits", "Toolkits", Toolkits]]],
];
const JARVIS_ASK = {
  v1: ["What decisions should I make this month?", "Is Meta tracking broken?", "Which product is working?"],
  home: ["What decisions should I make this week?", "What changed this week?"],
  measurement: ["What does a linear attribution model say about Meta?", "Is Meta spend correlated with sales?", "What is our customer lifetime value by cohort?"],
  marketing: ["Where should I invest more?", "Is Meta tracking broken?", "Which campaigns are below target?"],
  creative: ["What static images work?", "Which ads are fatiguing?", "What should we make next?"],
  research: ["What are competitors launching?", "What hooks are competitors running longest?"],
  production: ["Which briefs are in production?"],
  finance: ["Does the trial balance balance?", "Will we run out of cash in the next 13 weeks?", "Which product is working?"],
  data: ["Is the pixel working?", "Which pages lose visitors?"],
};
const FLAT = NAV.flatMap(([key, group, items]) => items.map((i) => [...i, group, key]));
const PERIODS = [[7, "Last 7 days"], [14, "Last 14 days"], [30, "Last 30 days"], [60, "Last 60 days"], [90, "Last 90 days"]];

function App() {
  const [meta, setMeta] = useState(null);
  const [days, setDays] = useState(30);
  const [jarvis, setJarvis] = useState(false);
  const [route, setRoute] = useState(location.hash.slice(2).split("?")[0] || "overview");
  const [kits, setKits] = useState(null);
  const loadKits = () => tool("toolkits.list").then((r) => setKits(Object.fromEntries(r.rows.map((t) => [t.key, t.on]))), () => setKits({}));
  useEffect(() => {
    loadKits();
    fetch("/api/meta").then((r) => r.json()).then(setMeta);
    const h = () => setRoute(location.hash.slice(2).split("?")[0] || "overview");
    window.addEventListener("hashchange", h);
    return () => window.removeEventListener("hashchange", h);
  }, []);
  const share = location.pathname.match(/^\/share\/(\w+)\/([\w-]+)/);
  if (share) return <Share kind={share[1]} token={share[2]} />;
  const cur = FLAT.find((n) => n[0] === route) || FLAT[0];
  const Page = cur[2];
  const kit = NAV.find((n) => n[0] === cur[4]);
  const shown = NAV.filter(([k]) => !kits || kits[k] !== false);
  const go = (r) => { location.hash = `#/${r}`; window.scrollTo(0, 0); };
  return (
    <Ctx.Provider value={{ days, today: meta?.today }}>
      <div className="shell slay">
        <nav>
          <div className="logo"><i>⚡</i>SlaySeason<b>.</b></div>
          {meta && <div className="ws"><span>{meta.store.name.split(" ").map((w) => w[0]).join("")}</span><div><b>{meta.store.name}</b><small>{meta.workspace === "import" ? "Imported packet" : "Invented test workspace"}</small></div></div>}
          <div className="group">
            <h6>Toolkits</h6>
            <select className="kitpick" aria-label="Toolkit" value={kit[0]} onChange={(e) => go(NAV.find((n) => n[0] === e.target.value)[2][0][0])}>
              {shown.map(([k, name]) => <option key={k} value={k}>{name}</option>)}
            </select>
          </div>
          <div className="group">
            <h6>{kit[1]}</h6>
            {kit[2].map(([k, label]) => <a key={k} href={`#/${k}`} className={k === cur[0] ? "on" : ""}>{label}</a>)}
          </div>
          <div className="navfoot"><b>Not in this build</b><span>Live connections · sign-in</span><span>Jarvis: {meta?.agent_mode === "simulated" ? "simulated model" : meta?.agent_mode}</span></div>
        </nav>
        <main>
          <header className="top">
            <div className="crumb">{cur[3]} <span>›</span> <b>{cur[1]}</b></div>
            <button className="jarvis" onClick={() => setJarvis(true)}>✦ Jarvis</button>
          </header>
          <div className="period"><label>Reporting period <select value={days} onChange={(e) => setDays(Number(e.target.value))}>{PERIODS.map(([d, l]) => <option key={d} value={d}>{l}</option>)}</select></label><span className="muted">Compared with the same number of days before · data to {meta?.today}</span></div>
          <h1>{cur[1]}</h1>
          {meta ? <Page go={go} refresh={loadKits} /> : <div className="note">Loading…</div>}
        </main>
        {jarvis && <Drawer title={`Jarvis · ${cur[1]}`} onClose={() => setJarvis(false)}><Agent compact suggest={JARVIS_ASK[cur[4]]} /></Drawer>}
      </div>
    </Ctx.Provider>
  );
}

createRoot(document.getElementById("root")).render(<StrictMode><App /></StrictMode>);
