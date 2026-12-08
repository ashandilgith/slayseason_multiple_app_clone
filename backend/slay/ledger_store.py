"""Storage for the parts of the ledger a person writes: manual journal entries. Everything else in the ledger is
posted from the orders, stock and bank feed each time it is read, so it can never drift from them."""
from . import db

SCHEMA = """
CREATE TABLE IF NOT EXISTS manual_journal(id INTEGER PRIMARY KEY, date TEXT, memo TEXT, lines TEXT, created TEXT);
"""


def init():
    db.con().executescript(SCHEMA)
