import { useState } from "react";
import { Btn, Card, Copy, Drawer, Headline, Kpis, Line, Loader, Select, Table, Tag, f, tool, useTool } from "../ui.jsx";

const TYPE_TONE = { asset: "good", liability: "warn", equity: "", income: "good", expense: "bad" };

function Chart({ open }) {
  const q = useTool("ledger.chart", {}, false);
  return (
    <Loader q={q}>{(d) => (<>
      <Headline>{d.headline}</Headline>
      {d.closed_through && <p className="muted">Books closed through {d.closed_through}.</p>}
      <Table onRow={(r) => open(r.number)} cols={[{ k: "number", label: "No.", f: "label" }, { k: "name", f: "label" }, { k: "type", f: (v) => <Tag tone={TYPE_TONE[v]}>{v}</Tag> },
        { k: "balance", f: "money" }, { k: "postings", f: "num" }]} rows={d.rows} />
      <p className="muted">Click an account to see its ledger.</p>
    </>)}</Loader>
  );
}

function AccountLedger({ account, setAccount }) {
  const c = useTool("ledger.chart", {}, false);
  const q = useTool("ledger.account", { account });
  return (
    <>
      <Loader q={c}>{(d) => <div className="filters"><Select label="Account" value={account} onChange={setAccount} options={d.rows.map((r) => [r.number, `${r.number} ${r.name}`])} /></div>}</Loader>
      <Loader q={q}>{(d) => (<>
        <Headline>{d.headline}</Headline>
        {d.rows && <><Kpis items={[{ label: "Opening", value: d.opening, f: "money" }, { label: "Closing", value: d.closing, f: "money" }, { label: "Postings", value: d.rows.length }]} />
          <Line data={d.rows} x="date" series={[{ k: "balance", label: "Running balance", color: "#3A86FF", f: "money" }]} />
          <Table cols={[{ k: "date", f: "label" }, { k: "memo", f: "label" }, { k: "debit", f: "money" }, { k: "credit", f: "money" }, { k: "balance", f: "money" }]} rows={[...d.rows].reverse()} /></>}
      </>)}</Loader>
    </>
  );
}

function Journal() {
  const [source, setSource] = useState("");
  const [search, setSearch] = useState("");
  const [one, setOne] = useState(null);
  const q = useTool("ledger.journal", { source: source || null, search: search || null });
  return (
    <>
      <div className="filters">
        <Select label="Source" value={source} onChange={setSource} options={[["", "All"], ["orders", "Orders"], ["bank", "Bank feed"], ["manual", "Manual"], ["opening", "Opening"], ["adjustment", "Adjustments"]]} />
        <label className="select grow"><span>Search memo</span><input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="e.g. payroll, payout" /></label>
      </div>
      <Loader q={q}>{(d) => (<>
        <Headline>{d.headline}</Headline>
        <Table onRow={setOne} cols={[{ k: "date", f: "label" }, { k: "id", label: "Entry", f: "label" }, { k: "source", f: "label" }, { k: "memo", f: "label" }, { k: "debit", label: "Amount", f: "money" }]} rows={d.entries} />
      </>)}</Loader>
      {one && <Drawer title={`${one.id} · ${one.date}`} onClose={() => setOne(null)}>
        <p className="copy">{one.memo}</p>
        <Table cols={[{ k: "account", f: "label" }, { k: "name", f: "label" }, { k: "debit", f: "money" }, { k: "credit", f: "money" }]} rows={one.lines} />
      </Drawer>}
    </>
  );
}

function TrialBalance() {
  const q = useTool("ledger.trial_balance", {}, false);
  return (
    <Loader q={q}>{(d) => (<>
      <Headline>{d.headline}</Headline>
      <Kpis items={[{ label: "Total debits", value: d.total_debit, f: "money" }, { label: "Total credits", value: d.total_credit, f: "money" }, { label: "Balanced", value: d.balanced ? "Yes" : "No", f: "label" }]} />
      <Table cols={[{ k: "number", label: "No.", f: "label" }, { k: "name", f: "label" }, { k: "type", f: "label" }, { k: "debit", f: "money" }, { k: "credit", f: "money" }]} rows={d.rows} />
    </>)}</Loader>
  );
}

function Statements() {
  const q = useTool("ledger.statements");
  const cols = [{ k: "number", label: "No.", f: "label" }, { k: "name", f: "label" }, { k: "amount", f: "money" }];
  return (
    <Loader q={q}>{(d) => (<>
      <Headline>{d.headline}</Headline>
      <div className="two">
        <Card title={`Income statement, ${d.window[0]} to ${d.window[1]}`}>
          <Table cols={cols} rows={[...d.income, { name: "Total income", amount: d.total_income }, ...d.expenses, { name: "Total expenses", amount: d.total_expenses }, { name: "Net income", amount: d.net_income }]} />
        </Card>
        <Card title={`Balance sheet at ${d.balance_sheet.as_of}`}>
          <Table cols={cols} rows={[...d.balance_sheet.assets, { name: "Total assets", amount: d.balance_sheet.total_assets }, ...d.balance_sheet.liabilities,
            { name: "Total liabilities", amount: d.balance_sheet.total_liabilities }, ...d.balance_sheet.equity, { name: "Total equity", amount: d.balance_sheet.total_equity }]} />
          <div className={`note ${d.balance_sheet.balances ? "good" : "bad"}`}>{d.balance_sheet.balances ? "Assets equal liabilities plus equity." : "Does not balance."}</div>
        </Card>
      </div>
    </>)}</Loader>
  );
}

