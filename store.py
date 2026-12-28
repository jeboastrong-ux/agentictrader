import os
import sqlite3
from pathlib import Path

DB = Path(os.getenv("SPY_AGENT_DB_PATH", "spy_agent.db"))

def connect():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, event_type TEXT NOT NULL,
        status TEXT NOT NULL, details TEXT NOT NULL
    )""")
    con.execute("""CREATE TABLE IF NOT EXISTS trades (
        id INTEGER PRIMARY KEY AUTOINCREMENT, trade_date TEXT NOT NULL, side TEXT NOT NULL,
        contract TEXT NOT NULL, quantity INTEGER NOT NULL, entry REAL NOT NULL,
        mark REAL NOT NULL, stop REAL NOT NULL, target REAL NOT NULL,
        status TEXT NOT NULL, realized_pnl REAL DEFAULT 0, opened_at TEXT NOT NULL,
        closed_at TEXT
    )""")
    con.commit()
    return con

def event(ts, event_type, status, details):
    con = connect()
    con.execute("INSERT INTO events(ts,event_type,status,details) VALUES(?,?,?,?)",
                (ts, event_type, status, str(details)))
    con.commit()
    con.close()

def trades():
    con = connect()
    rows = con.execute("SELECT * FROM trades ORDER BY id DESC").fetchall()
    con.close()
    return [dict(x) for x in rows]

def events(limit=200):
    con = connect()
    rows = con.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    con.close()
    return [dict(x) for x in rows]
