import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

export const Ctx = createContext({ days: 30, today: null });

export async function tool(name, args = {}) {
  const r = await fetch(`/api/tools/${name}`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(args) });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `${name} failed (${r.status})`);
  return r.json();
}

/** Calls a tool and re-calls when its arguments or the global date range change. dated=false ignores the range. */
export function useTool(name, args = {}, dated = true) {
  const { days, today } = useContext(Ctx);
  const [state, set] = useState({ loading: true });
  const [tick, setTick] = useState(0);
  const key = JSON.stringify(args);
  useEffect(() => {
    if (!today) return;
    let live = true;
    const a = { ...args };
    if (dated) {
      const d = new Date(today + "T00:00:00Z");
      d.setUTCDate(d.getUTCDate() - days + 1);
      a.start = d.toISOString().slice(0, 10);
      a.end = today;
    }
    set((s) => ({ ...s, loading: true }));
    tool(name, a).then((data) => live && set({ data }), (error) => live && set({ error: error.message }));
    return () => { live = false; };
  }, [name, key, days, today, dated, tick]);
  return { ...state, reload: useCallback(() => setTick((t) => t + 1), []) };
}

export const f = {
  money: (v) => (v == null ? "–" : (v < 0 ? "-$" : "$") + Math.abs(v).toLocaleString("en-US", { maximumFractionDigits: Math.abs(v) < 100 ? 2 : 0 })),
  num: (v) => (v == null ? "–" : Number(v).toLocaleString("en-US", { maximumFractionDigits: 1 })),
  pct: (v) => (v == null ? "–" : `${v}%`),
  x: (v) => (v == null ? "–" : `${Number(v).toFixed(2)}x`),
  signed: (v) => (v == null ? "–" : `${v > 0 ? "+" : ""}${v}%`),
  label: (s) => String(s ?? "").replace(/_/g, " "),
};
const fmt = (kind, v, row) => (typeof kind === "function" ? kind(v, row) : (f[kind] || ((x) => x ?? "–"))(v));

export function Loader({ q, children }) {
  if (q.error) return <div className="note bad">{q.error}</div>;
  if (!q.data) return <div className="note">Loading…</div>;
  return <div className={q.loading ? "fading" : ""}>{children(q.data)}</div>;
}

export function Headline({ children }) {
  return children ? <p className="headline">{children}</p> : null;
}

export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => (
        <button key={t} role="tab" aria-selected={t === value} className={t === value ? "on" : ""} onClick={() => onChange(t)}>{t}</button>
      ))}
    </div>
  );
}

export function Select({ label, value, onChange, options }) {
  return (
    <label className="select">
      <span>{label}</span>
      <select value={value ?? ""} onChange={(e) => onChange(e.target.value)}>
        {options.map((o) => (Array.isArray(o) ? <option key={o[0]} value={o[0]}>{o[1]}</option> : <option key={o} value={o}>{f.label(o) || "Any"}</option>))}
      </select>
    </label>
  );
}

export function Card({ title, right, children, className = "" }) {
  return (
    <section className={`card ${className}`}>
      {(title || right) && <header><h3>{title}</h3><div>{right}</div></header>}
      {children}
    </section>
  );
}

export function Kpis({ items }) {
  return (
    <div className="kpis">
      {items.map((k) => (
        <div className="kpi" key={k.label}>
          <span>{k.label}</span>
          <strong>{fmt(k.f || "num", k.value)}</strong>
          {k.change != null && <em className={(k.change >= 0) === !k.lowGood ? "up" : "down"}>{f.signed(k.change)} vs previous</em>}
          {k.sub && <em>{k.sub}</em>}
        </div>
      ))}
    </div>
  );
}

