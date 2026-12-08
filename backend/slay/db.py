"""SQLite storage shared by every app module. One file, one schema, one invented store."""
import json
import os
import sqlite3
import threading

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS products(sku TEXT PRIMARY KEY, title TEXT, variant TEXT, family TEXT, price REAL,
  base_cost REAL, reorder_point INT, lead_days INT, page TEXT);
CREATE TABLE IF NOT EXISTS purchase_orders(id INTEGER PRIMARY KEY, sku TEXT, qty INT, unit_cost REAL, ordered TEXT,
  eta TEXT, status TEXT);
CREATE TABLE IF NOT EXISTS fifo_layers(id INTEGER PRIMARY KEY, sku TEXT, received TEXT, qty INT, remaining INT,
  unit_cost REAL, po_id INT);
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, date TEXT, channel TEXT, source TEXT, utm_campaign TEXT,
  utm_content TEXT, gross REAL, discount REAL, refund REAL, shipping_charged REAL, shipping_cost REAL, fees REAL,
  cogs REAL, discount_code TEXT, new_customer INT);
CREATE INDEX IF NOT EXISTS orders_date ON orders(date);
CREATE INDEX IF NOT EXISTS orders_utm ON orders(utm_content);
CREATE TABLE IF NOT EXISTS order_lines(order_id INT, sku TEXT, qty INT, revenue REAL, cogs REAL);
CREATE INDEX IF NOT EXISTS lines_order ON order_lines(order_id);
CREATE TABLE IF NOT EXISTS campaigns(id INTEGER PRIMARY KEY, platform TEXT, name TEXT, objective TEXT,
  daily_budget REAL, status TEXT);
CREATE TABLE IF NOT EXISTS ads(id INTEGER PRIMARY KEY, campaign_id INT, platform TEXT, name TEXT, format TEXT,
  hook TEXT, angle TEXT, offer TEXT, creator TEXT, family TEXT, headline TEXT, body TEXT, cta TEXT,
  launch_date TEXT, end_date TEXT, landing_page TEXT, duration_s INT, status TEXT, color TEXT);
CREATE TABLE IF NOT EXISTS ad_daily(ad_id INT, date TEXT, spend REAL, impressions INT, clicks INT, purchases INT,
  revenue REAL, v3s INT, thruplay INT, p25 INT, p50 INT, p75 INT, p100 INT, atc INT);
CREATE INDEX IF NOT EXISTS ad_daily_i ON ad_daily(ad_id, date);
CREATE TABLE IF NOT EXISTS email_daily(date TEXT, kind TEXT, sends INT, revenue_claimed REAL);
CREATE TABLE IF NOT EXISTS bank_txn(id INTEGER PRIMARY KEY, date TEXT, account TEXT, description TEXT, amount REAL,
  category TEXT, source_ref TEXT, reviewed INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS brands(id INTEGER PRIMARY KEY, name TEXT, niche TEXT, tracked INT, added TEXT);
CREATE TABLE IF NOT EXISTS comp_ads(id INTEGER PRIMARY KEY, brand_id INT, platform TEXT, format TEXT, hook TEXT,
  angle TEXT, offer TEXT, headline TEXT, body TEXT, transcript TEXT, first_seen TEXT, last_seen TEXT, active INT,
  emotion TEXT, landing TEXT, color TEXT);
CREATE TABLE IF NOT EXISTS boards(id INTEGER PRIMARY KEY, name TEXT, share_token TEXT);
CREATE TABLE IF NOT EXISTS swipes(id INTEGER PRIMARY KEY, comp_ad_id INT, own_ad_id INT, board_id INT, tags TEXT,
  rating INT, notes TEXT, saved_at TEXT);
CREATE TABLE IF NOT EXISTS briefs(id INTEGER PRIMARY KEY, title TEXT, status TEXT, data TEXT, created TEXT,
  share_token TEXT);
CREATE TABLE IF NOT EXISTS gen_ads(id INTEGER PRIMARY KEY, batch TEXT, brief_id INT, family TEXT, format TEXT,
  data TEXT, status TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS actions(id INTEGER PRIMARY KEY, created TEXT, app TEXT, kind TEXT, title TEXT,
  detail TEXT, status TEXT, decided TEXT);
CREATE TABLE IF NOT EXISTS snapshots(id INTEGER PRIMARY KEY, token TEXT, title TEXT, data TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS signal_events(id INTEGER PRIMARY KEY, ts TEXT, date TEXT, session TEXT, type TEXT,
  page TEXT, x REAL, y REAL, depth REAL, element TEXT, utm_campaign TEXT, utm_content TEXT, value REAL);
CREATE INDEX IF NOT EXISTS sig_i ON signal_events(page, type, date);
CREATE TABLE IF NOT EXISTS pixel_shares(token TEXT PRIMARY KEY, label TEXT, created TEXT, revoked INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS agent_runs(id INTEGER PRIMARY KEY, created TEXT, question TEXT, mode TEXT, answer TEXT,
  trace TEXT);
"""

_local = threading.local()


def path():
    return os.environ.get("SLAY_DB") or os.path.join(os.path.dirname(__file__), "..", "var", "slay.db")


def con():
    p = path()
    if getattr(_local, "path", None) != p:
        os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
        c = sqlite3.connect(p)
        c.row_factory = sqlite3.Row
        _local.c, _local.path = c, p
    return _local.c


def q(sql, p=()):
    return [dict(r) for r in con().execute(sql, p).fetchall()]


def one(sql, p=()):
    r = con().execute(sql, p).fetchone()
    return dict(r) if r else None


def x(sql, p=()):
    cur = con().execute(sql, p)
    con().commit()
    return cur.lastrowid


def many(sql, rows):
    con().executemany(sql, rows)
    con().commit()


def kv_get(key, default=None):
    r = one("SELECT value FROM kv WHERE key=?", (key,))
    return json.loads(r["value"]) if r else default


def kv_set(key, value):
    x("INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
      (key, json.dumps(value)))


def init():
    from . import journeys, ledger_store
    con().executescript(SCHEMA)
    journeys.init()
    ledger_store.init()
    if kv_get("today") is None:
        from . import seed
        seed.run()
    elif (kv_get("workspace") or {}).get("source") != "import" and not one("SELECT 1 x FROM touchpoints LIMIT 1"):
        journeys.build()  # a demo database made before journeys existed
