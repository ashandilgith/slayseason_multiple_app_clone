"""Double-entry bookkeeping (reference app: Finaloop's ledger).

A chart of accounts and a general ledger posted from the same orders, stock and bank feed the P&L reads, so the books
never drift from the operating numbers. Adds what the simplified finance screens lacked: a journal, account
drill-down with running balances, a trial balance that must balance, a balance sheet and income statement from the
ledger, manual journal entries, period close, a 13-week cash forecast and an accountant export.

Posting rules (one place, read every time):
  opening       Dr Cash, Inventory  Cr Loan, Opening balance equity           (invented opening figures)
  daily sales   Dr Clearing, Fees, Discounts, Refunds  Cr Gross sales, Shipping income   (per channel)
  daily COGS    Dr COGS  Cr Inventory                                         (FIFO cost of the day's orders)
  fulfilment    Dr Fulfilment  Cr Accounts payable (3PL)                      (accrued per order, paid weekly)
  bank lines    by category: payouts clear the clearing accounts, card charges go to card payable, the rest to the
                expense or balance-sheet account of their category; uncategorised lines go to suspense
  stock         POs paid when ordered sit in Inventory in transit (Dr 1210 Cr Cash) and move to Inventory on arrival;
                stock already ordered at the opening date is part of the opening balance
  stock count   the ledger's inventory is trued up to the FIFO count on the last day (refunds that were restocked
                are not in the FIFO layers, so this is a small write-down)
"""
import csv
import io
import json
from datetime import date, timedelta

from .. import db
from ..registry import tool, window, money, today

ACCOUNTS = [  # number, name, type, normal side
    ("1000", "Cash - checking", "asset", "dr"), ("1100", "Shopify clearing", "asset", "dr"),
    ("1110", "Amazon clearing", "asset", "dr"), ("1200", "Inventory", "asset", "dr"),
    ("1210", "Inventory in transit", "asset", "dr"),
    ("2000", "Accounts payable - 3PL", "liability", "cr"), ("2010", "Credit card payable", "liability", "cr"),
    ("2100", "Loan - Wayflyer", "liability", "cr"),
    ("3000", "Opening balance equity", "equity", "cr"), ("3200", "Owner draws", "equity", "dr"),
    ("4000", "Gross sales", "income", "cr"), ("4010", "Discounts", "income", "dr"), ("4020", "Refunds", "income", "dr"),
    ("4100", "Shipping income", "income", "cr"), ("4900", "Other income", "income", "cr"),
    ("5000", "Cost of goods sold", "expense", "dr"), ("5010", "Stock count adjustment", "expense", "dr"),
    ("5100", "Fulfilment", "expense", "dr"), ("5200", "Payment and marketplace fees", "expense", "dr"),
    ("6000", "Advertising", "expense", "dr"), ("6100", "Payroll", "expense", "dr"), ("6200", "Software", "expense", "dr"),
    ("6300", "Rent", "expense", "dr"), ("6400", "Contractors", "expense", "dr"), ("6500", "Travel", "expense", "dr"),
    ("6600", "Marketing other", "expense", "dr"), ("6700", "Other operating", "expense", "dr"),
    ("6900", "Suspense - uncategorised", "expense", "dr"),
]
ACC = {a[0]: {"number": a[0], "name": a[1], "type": a[2], "normal": a[3]} for a in ACCOUNTS}
CATEGORY_ACCOUNT = {"Advertising": "6000", "Payroll": "6100", "Software": "6200", "Rent": "6300", "Contractors": "6400",
                    "Travel": "6500", "Marketing other": "6600", "Other operating": "6700", "Fulfilment": "5100",
                    "Loan repayment": "2100", "Card payment": "2010", "Owner draw": "3200", "Inventory": "1200"}


def _r(v):
    return round(v + 0.0, 2)


def _entry(eid, d, source, memo, lines):
    lines = [(a, _r(dr), _r(cr)) for a, dr, cr in lines if abs(dr) > 0.0049 or abs(cr) > 0.0049]
    return {"id": eid, "date": d, "source": source, "memo": memo, "lines": lines} if lines else None


def _available():
    return bool(db.one("SELECT 1 x FROM orders LIMIT 1"))