function Forecast() {
  const q = useTool("ledger.cash_forecast", {}, false);
  return (
    <Loader q={q}>{(d) => (<>
      <Headline>{d.headline}</Headline>
      {d.rows && <>
        <Line data={d.rows} x="from" series={[{ k: "closing_cash", label: "Closing cash", color: "#17BEBB", f: "money" }]} />
        <Table cols={[{ k: "week", f: "num" }, { k: "from", f: "label" }, { k: "payouts", f: "money" }, { k: "payroll", f: "money" }, { k: "rent_and_loan", label: "Rent and loan", f: "money" },
          { k: "card_bill", label: "Card bill", f: "money" }, { k: "fulfilment", f: "money" }, { k: "restock", f: "money" }, { k: "net", f: "money" }, { k: "closing_cash", label: "Closing cash", f: "money" }]} rows={d.rows} />
        <Card title="Assumptions">{d.assumptions.map((a) => <p key={a} className="copy">{a}</p>)}</Card>
      </>}
    </>)}</Loader>
  );
}

function EntryAndClose() {
  const c = useTool("ledger.chart", {}, false);
  const [lines, setLines] = useState([{ account: "6700", debit: "", credit: "" }, { account: "1000", debit: "", credit: "" }]);
  const [memo, setMemo] = useState("");
  const [dt, setDt] = useState("");
  const [msg, setMsg] = useState(null);
  const [through, setThrough] = useState("");
  const set = (i, k, v) => setLines(lines.map((l, j) => (j === i ? { ...l, [k]: v } : l)));
  const dr = lines.reduce((a, l) => a + (Number(l.debit) || 0), 0), cr = lines.reduce((a, l) => a + (Number(l.credit) || 0), 0);
  return (
    <Loader q={c}>{(d) => {
      const opts = d.rows.map((r) => [r.number, `${r.number} ${r.name}`]);
      return (<>
        <Card title="Manual journal entry (owner)">
          <div className="filters">
            <label className="select"><span>Date</span><input type="date" value={dt} onChange={(e) => setDt(e.target.value)} /></label>
            <label className="select grow"><span>Memo</span><input value={memo} onChange={(e) => setMemo(e.target.value)} placeholder="e.g. Accrue December rent" /></label>
          </div>
          {lines.map((l, i) => (
            <div className="filters" key={i}>
              <Select label="Account" value={l.account} onChange={(v) => set(i, "account", v)} options={opts} />
              <label className="select"><span>Debit</span><input value={l.debit} onChange={(e) => set(i, "debit", e.target.value)} /></label>
              <label className="select"><span>Credit</span><input value={l.credit} onChange={(e) => set(i, "credit", e.target.value)} /></label>
            </div>))}
          <div className="filters">
            <Btn onClick={() => setLines([...lines, { account: "6700", debit: "", credit: "" }])}>Add line</Btn>
            <span className={Math.abs(dr - cr) < 0.005 && dr > 0 ? "muted" : "neg"}>Debits {f.money(dr)} · credits {f.money(cr)}</span>
            <Btn kind="primary" onClick={async () => { setMsg(await tool("ledger.entry_create", { date: dt || null, memo, lines: JSON.stringify(lines.map((l) => ({ account: l.account, debit: Number(l.debit) || 0, credit: Number(l.credit) || 0 }))) })); c.reload(); }}>Post entry</Btn>
          </div>
        </Card>
        <Card title="Close the books">
          <p className="copy">{d.closed_through ? `Closed through ${d.closed_through}.` : "No period closed yet."} Closing refuses if the trial balance is off or anything is still in suspense.</p>
          <div className="filters">
            <label className="select"><span>Close through</span><input type="date" value={through} onChange={(e) => setThrough(e.target.value)} /></label>
            <Btn kind="primary" onClick={async () => { setMsg(await tool("ledger.close_period", { through: through || null })); c.reload(); }}>Close period</Btn>
          </div>
        </Card>
        {msg && <div className={`note ${msg.ok ? "good" : "bad"}`}>{msg.headline}</div>}
      </>);
    }}</Loader>
  );
}

function Export() {
  const q = useTool("ledger.export");
  return (
    <Loader q={q}>{(d) => (<>
      <Headline>{d.headline}</Headline>
      <div className="filters"><Copy text={d.csv} label="Copy CSV" />
        <a className="btnlink" href={URL.createObjectURL(new Blob([d.csv], { type: "text/csv" }))} download={`journal_${d.window[0]}_${d.window[1]}.csv`}>Download CSV</a></div>
      <p className="muted">Columns: Date, Entry, Account, Account name, Memo, Debit, Credit. QuickBooks and Xero journal imports accept this layout. Uses the reporting period above.</p>
      <pre className="copy" style={{ maxHeight: 320, overflow: "auto" }}>{d.csv.split("\n").slice(0, 30).join("\n")}</pre>
    </>)}</Loader>
  );
}

export default function Ledger() {
  const [t, setT] = useState("Chart of accounts");
  const [account, setAccount] = useState("1000");
  const open = (a) => { setAccount(a); setT("Account ledger"); };
  const TABS = ["Chart of accounts", "Journal", "Account ledger", "Trial balance", "Statements", "Cash forecast", "Entries and close", "Accountant export"];
  return (
    <>
      <div className="tabs" role="tablist">{TABS.map((x) => <button key={x} className={x === t ? "on" : ""} aria-selected={x === t} onClick={() => setT(x)}>{x}</button>)}</div>
      {t === "Chart of accounts" && <Chart open={open} />}
      {t === "Journal" && <Journal />}
      {t === "Account ledger" && <AccountLedger account={account} setAccount={setAccount} />}
      {t === "Trial balance" && <TrialBalance />}
      {t === "Statements" && <Statements />}
      {t === "Cash forecast" && <Forecast />}
      {t === "Entries and close" && <EntryAndClose />}
      {t === "Accountant export" && <Export />}
    </>
  );
}
