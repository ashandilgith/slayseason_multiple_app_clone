import { Fragment, useState } from "react";
import { Btn, Card, Headline, Kpis, Line, Loader, Table, Tabs, Tag, f, tool, useTool } from "../ui.jsx";

const KPI = { net_revenue: ["Net revenue", "money"], orders: ["Orders", "num"], ad_spend: ["Ad spend", "money"], mer: ["MER", "x"], new_customers: ["New customers", "num"], blended_cac: ["Blended CAC", "money", true], aov: ["AOV", "money"], contribution: ["Contribution", "money"] };

function Overview() {
  const q = useTool("marketer.overview");
  return (
    <Loader q={q}>{(d) => (
      <>
        <Headline>{d.headline}</Headline>
        <Kpis items={d.kpis.map((k) => ({ label: KPI[k.key][0], f: KPI[k.key][1], lowGood: KPI[k.key][2], value: k.value, change: k.change_pct }))} />
        <Card title="Revenue and ad spend per day"><Line data={d.daily} x="date" height={220} series={[{ k: "revenue", label: "Revenue", color: "var(--accent)", f: "money" }, { k: "spend", label: "Ad spend", color: "var(--bad)", f: "money" }]} /></Card>
        <Card title="Channels: what each platform claims against what the store saw">
          <Table cols={[{ k: "channel", f: "label" }, { k: "spend", f: "money" }, { k: "platform_purchases", label: "Claimed purchases", f: "num" }, { k: "platform_roas", label: "Platform ROAS", f: "x" }, { k: "store_orders", f: "num" }, { k: "store_revenue", f: "money" }, { k: "store_roas", label: "Store ROAS", f: "x" }, { k: "contribution", f: "money" }]} rows={d.channels} />
        </Card>
      </>
    )}</Loader>
  );
}

function Attribution() {
  const q = useTool("marketer.attribution");
  return (
    <Loader q={q}>{(d) => (
      <>
        <Headline>{d.headline}</Headline>
        <Kpis items={[{ label: "Shopify revenue", f: "money", value: d.shopify_revenue }, { label: "Sum of everyone's claims", f: "money", value: d.sum_of_claims }, { label: "Claims as share of revenue", f: "pct", value: d.claims_vs_actual_pct }, { label: "Revenue with no source", f: "pct", value: d.untagged_share_pct }]} />
        <Card><Table cols={[{ k: "source", f: "label" }, { k: "spend", f: "money" }, { k: "claimed_purchases", f: "num" }, { k: "store_orders", label: "Store orders (UTM)", f: "num" }, { k: "over_claim_pct", label: "Over-claim", f: "signed" }, { k: "claimed_revenue", f: "money" }, { k: "store_revenue", f: "money" }, { k: "platform_roas", f: "x" }, { k: "store_roas", f: "x" }]} rows={d.rows} />
          <p className="muted">{d.note}</p></Card>
      </>
    )}</Loader>
  );
}

function Campaigns() {
  const q = useTool("marketer.campaigns");
  const [open, setOpen] = useState({});
  return (
    <Loader q={q}>{(d) => (
      <>
        <Headline>{d.headline}</Headline>
        <Card><div className="tablewrap"><table>
          <thead><tr><th>Campaign / ad</th><th>Platform</th><th className="r">Spend</th><th className="r">Platform ROAS</th><th className="r">Store ROAS</th><th className="r">CPA</th><th className="r">Contribution</th></tr></thead>
          <tbody>{d.rows.map((c) => (
            <Fragment key={c.campaign_id}>
              <tr className="click sub" onClick={() => setOpen({ ...open, [c.campaign_id]: !open[c.campaign_id] })}>
                <td>{open[c.campaign_id] ? "▾" : "▸"} {c.campaign} <small className="muted">{c.ads} ads</small></td><td>{c.platform}</td><td className="r">{f.money(c.spend)}</td><td className="r">{f.x(c.roas)}</td><td className="r">{f.x(c.store_roas)}</td><td className="r">{f.money(c.cpa)}</td><td className={`r ${c.contribution < 0 ? "neg" : ""}`}>{f.money(c.contribution)}</td>
              </tr>
              {open[c.campaign_id] && c.children.map((a) => (
                <tr key={a.id}><td className="indent">{a.name} {a.status !== "active" && <Tag>{a.status}</Tag>}</td><td></td><td className="r">{f.money(a.spend)}</td><td className="r">{f.x(a.roas)}</td><td className="r">{f.x(a.store_roas)}</td><td className="r">{f.money(a.cpa)}</td><td className={`r ${a.contribution < 0 ? "neg" : ""}`}>{f.money(a.contribution)}</td></tr>
              ))}
            </Fragment>
          ))}</tbody>
        </table></div></Card>
      </>
    )}</Loader>
  );
}