def postings(end=None):
    """Every journal entry up to `end`, posted from the source data each time."""
    end = end or today().isoformat()
    out = []
    op = db.kv_get("opening") or {"cash": 0, "loan": 0, "date": None}
    first = db.one("SELECT MIN(date) d FROM orders")["d"] or end
    op_date = op.get("date") or first
    open_inv = db.one("""SELECT COALESCE(SUM(l.qty*l.unit_cost),0) v FROM fifo_layers l
                         WHERE l.received IS NULL OR l.received < ?""", (op_date,))["v"]
    # stock already paid for and on its way at the opening date (ordered before it, received after it)
    pos = db.q("SELECT * FROM purchase_orders")
    open_transit = sum(p["qty"] * p["unit_cost"] for p in pos if p["ordered"] and p["ordered"] < op_date
                       and (p["status"] == "in_transit" or (p["eta"] or "") >= op_date))
    cash, loan = op.get("cash", 0), op.get("loan", 0)
    out.append(_entry("opening", op_date, "opening", "Opening balances (invented for the demo store)",
                      [("1000", cash, 0), ("1200", open_inv, 0), ("1210", open_transit, 0), ("2100", 0, loan),
                       ("3000", 0, cash + open_inv + open_transit - loan)]))
    for p in pos:  # stock arriving moves from in transit to inventory
        if p["status"] == "received" and p["eta"] and op_date <= p["eta"] <= end and not (p["ordered"] or "") >= p["eta"]:
            v = p["qty"] * p["unit_cost"]
            out.append(_entry(f"receipt:po{p['id']}", p["eta"], "stock", f"PO {p['id']} received: {p['qty']} x {p['sku']}",
                              [("1200", v, 0), ("1210", 0, v)]))
    for r in db.q("""SELECT date, channel, SUM(gross) g, SUM(discount) di, SUM(refund) rf, SUM(shipping_charged) si,
                            SUM(fees) fe, SUM(cogs) cg, SUM(shipping_cost) sc
                     FROM orders WHERE date <= ? GROUP BY date, channel ORDER BY date""", (end,)):
        clr = "1110" if r["channel"] == "amazon" else "1100"
        expected = r["g"] - r["di"] + r["si"] - r["rf"] - r["fe"]
        out.append(_entry(f"sales:{r['channel']}:{r['date']}", r["date"], "orders", f"{r['channel'].title()} sales",
                          [(clr, expected, 0), ("5200", r["fe"], 0), ("4010", r["di"], 0), ("4020", r["rf"], 0),
                           ("4000", 0, r["g"]), ("4100", 0, r["si"])]))
        out.append(_entry(f"cogs:{r['channel']}:{r['date']}", r["date"], "orders", "FIFO cost of goods sold",
                          [("5000", r["cg"], 0), ("1200", 0, r["cg"])]))
        out.append(_entry(f"fulfil:{r['channel']}:{r['date']}", r["date"], "orders", f"3PL fulfilment accrued ({r['channel']})",
                          [("5100", r["sc"], 0), ("2000", 0, r["sc"])]))
    for b in db.q("SELECT * FROM bank_txn WHERE date <= ? ORDER BY date, id", (end,)):
        bank_acc = "2010" if b["account"] == "Credit Card" else "1000"
        cat, a = b["category"], b["amount"]
        ref = b["source_ref"] or ""
        if cat == "Card payment" and b["account"] == "Credit Card":
            continue  # the card side of a card payment is the mirror of the checking line
        if cat == "Sales clearing":
            target = "1100" if ref.startswith("shopify") else "1110" if ref.startswith("amazon") else "4900"
        elif cat == "Fulfilment" and "3PL" in b["description"]:
            target = "2000"
        elif cat == "Inventory" and ref.startswith("po:"):
            target = "1210"  # paid when ordered; moves to inventory when it arrives
        elif cat is None:
            target = "6900" if a < 0 else "4900"
        else:
            target = CATEGORY_ACCOUNT.get(cat, "6700")
        lines = [(target, -a, 0), (bank_acc, 0, -a)] if a < 0 else [(bank_acc, a, 0), (target, 0, a)]
        out.append(_entry(f"bank:{b['id']}", b["date"], "bank", f"{b['description']} ({b['account']})", lines))
    for m in db.q("SELECT * FROM manual_journal WHERE date <= ? ORDER BY date, id", (end,)):
        ls = json.loads(m["lines"])
        out.append(_entry(f"manual:{m['id']}", m["date"], "manual", m["memo"],
                          [(x["account"], x.get("debit", 0) or 0, x.get("credit", 0) or 0) for x in ls]))
    if end >= today().isoformat():  # true the books up to the FIFO stock count on the last day
        bal = _balances([e for e in out if e])
        fifo = db.one("SELECT COALESCE(SUM(remaining*unit_cost),0) v FROM fifo_layers")["v"]
        diff = fifo - bal.get("1200", 0)
        out.append(_entry("stockcount", today().isoformat(), "adjustment",
                          "Stock count: ledger inventory trued up to the FIFO count (restocked refunds)",
                          [("1200", diff, 0), ("5010", 0, diff)] if diff > 0 else [("5010", -diff, 0), ("1200", 0, -diff)]))
    return [e for e in out if e]


