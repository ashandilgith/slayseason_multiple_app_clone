import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import { Ctx } from "./ui.jsx";
import Home, { Agent, Workspace } from "./pages/Home.jsx";
import Motion from "./pages/Motion.jsx";
import Finaloop from "./pages/Finaloop.jsx";
import Foreplay from "./pages/Foreplay.jsx";
import Cuttable from "./pages/Cuttable.jsx";
import Marketer from "./pages/Marketer.jsx";
import Signal from "./pages/Signal.jsx";
import Share from "./pages/Share.jsx";

const NAV = [
  ["home", "Command centre", "Everything in one place", Home],
  ["marketing", "Marketing", "Blended performance, attribution, budget moves", Marketer],
  ["creatives", "Creatives", "What is working in the ads and why", Motion],
  ["research", "Research", "Competitor ads, swipe file, briefs", Foreplay],
  ["production", "Production", "Plan, generate, review and package ads", Cuttable],
  ["finance", "Finance", "P&L, margins, stock, cash", Finaloop],
  ["signal", "Pixel and heat maps", "What visitors do on the store", Signal],
  ["agent", "Agent", "One agent over every tool", Agent],
  ["workspace", "Workspace", "Import a store packet or reset to the demo", Workspace],
];

function App() {
  const [meta, setMeta] = useState(null);
  const [days, setDays] = useState(30);
  const [route, setRoute] = useState(location.hash.slice(2).split("?")[0] || "home");
  useEffect(() => {
    fetch("/api/meta").then((r) => r.json()).then(setMeta);
    const h = () => setRoute(location.hash.slice(2).split("?")[0] || "home");
    window.addEventListener("hashchange", h);
    return () => window.removeEventListener("hashchange", h);
  }, []);
  const share = location.pathname.match(/^\/share\/(\w+)\/([\w-]+)/);
  if (share) return <Share kind={share[1]} token={share[2]} />;
  const cur = NAV.find((n) => n[0] === route) || NAV[0];
  const Page = cur[3];
  const go = (r) => { location.hash = `#/${r}`; };
  return (
    <Ctx.Provider value={{ days, today: meta?.today }}>
      <div className="shell">
        <nav>
          <div className="logo">SlaySeason</div>
          {NAV.map(([k, label]) => <a key={k} href={`#/${k}`} className={k === cur[0] ? "on" : ""}>{label}</a>)}
          <div className="navfoot">
            {meta && <><b>{meta.store.name}</b><span>{meta.workspace === "import" ? "Imported packet" : "Invented demo store"}</span><span>Data to {meta.today}</span><span>Agent: {meta.agent_mode === "simulated" ? "simulated model" : meta.agent_mode}</span></>}
          </div>
        </nav>
        <main>
          <header className="top">
            <div><h1>{cur[1]}</h1><p className="muted">{cur[2]}</p></div>
            <div className="range" role="group" aria-label="Date range">{[7, 14, 30, 60, 90].map((d) => <button key={d} className={d === days ? "on" : ""} onClick={() => setDays(d)}>{d}d</button>)}</div>
          </header>
          {meta ? <Page go={go} /> : <div className="note">Loading…</div>}
        </main>
      </div>
    </Ctx.Provider>
  );
}

createRoot(document.getElementById("root")).render(<StrictMode><App /></StrictMode>);