function Anomalies() {
  const q = useTool("marketer.anomalies", {}, false);
  return (
    <Loader q={q}>{(d) => (
      <>
        <Headline>{d.headline}</Headline>
        <Card><Table cols={[{ k: "severity", f: (s) => <Tag tone={s}>{s === "bad" ? "worse" : "better"}</Tag> }, { k: "where", f: "label" }, { k: "metric", f: "label" }, { k: "last_7d", label: "Last 7 days", f: "num" }, { k: "prior_21d_avg", label: "Prior 21 days", f: "num" }, { k: "change_pct", label: "Change", f: "signed" }, { k: "likely_driver", f: "label" }]} rows={d.rows} /></Card>
      </>
    )}</Loader>
  );
}

const KIND = { scale_budget: ["scale", "good"], pause_ad: ["pause", "bad"], review_ad: ["review", "warn"], refresh_creative: ["refresh", "warn"], publish_ads: ["publish", "good"] };

function Suggestions({ go }) {
  const q = useTool("marketer.suggestions", {}, false);
  const g = useTool("marketer.goals", {}, false);
  return (
    <>
      <Loader q={g}>{(d) => (
        <Card title="Your rules">
          <Headline>{d.headline}</Headline>
          <div className="filters">{[["breakeven_roas", "Break-even ROAS"], ["target_cpa", "Target CPA ($)"], ["max_daily_budget_change_pct", "Max budget step (%)"], ["monthly_ad_budget", "Monthly ad budget ($)"]].map(([k, label]) => (
            <label className="select" key={k}><span>{label}</span><input type="number" step="any" defaultValue={d.goals[k]} onBlur={async (e) => { await tool("marketer.goals_update", { changes: JSON.stringify({ [k]: Number(e.target.value) }) }); g.reload(); q.reload(); }} /></label>))}</div>
        </Card>)}</Loader>
      <Loader q={q}>{(d) => (
        <>
          <Headline>{d.headline}</Headline>
          <div className="filters"><Btn kind="primary" onClick={async () => { await tool("marketer.suggestions", { queue: true }); go(); }}>Send all to approvals</Btn></div>
          {d.limit && <div className={`note ${d.holds.length ? "bad" : ""}`}>Owner's limit: {d.limit.max_budget_shift_pct_per_week}% a week, which is at most {f.money(d.limit.most_daily_budget_that_may_be_added)} of daily budget added on {f.money(d.limit.ad_spend_last_7_days)} spent in the last 7 days. These suggestions add {f.money(d.limit.daily_budget_added_by_these_suggestions)}.{d.holds.length ? ` Increases are held: ${d.holds.join("; ")}.` : ""}</div>}
          {d.held.length > 0 && <Card title="Increases held back"><Table cols={[{ k: "name", f: "label" }, { k: "store_roas", f: "x" }, { k: "contribution", f: "money" }, { k: "held_because", f: "label" }]} rows={d.held} /></Card>}
          <Card><Table cols={[{ k: "kind", f: (k) => <Tag tone={KIND[k]?.[1]}>{KIND[k]?.[0] || k}</Tag> }, { k: "title", f: "label" }, { k: "why", f: "label" }, { k: "from_daily", label: "Daily now", f: "money" }, { k: "to_daily", label: "Daily after", f: "money" }, { k: "impact_14d", label: "Contribution / 14d", f: "money" }]} rows={d.rows} /></Card>
        </>
      )}</Loader>
    </>
  );
}

function Approvals() {
  const q = useTool("marketer.actions", {}, false);
  const decide = (id, decision) => async () => { await tool("marketer.action_decide", { action_id: id, decision }); q.reload(); };
  return (
    <Loader q={q}>{(d) => (
      <>
        <Headline>{d.headline}</Headline>
        <div className="note">Approving records your decision. This build has no write access to Meta, Google or TikTok, so you make the change there yourself.</div>
        <Card><Table cols={[{ k: "created", f: "label" }, { k: "app", label: "From", f: "label" }, { k: "kind", f: (k) => <Tag tone={KIND[k]?.[1]}>{KIND[k]?.[0] || k}</Tag> }, { k: "title", f: "label" }, { k: "detail", label: "Why", f: (x) => x.why || (x.ads ? `${x.ads.length} ads, +${f.money(x.added_daily_budget)}/day` : "") },
          { k: "status", f: (s, r) => s === "pending" ? <span className="inline"><Btn kind="primary" onClick={decide(r.id, "approve")}>Approve</Btn><Btn onClick={decide(r.id, "reject")}>Reject</Btn></span> : <Tag tone={s === "approved" ? "good" : "bad"}>{s}</Tag> }]} rows={d.rows} /></Card>
      </>
    )}</Loader>
  );
}

function Recap() {
  const q = useTool("marketer.weekly_recap", {}, false);
  return (
    <Loader q={q}>{(d) => (
      <>
        <Headline>{d.headline}</Headline>
        <Kpis items={Object.keys(d.this_week).map((k) => ({ label: KPI[k][0], f: KPI[k][1], lowGood: KPI[k][2], value: d.this_week[k], change: d.last_week[k] ? Math.round((1000 * (d.this_week[k] - d.last_week[k])) / Math.abs(d.last_week[k])) / 10 : null }))} />
        <div className="two">
          <Card title="Best ad this week"><p className="copy"><b>{d.best_ad.name}</b><br />Contribution {f.money(d.best_ad.contribution)} on {f.money(d.best_ad.spend)} spend, store ROAS {f.x(d.best_ad.store_roas)}</p></Card>
          <Card title="Worst ad this week"><p className="copy"><b>{d.worst_ad.name}</b><br />Contribution {f.money(d.worst_ad.contribution)} on {f.money(d.worst_ad.spend)} spend, store ROAS {f.x(d.worst_ad.store_roas)}</p></Card>
        </div>
        <div className="two">
          <Card title="Biggest changes"><Table cols={[{ k: "where", f: "label" }, { k: "metric", f: "label" }, { k: "change_pct", label: "Change", f: "signed" }]} rows={d.biggest_changes} /></Card>
          <Card title="Stock risks"><Table cols={[{ k: "sku", f: "label" }, { k: "days_of_cover", f: "num" }, { k: "status", f: "label" }]} rows={d.stock_risks} /></Card>
        </div>
        {d.decision && <Card title="The one decision"><p className="copy"><b>{d.decision.title}</b><br />{d.decision.why}</p></Card>}
      </>
    )}</Loader>
  );
}

const TABS = ["Overview", "Attribution", "Campaigns", "Anomalies", "Suggestions", "Approvals", "Weekly recap"];

export default function Marketer({ only }) {
  const tabs = only || TABS;
  const [tab, setTab] = useState(tabs[0]);
  return (
    <>
      {tabs.length > 1 && <Tabs tabs={tabs} value={tab} onChange={setTab} />}
      {tab === "Overview" && <Overview />}
      {tab === "Attribution" && <Attribution />}
      {tab === "Campaigns" && <Campaigns />}
      {tab === "Anomalies" && <Anomalies />}
      {tab === "Suggestions" && <Suggestions go={() => setTab("Approvals")} />}
      {tab === "Approvals" && <Approvals />}
      {tab === "Weekly recap" && <Recap />}
    </>
  );
}