def _balances(entries, start=None, end=None):
    """Debit-positive balance per account."""
    bal = {}
    for e in entries:
        if (start and e["date"] < start) or (end and e["date"] > end):
            continue
        for a, dr, cr in e["lines"]:
            bal[a] = bal.get(a, 0) + dr - cr
    return bal


def _signed(acc, v):
    """Show a balance on the account's normal side (credit accounts positive when in credit)."""
    return _r(v if ACC[acc]["normal"] == "dr" else -v)


def _closed():
    return db.kv_get("ledger_closed_through")


NONE = {"headline": "No orders or bank lines in this workspace, so there is nothing to post."}


@tool("ledger.chart", "Chart of accounts with each account's balance on a date (default: the last day of data), its "
      "type and number of postings. Balances are on each account's normal side.",
      {"as_of": {"type": "string", "description": "YYYY-MM-DD"}})
def chart(as_of=None):
    if not _available():
        return NONE | {"rows": []}
    as_of = as_of or today().isoformat()
    ents = postings(as_of)
    bal = _balances(ents)
    n = {}
    for e in ents:
        for a, _, _ in e["lines"]:
            n[a] = n.get(a, 0) + 1
    rows = [ACC[a] | {"balance": _signed(a, bal.get(a, 0)), "postings": n.get(a, 0)} for a in ACC]
    susp = bal.get("6900", 0)
    return {"as_of": as_of, "rows": rows, "closed_through": _closed(),
            "headline": f"{len(rows)} accounts, {len(ents)} journal entries to {as_of}"
                        + (f"; {money(susp)} sits in suspense waiting for categories" if susp else "")}


@tool("ledger.journal", "General journal: entries with their debit and credit lines, newest first. Filter by "
      "account number, by source (orders, bank, manual, opening, adjustment) or by text in the memo.",
      {"account": {"type": "string"}, "source": {"type": "string"}, "search": {"type": "string"},
       "limit": {"type": "integer"}}, dates=True)
def journal(account=None, source=None, search=None, limit=150, start=None, end=None):
    if not _available():
        return NONE | {"entries": []}
    s, e = window(start, end, 30)
    ents = [x for x in postings(e) if x["date"] >= s or x["source"] == "opening" and s <= x["date"]]
    if account:
        ents = [x for x in ents if any(a == account for a, _, _ in x["lines"])]
    if source:
        ents = [x for x in ents if x["source"] == source]
    if search:
        ents = [x for x in ents if search.lower() in x["memo"].lower()]
    ents = sorted(ents, key=lambda x: (x["date"], x["id"]), reverse=True)
    out = [{"id": x["id"], "date": x["date"], "source": x["source"], "memo": x["memo"],
            "debit": _r(sum(l[1] for l in x["lines"])),
            "lines": [{"account": a, "name": ACC[a]["name"], "debit": dr or None, "credit": cr or None} for a, dr, cr in x["lines"]]}
           for x in ents[: int(limit)]]
    return {"window": [s, e], "entries": out, "count": len(ents),
            "headline": f"{len(ents)} entries from {s} to {e}" + (f" touching {account} {ACC[account]['name']}" if account in ACC else "")}


