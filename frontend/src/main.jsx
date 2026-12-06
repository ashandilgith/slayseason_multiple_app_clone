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

const NAV = [
  ["Overview", [["overview", "Business overview", Overview], ["daily", "Daily performance", Daily], ["reviews", "Reviews & decisions", Reviews]]],
  ["Business", [
    ["paid-media", "Paid media", () => <Marketer only={["Overview", "Attribution", "Campaigns", "Anomalies", "Suggestions"]} />],
    ["creatives", "Creatives", Creatives],
    ["products", "Products", () => <Finaloop only={["Products", "Inventory"]} />],
    ["finance", "Finance", () => <Finaloop only={["P&L", "Dashboard", "Balance and cash", "Reconciliation", "Bank feed"]} />],
    ["competitors", "Competitors", Foreplay],
    ["intelligence", "Business intelligence", Intelligence]]],
  ["Evidence", [["data", "Data & sources", Data]]],
  ["Cloned apps · full feature set", [
    ["clone-motion", "Motion · creative analytics", Motion],
    ["clone-finaloop", "Finaloop · accounting", Finaloop],
    ["clone-foreplay", "Foreplay · ad research", Foreplay],
    ["clone-cuttable", "Cuttable · ad production", Cuttable],
    ["clone-marketer", "Marketer · marketing agent", Marketer],
    ["clone-pixel", "Pixel and heat maps", Signal]]],
];
const FLAT = NAV.flatMap(([group, items]) => items.map((i) => [...i, group]));
const PERIODS = [[7, "Last 7 days"], [14, "Last 14 days"], [30, "Last 30 days"], [60, "Last 60 days"], [90, "Last 90 days"]];

function App() {
  const [meta, setMeta] = useState(null);
  const [days, setDays] = useState(30);
  const [jarvis, setJarvis] = useState(false);
  const [route, setRoute] = useState(location.hash.slice(2).split("?")[0] || "overview");
  useEffect(() => {
    fetch("/api/meta").then((r) => r.json()).then(setMeta);
    const h = () => setRoute(location.hash.slice(2).split("?")[0] || "overview");
    window.addEventListener("hashchange", h);
    return () => window.removeEventListener("hashchange", h);
  }, []);
  const share = location.pathname.match(/^\/share\/(\w+)\/([\w-]+)/);
  if (share) return <Share kind={share[1]} token={share[2]} />;
  const cur = FLAT.find((n) => n[0] === route) || FLAT[0];
  const Page = cur[2];
  const go = (r) => { location.hash = `#/${r}`; window.scrollTo(0, 0); };
  return (
    <Ctx.Provider value={{ days, today: meta?.today }}>
      <div className="shell slay">
        <nav>
          <div className="logo"><i>⚡</i>SlaySeason<b>.</b></div>
          {meta && <div className="ws"><span>{meta.store.name.split(" ").map((w) => w[0]).join("")}</span><div><b>{meta.store.name}</b><small>{meta.workspace === "import" ? "Imported packet" : "Invented test workspace"}</small></div></div>}
          {NAV.map(([group, items]) => (
            <div key={group} className="group">
              <h6>{group}</h6>
              {items.map(([k, label]) => <a key={k} href={`#/${k}`} className={k === cur[0] ? "on" : ""}>{label}</a>)}
            </div>
          ))}
          <div className="navfoot"><b>Not in this build</b><span>Live connections · sign-in</span><span>Jarvis: {meta?.agent_mode === "simulated" ? "simulated model" : meta?.agent_mode}</span></div>
        </nav>
        <main>
          <header className="top">
            <div className="crumb">{cur[3]} <span>›</span> <b>{cur[1]}</b></div>
            <button className="jarvis" onClick={() => setJarvis(true)}>✦ Jarvis</button>
          </header>
          <div className="period"><label>Reporting period <select value={days} onChange={(e) => setDays(Number(e.target.value))}>{PERIODS.map(([d, l]) => <option key={d} value={d}>{l}</option>)}</select></label><span className="muted">Compared with the same number of days before · data to {meta?.today}</span></div>
          <h1>{cur[1]}</h1>
          {meta ? <Page go={go} /> : <div className="note">Loading…</div>}
        </main>
        {jarvis && <Drawer title="Jarvis" onClose={() => setJarvis(false)}><Agent compact /></Drawer>}
      </div>
    </Ctx.Provider>
  );
}

createRoot(document.getElementById("root")).render(<StrictMode><App /></StrictMode>);
