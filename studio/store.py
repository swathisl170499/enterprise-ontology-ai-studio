"""Single-host SQLite repository. Connections are short-lived and writes are atomic."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import uuid4

def now():
    return datetime.now(timezone.utc).isoformat()

def dump(value):
    return json.dumps(value, separators=(",",":"), allow_nan=False)

@contextmanager
def db():
    conn = sqlite3.connect(os.getenv("STUDIO_DB","studio.sqlite"), timeout=20)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init():
    with db() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS ontology_entries(kind TEXT NOT NULL, name TEXT NOT NULL,
          data TEXT NOT NULL, PRIMARY KEY(kind,name));
        CREATE TABLE IF NOT EXISTS datasets(id TEXT PRIMARY KEY, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS scenarios(id TEXT PRIMARY KEY, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, scenario_id TEXT NOT NULL,
          dataset_id TEXT NOT NULL, status TEXT NOT NULL, created TEXT NOT NULL,
          finished TEXT, result TEXT, error TEXT);
        CREATE INDEX IF NOT EXISTS runs_created ON runs(created DESC);
        CREATE INDEX IF NOT EXISTS runs_dataset ON runs(dataset_id,status,created DESC);
        CREATE TABLE IF NOT EXISTS review_events(id INTEGER PRIMARY KEY AUTOINCREMENT,
          run_id TEXT NOT NULL, entity_id TEXT NOT NULL, decision TEXT NOT NULL,
          reason TEXT NOT NULL, created TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS review_events_run ON review_events(run_id,id);
        """)
        # One worker process per database. Interrupted runs are retried at startup.
        c.execute("UPDATE runs SET status='queued' WHERE status='running'")

def put(table, id, data, ignore=False):
    if table not in {"datasets","scenarios"}: raise ValueError("Invalid collection")
    with db() as c:
        c.execute(f"INSERT {'OR IGNORE' if ignore else ''} INTO {table}(id,data) VALUES (?,?)", (id,dump(data)))

def get(table, id):
    if table not in {"datasets","scenarios"}: raise ValueError("Invalid collection")
    with db() as c:
        row = c.execute(f"SELECT data FROM {table} WHERE id=?",(id,)).fetchone()
        return json.loads(row["data"]) if row else None

def list_items(table):
    if table not in {"datasets","scenarios"}: raise ValueError("Invalid collection")
    with db() as c:
        return [json.loads(r["data"]) for r in c.execute(f"SELECT data FROM {table} ORDER BY id")]

def enqueue(scenario_id, dataset_id, run_id=None):
    run_id = run_id or uuid4().hex
    with db() as c:
        c.execute("INSERT OR IGNORE INTO runs(id,scenario_id,dataset_id,status,created) VALUES (?,?,?,'queued',?)",
                  (run_id,scenario_id,dataset_id,now()))
    return run_id

def claim():
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT id,scenario_id,dataset_id FROM runs WHERE status='queued' ORDER BY created LIMIT 1").fetchone()
        if not row: return None
        c.execute("UPDATE runs SET status='running' WHERE id=?",(row["id"],))
        return dict(row)

def finish(id, result=None, error=None):
    with db() as c:
        c.execute("UPDATE runs SET status=?,finished=?,result=?,error=? WHERE id=?",
                  ("failed" if error else "completed",now(),dump(result) if result is not None else None,error,id))

def run(id):
    with db() as c:
        row = c.execute("SELECT * FROM runs WHERE id=?",(id,)).fetchone()
        if not row: return None
        result = dict(row)
        result["result"] = json.loads(result["result"]) if result["result"] else None
        result["reviews"] = [dict(r) for r in c.execute("SELECT entity_id,decision,reason,created FROM review_events WHERE run_id=? ORDER BY id",(id,))]
        return result

def recent():
    with db() as c:
        return [dict(r) for r in c.execute("SELECT id,scenario_id,dataset_id,status,created,finished FROM runs ORDER BY created DESC LIMIT 50")]

def review(run_id, entity_id, decision, reason):
    with db() as c:
        c.execute("INSERT INTO review_events(run_id,entity_id,decision,reason,created) VALUES (?,?,?,?,?)",
                  (run_id,entity_id,decision,reason,now()))

def ontology_entries():
    with db() as c:
        return [(r["kind"],json.loads(r["data"])) for r in c.execute("SELECT kind,data FROM ontology_entries ORDER BY kind,name")]

def add_ontology(kind, name, data):
    with db() as c:
        c.execute("INSERT INTO ontology_entries VALUES (?,?,?)",(kind,name,dump(data)))

def run_stats(dataset_id):
    with db() as c:
        count = c.execute("SELECT COUNT(*) FROM runs WHERE dataset_id=?",(dataset_id,)).fetchone()[0]
        row = c.execute("""SELECT id FROM runs WHERE dataset_id=? AND status='completed'
                           ORDER BY finished DESC LIMIT 1""",(dataset_id,)).fetchone()
        return count, row["id"] if row else None