@tool("ledger.account", "One account's general ledger: opening balance, every posting in the period with a running "
      "balance, and the closing balance.", {"account": {"type": "string", "description": "Account number, e.g. 1000"}}, dates=True)
def account(account="1000", start=None, end=None):
    if account not in ACC:
        return {"headline": f"No account {account}. Accounts: " + ", ".join(f"{k} {v['name']}" for k, v in ACC.items())}
    if not _available():
        return NONE | {"rows": []}
    s, e = window(start, end, 30)
    ents = postings(e)
    opening = sum(dr - cr for x in ents if x["date"] < s for a, dr, cr in x["lines"] if a == account)
    run, rows = opening, []
    for x in sorted((x for x in ents if x["date"] >= s), key=lambda x: (x["date"], x["id"])):
        for a, dr, cr in x["lines"]:
            if a == account:
                run += dr - cr
                rows.append({"date": x["date"], "entry": x["id"], "memo": x["memo"], "debit": dr or None,
                             "credit": cr or None, "balance": _signed(account, run)})
    return {"account": ACC[account], "window": [s, e], "opening": _signed(account, opening), "rows": rows,
            "closing": _signed(account, run),
            "headline": f"{account} {ACC[account]['name']}: {money(_signed(account, opening))} on {s}, "
                        f"{money(_signed(account, run))} on {e} after {len(rows)} postings"}


@tool("ledger.trial_balance", "Trial balance on a date: total debits and credits per account. They must be equal; "
      "the result says whether they are.", {"as_of": {"type": "string"}})
def trial_balance(as_of=None):
    if not _available():
        return NONE | {"rows": []}
    as_of = as_of or today().isoformat()
    bal = _balances(postings(as_of))
    rows = [{"number": a, "name": ACC[a]["name"], "type": ACC[a]["type"],
             "debit": _r(v) if v > 0 else None, "credit": _r(-v) if v < 0 else None}
            for a in ACC for v in [bal.get(a, 0)] if abs(v) > 0.004]
    dr = _r(sum(r["debit"] or 0 for r in rows))
    cr = _r(sum(r["credit"] or 0 for r in rows))
    ok = abs(dr - cr) < 0.05
    return {"as_of": as_of, "rows": rows, "total_debit": dr, "total_credit": cr, "balanced": ok,
            "headline": f"Debits {money(dr)} and credits {money(cr)}: " + ("balanced" if ok else f"out by {money(dr - cr)}")}


@tool("ledger.statements", "Financial statements from the ledger: income statement for the period (by account) and "
      "balance sheet at its last day, with the check that assets equal liabilities plus equity.", dates=True)
def statements(start=None, end=None):
    if not _available():
        return NONE
    s, e = window(start, end, 90)
    ents = postings(e)
    period = _balances(ents, s, e)
    allb = _balances(ents)

    def section(t, b):
        return [{"number": a, "name": ACC[a]["name"], "amount": _signed(a, b.get(a, 0)) * (1 if ACC[a]["normal"] == ("cr" if t == "income" else "dr") else -1)}
                for a in ACC if ACC[a]["type"] == t and abs(b.get(a, 0)) > 0.004]
    income = section("income", period)
    expense = section("expense", period)
    net_income = _r(sum(-period.get(a, 0) for a in ACC if ACC[a]["type"] in ("income", "expense")))
    earnings_to_date = _r(sum(-allb.get(a, 0) for a in ACC if ACC[a]["type"] in ("income", "expense")))
    assets = [{"number": a, "name": ACC[a]["name"], "amount": _r(allb.get(a, 0))} for a in ACC if ACC[a]["type"] == "asset"]
    liabilities = [{"number": a, "name": ACC[a]["name"], "amount": _r(-allb.get(a, 0))} for a in ACC if ACC[a]["type"] == "liability"]
    equity = [{"number": a, "name": ACC[a]["name"], "amount": _r(-allb.get(a, 0))} for a in ACC if ACC[a]["type"] == "equity"]
    equity.append({"number": "", "name": "Earnings since opening", "amount": earnings_to_date})
    ta, tl, te = (_r(sum(x["amount"] for x in g)) for g in (assets, liabilities, equity))
    ok = abs(ta - tl - te) < 0.05
    return {"window": [s, e], "income": income, "expenses": expense,
            "total_income": _r(sum(x["amount"] for x in income)), "total_expenses": _r(sum(x["amount"] for x in expense)),
            "net_income": net_income, "balance_sheet": {"as_of": e, "assets": assets, "liabilities": liabilities,
                                                        "equity": equity, "total_assets": ta, "total_liabilities": tl,
                                                        "total_equity": te, "balances": ok},
            "headline": f"Net income {money(net_income)} for {s} to {e}; assets {money(ta)} = liabilities {money(tl)} + "
                        f"equity {money(te)}" + ("" if ok else " (does NOT balance)")}


