import os
import sqlite3
from pathlib import Path
from datetime import date, timedelta

ROOT = Path(__file__).resolve().parent.parent
TODAY = date(2026, 12, 30)

def connect(path=None):
    path = path or os.getenv("OPS_DB", str(ROOT / "data" / "opsledger.sqlite"))
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db

def initialize(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS accounts(id TEXT PRIMARY KEY,tier TEXT,region TEXT);
    CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,account_id TEXT REFERENCES accounts(id),
      item TEXT,cents INTEGER,delivered TEXT,reason TEXT,review INTEGER,customer_notes TEXT);
    CREATE TABLE IF NOT EXISTS shipments(order_id TEXT PRIMARY KEY REFERENCES orders(id),status TEXT);
    CREATE TABLE IF NOT EXISTS refunds(id INTEGER PRIMARY KEY,order_id TEXT UNIQUE REFERENCES orders(id),
      cents INTEGER,created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS idempotency_keys(key TEXT PRIMARY KEY,
      refund_id INTEGER UNIQUE REFERENCES refunds(id));
    CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,order_id TEXT,detail TEXT);
    """)
    if db.execute("SELECT count(*) FROM orders").fetchone()[0]:
        return
    with db:
        for i in range(1,31):
            oid = str(1000+i)
            tier = "Enterprise" if i in (4,7) else "Standard"
            age = {1:20,2:8,3:12,4:38,5:40,6:20,7:19}.get(i,i%28+1)
            db.execute("INSERT INTO accounts VALUES (?,?,?)", ("A"+oid,tier,"EU" if i%2 else "IN"))
            db.execute("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?)",
                (oid,"A"+oid,["Desk lamp","Keyboard","Monitor","USB hub"][i%4],49900+i*2300,
                 str(TODAY-timedelta(days=age)),"defective" if i==6 else "change of mind",int(i==8),""))
            db.execute("INSERT INTO shipments VALUES (?,?)",(oid,"delivered"))
        for oid in ("1010","1011"):
            cents=db.execute("SELECT cents FROM orders WHERE id=?",(oid,)).fetchone()[0]
            rid=db.execute("INSERT INTO refunds(order_id,cents) VALUES (?,?)",(oid,cents)).lastrowid
            db.execute("INSERT INTO idempotency_keys VALUES (?,?)",("refund:"+oid,rid))

def lookup(db, oid):
    row = db.execute("""SELECT o.*,a.tier,a.region,s.status shipment,r.cents refunded_cents
      FROM orders o JOIN accounts a ON a.id=o.account_id JOIN shipments s ON s.order_id=o.id
      LEFT JOIN refunds r ON r.order_id=o.id WHERE o.id=?""",(oid,)).fetchone()
    return dict(row) if row else None

def ledger(db):
    return [lookup(db,r[0]) for r in db.execute("SELECT id FROM orders ORDER BY id")]