/** cols: [{k, label, f, cls}] */
export function Table({ cols, rows, onRow, max = 200, initialSort }) {
  const [sort, setSort] = useState(initialSort || null);
  const sorted = useMemo(() => {
    if (!sort) return rows;
    const s = [...rows].sort((a, b) => (a[sort.k] > b[sort.k] ? 1 : a[sort.k] < b[sort.k] ? -1 : 0));
    return sort.desc ? s.reverse() : s;
  }, [rows, sort]);
  if (!rows?.length) return <div className="note">Nothing to show.</div>;
  return (
    <div className="tablewrap">
      <table>
        <thead>
          <tr>{cols.map((c) => (
            <th key={c.k} className={c.f && c.f !== "label" && typeof c.f !== "function" ? "r" : ""}
              onClick={() => setSort((s) => ({ k: c.k, desc: s?.k === c.k ? !s.desc : true }))}>
              {c.label || f.label(c.k)}{sort?.k === c.k ? (sort.desc ? " ↓" : " ↑") : ""}
            </th>))}</tr>
        </thead>
        <tbody>
          {sorted.slice(0, max).map((r, i) => (
            <tr key={r.id ?? r.key ?? i} onClick={onRow ? () => onRow(r) : undefined} className={onRow ? "click" : ""}>
              {cols.map((c) => {
                const v = r[c.k];
                const neg = typeof v === "number" && v < 0 && (c.f === "money" || c.f === "signed");
                return <td key={c.k} className={`${c.f && c.f !== "label" && typeof c.f !== "function" ? "r" : ""} ${neg ? "neg" : ""} ${c.cls || ""}`}>{fmt(c.f, v, r)}</td>;
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Bars({ rows, label, value, fmtv = "num", color = "var(--accent)", sub }) {
  const max = Math.max(...rows.map((r) => Math.abs(r[value] || 0)), 1e-9);
  return (
    <div className="bars">
      {rows.map((r, i) => (
        <div key={i} className="bar">
          <span className="bl">{f.label(r[label])}</span>
          <div className="bt"><i style={{ width: `${(100 * Math.abs(r[value] || 0)) / max}%`, background: (r[value] || 0) < 0 ? "var(--bad)" : color }} /></div>
          <span className="bv">{fmt(fmtv, r[value])}{sub ? <small> {sub(r)}</small> : null}</span>
        </div>
      ))}
    </div>
  );
}

/** independent: each series gets its own vertical scale (for two metrics in different units). */
export function Line({ data, x, series, height = 180, independent = false }) {
  const [hover, setHover] = useState(null);
  if (!data?.length) return null;
  const W = 800, H = height, P = 28;
  const range = (ks) => { const all = data.flatMap((d) => ks.map((k) => d[k] ?? 0)); return [Math.min(0, ...all), Math.max(...all, 1e-9)]; };
  const scales = Object.fromEntries(series.map((s) => [s.k, independent ? range([s.k]) : range(series.map((t) => t.k))]));
  const X = (i) => P + (i * (W - 2 * P)) / Math.max(1, data.length - 1);
  const Ys = (k) => (v) => { const [lo, hi] = scales[k]; return H - P - ((v - lo) * (H - 2 * P)) / (hi - lo); };
  const Y = Ys(series[0].k);
  return (
    <div className="line">
      <svg viewBox={`0 0 ${W} ${H}`} onMouseLeave={() => setHover(null)}
        onMouseMove={(e) => { const b = e.currentTarget.getBoundingClientRect(); setHover(Math.max(0, Math.min(data.length - 1, Math.round((((e.clientX - b.left) / b.width) * W - P) / ((W - 2 * P) / Math.max(1, data.length - 1)))))); }}>
        <line x1={P} x2={W - P} y1={Y(0)} y2={Y(0)} stroke="var(--line)" />
        {series.map((s) => {
          // a missing value (null) breaks the line instead of drawing a false zero
          const segs = [[]];
          data.forEach((d, i) => { if (d[s.k] == null) { if (segs[segs.length - 1].length) segs.push([]); } else segs[segs.length - 1].push(`${X(i)},${Ys(s.k)(d[s.k])}`); });
          return segs.filter((g) => g.length).map((g, j) => <polyline key={`${s.k}${j}`} fill="none" stroke={s.color} strokeWidth="2.2" points={g.join(" ")} />);
        })}
        {hover != null && <line x1={X(hover)} x2={X(hover)} y1={P / 2} y2={H - P} stroke="var(--muted)" strokeDasharray="3 3" />}
        <text x={P} y={H - 6} className="ax">{data[0][x]}</text>
        <text x={W - P} y={H - 6} textAnchor="end" className="ax">{data[data.length - 1][x]}</text>
      </svg>
      <div className="legend">
        {series.map((s) => <span key={s.k}><i style={{ background: s.color }} />{s.label}{hover != null ? `: ${fmt(s.f || "num", data[hover][s.k])}` : ""}</span>)}
        {hover != null && <span className="muted">{data[hover][x]}</span>}
      </div>
    </div>
  );
}

export const Tag = ({ children, tone }) => <span className={`tag ${tone || ""}`}>{f.label(children)}</span>;

/** A stand-in for the ad itself: this build has copy and tags, not image or video files. */
export function Creative({ ad, metrics = [], onClick, footer, small }) {
  const video = String(ad.format || "").includes("video");
  return (
    <article className={`creative ${small ? "small" : ""}`} onClick={onClick} tabIndex={onClick ? 0 : undefined}>
      <div className="thumb" style={{ background: ad.color || "#888" }}>
        <span className="fmt">{video ? "▶ " : ""}{f.label(ad.format)}</span>
        <b>{ad.headline}</b>
        {ad.brand && <span className="brand">{ad.brand}</span>}
      </div>
      <div className="cbody">
        {ad.name && <div className="cname" title={ad.name}>{ad.name}</div>}
        <div className="tags">{["hook", "angle", "offer", "creator"].filter((k) => ad[k] && ad[k] !== "none").map((k) => <Tag key={k}>{ad[k]}</Tag>)}</div>
        {metrics.length > 0 && <dl>{metrics.map((m) => <div key={m.k}><dt>{m.label}</dt><dd className={typeof ad[m.k] === "number" && ad[m.k] < 0 ? "neg" : ""}>{fmt(m.f, ad[m.k])}</dd></div>)}</dl>}
        {footer}
      </div>
    </article>
  );
}

export function Drawer({ title, onClose, children }) {
  useEffect(() => {
    const h = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [onClose]);
  return (
    <div className="scrim" onClick={onClose}>
      <aside className="drawer" onClick={(e) => e.stopPropagation()} role="dialog" aria-label={title}>
        <header><h3>{title}</h3><button className="ghost" onClick={onClose}>Close</button></header>
        {children}
      </aside>
    </div>
  );
}

export function Btn({ children, onClick, kind = "", disabled }) {
  const [busy, setBusy] = useState(false);
  return (
    <button className={kind} disabled={disabled || busy} onClick={async (e) => { e.stopPropagation(); setBusy(true); try { await onClick(); } finally { setBusy(false); } }}>
      {busy ? "…" : children}
    </button>
  );
}

export const Copy = ({ text, label = "Copy" }) => {
  const [done, setDone] = useState(false);
  return <button className="ghost" onClick={() => { navigator.clipboard?.writeText(text); setDone(true); setTimeout(() => setDone(false), 1500); }}>{done ? "Copied" : label}</button>;
};


/** "#/production?batch=B1206-01" -> { path: "production", params: { batch: "B1206-01" } }. Survives a reload. */
export function parseHash() {
  const [path, query = ""] = location.hash.slice(2).split("?");
  return { path, params: Object.fromEntries(new URLSearchParams(query)) };
}

export function useHashParams() {
  const [h, setH] = useState(parseHash());
  useEffect(() => {
    const on = () => setH(parseHash());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return h.params;
}