@tool("ledger.entry_create", "Post a manual journal entry (owner only). 'lines' is a JSON list of "
      "{account, debit, credit}; debits must equal credits and the date must be after the closed period.",
      {"date": {"type": "string"}, "memo": {"type": "string"}, "lines": {"type": "string"}}, writes=True, owner_only=True)
def entry_create(date=None, memo="", lines="[]"):
    d = date or today().isoformat()
    try:
        ls = json.loads(lines) if isinstance(lines, str) else lines
    except ValueError:
        return {"ok": False, "headline": "lines must be a JSON list"}
    if not ls or len(ls) < 2:
        return {"ok": False, "headline": "An entry needs at least two lines"}
    bad = [x.get("account") for x in ls if x.get("account") not in ACC]
    if bad:
        return {"ok": False, "headline": f"Unknown account(s): {', '.join(map(str, bad))}"}
    dr = _r(sum(float(x.get("debit") or 0) for x in ls))
    cr = _r(sum(float(x.get("credit") or 0) for x in ls))
    if abs(dr - cr) > 0.004 or dr == 0:
        return {"ok": False, "headline": f"Debits {money(dr)} and credits {money(cr)} must be equal and not zero"}
    if _closed() and d <= _closed():
        return {"ok": False, "headline": f"The books are closed through {_closed()}; date the entry after it"}
    clean = [{"account": x["account"], "debit": float(x.get("debit") or 0), "credit": float(x.get("credit") or 0)} for x in ls]
    eid = db.x("INSERT INTO manual_journal(date,memo,lines,created) VALUES(?,?,?,?)",
               (d, memo or "Manual entry", json.dumps(clean), today().isoformat()))
    return {"ok": True, "id": eid, "headline": f"Posted manual entry {eid} on {d} for {money(dr)}"}


@tool("ledger.close_period", "Close the books through a date (owner only): manual entries can no longer be dated on or "
      "before it. Refused if the trial balance does not balance or suspense is not empty in the period.",
      {"through": {"type": "string"}}, writes=True, owner_only=True)
def close_period(through=None):
    through = through or today().isoformat()
    tb = trial_balance(through)
    if not tb.get("balanced"):
        return {"ok": False, "headline": "The trial balance does not balance; nothing closed"}
    susp = _balances(postings(through)).get("6900", 0) + 0
    if abs(susp) > 0.004:
        return {"ok": False, "headline": f"{money(susp)} is still in suspense through {through}; categorise it in the bank feed first"}
    db.kv_set("ledger_closed_through", through)
    return {"ok": True, "closed_through": through, "headline": f"Books closed through {through}"}


@tool("ledger.cash_forecast", "13-week cash forecast from the checking balance: expected payouts at the recent run "
      "rate, payroll on the 1st and 15th, monthly fixed costs, card payments at the current ad pace, loan repayments, "
      "and supplier payments for stock still in transit. Shows the lowest week.", {"weeks": {"type": "integer"}})
def cash_forecast(weeks=13):
    if not _available():
        return NONE | {"rows": []}
    t = today()
    bal = _balances(postings(t.isoformat()))
    cash = bal.get("1000", 0)
    last28 = (t - timedelta(days=27)).isoformat()
    payouts = db.one("""SELECT COALESCE(SUM(amount),0) v FROM bank_txn WHERE category='Sales clearing' AND amount>0
                        AND date>=?""", (last28,))["v"] / 4
    ads = db.one("""SELECT COALESCE(SUM(amount),0) v FROM bank_txn WHERE account='Credit Card' AND category='Advertising'
                    AND date>=?""", (last28,))["v"] / 4
    software = -db.one("""SELECT COALESCE(SUM(amount),0) v FROM bank_txn WHERE account='Credit Card' AND category='Software'
                          AND date>=?""", ((t - timedelta(days=31)).isoformat(),))["v"]
    fulfil = db.one("""SELECT COALESCE(SUM(amount),0) v FROM bank_txn WHERE description LIKE '%3PL%' AND date>=?""", (last28,))["v"] / 4
    fixed = {r["description"]: r["amount"] for r in db.q(
        """SELECT description, amount FROM bank_txn WHERE account='Checking' AND category IN ('Rent','Loan repayment')
           AND date>=?""", ((t - timedelta(days=31)).isoformat(),))}
    transit = db.q("SELECT * FROM purchase_orders WHERE status='in_transit'")
    restock = -db.one("SELECT COALESCE(SUM(cogs),0) v FROM orders WHERE date>=?", (last28,))["v"] / 4
    start_cash = cash
    rows, low = [], {"week": 0, "from": t.isoformat(), "closing_cash": _r(cash)}
    for w in range(int(weeks)):
        ws, we = t + timedelta(days=1 + 7 * w), t + timedelta(days=7 + 7 * w)
        days = [ws + timedelta(days=i) for i in range(7)]
        inflow = payouts
        payroll = -14500.0 * sum(1 for d in days if d.day in (1, 15))
        fixed_out = sum(v for d in days if d.day == 2 for v in fixed.values())
        card = (ads * 4.3 - software) if any(d.day == 28 for d in days) else 0  # card bill paid on the 28th
        out = payroll + fixed_out + card + fulfil + restock
        cash += inflow + out
        r = {"week": w + 1, "from": ws.isoformat(), "to": we.isoformat(), "payouts": _r(inflow), "payroll": _r(payroll),
             "rent_and_loan": _r(fixed_out), "card_bill": _r(card), "fulfilment": _r(fulfil), "restock": _r(restock),
             "net": _r(inflow + out), "closing_cash": _r(cash)}
        rows.append(r)
        if cash < low["closing_cash"]:
            low = r
    return {"opening_cash": _r(start_cash), "rows": rows, "lowest": low,
            "stock_in_transit_paid": _r(sum(p["qty"] * p["unit_cost"] for p in transit)),
            "assumptions": ["Payouts continue at the last 4 weeks' average", "Ad spend continues at the last 4 weeks' card pace",
                            "Payroll $14,500 on the 1st and 15th; rent and loan as last month",
                            "Stock is re-bought at the last 4 weeks' cost of goods sold; stock in transit was paid when ordered",
                            "Holiday-season payouts carry forward unchanged, so January will likely come in lower"],
            "headline": f"Cash {money(start_cash)} today; "
                        + (f"lowest point {money(low['closing_cash'])} in week {low['week']} ({low['from']}); " if low["week"] else "never dips below today; ")
                        + f"{money(rows[-1]['closing_cash'])} after {weeks} weeks"}


@tool("ledger.export", "Accountant export: the journal for a period as CSV (date, entry, account number, account "
      "name, memo, debit, credit), the layout QuickBooks and Xero journal imports accept.", dates=True)
def export(start=None, end=None):
    if not _available():
        return NONE | {"csv": ""}
    s, e = window(start, end, 30)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Date", "Entry", "Account", "Account name", "Memo", "Debit", "Credit"])
    n = 0
    for x in sorted((x for x in postings(e) if x["date"] >= s), key=lambda x: (x["date"], x["id"])):
        for a, dr, cr in x["lines"]:
            w.writerow([x["date"], x["id"], a, ACC[a]["name"], x["memo"], f"{dr:.2f}" if dr else "", f"{cr:.2f}" if cr else ""])
            n += 1
    return {"window": [s, e], "csv": buf.getvalue(), "lines": n, "headline": f"{n} journal lines from {s} to {e}"}
