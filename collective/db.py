"""SQLite storage. Core tables are append-only: triggers block UPDATE and DELETE."""
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS questions(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  text TEXT NOT NULL,
  resolution_criteria TEXT NOT NULL,
  resolution_source TEXT NOT NULL,
  resolution_date TEXT NOT NULL,
  created_at TEXT NOT NULL,
  domain TEXT NOT NULL DEFAULT 'general',
  qtype TEXT NOT NULL DEFAULT 'binary',
  is_synthetic INTEGER NOT NULL DEFAULT 0,
  source TEXT NOT NULL DEFAULT 'manual',
  external_id TEXT,
  url TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS q_ext ON questions(source, external_id) WHERE external_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS candidate_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT NOT NULL, external_id TEXT NOT NULL, question_text TEXT,
  decision TEXT NOT NULL CHECK(decision IN ('included','excluded')), reason TEXT NOT NULL,
  bettors INTEGER, volume REAL, probability REAL, days_to_close REAL, age_days REAL,
  question_id INTEGER, logged_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS cl_once ON candidate_log(source, external_id, decision, reason);
CREATE TABLE IF NOT EXISTS runs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  started_at TEXT NOT NULL, finished_at TEXT NOT NULL, mode TEXT NOT NULL,
  imported INTEGER, resolved INTEGER, forecasted INTEGER, warnings TEXT, errors TEXT
);
CREATE TABLE IF NOT EXISTS predictions(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  question_id INTEGER NOT NULL REFERENCES questions(id),
  provider TEXT NOT NULL,
  model_id TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('ok','error')),
  probability REAL CHECK(probability IS NULL OR (probability>=0 AND probability<=1)),
  reasoning TEXT, assumptions TEXT, knows_outcome INTEGER NOT NULL DEFAULT 0,
  error TEXT, latency_ms INTEGER, input_tokens INTEGER, output_tokens INTEGER,
  cost_usd REAL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ensembles(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  question_id INTEGER NOT NULL REFERENCES questions(id),
  method TEXT NOT NULL, probability REAL NOT NULL CHECK(probability>=0 AND probability<=1),
  inputs TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS market_snapshots(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  question_id INTEGER NOT NULL REFERENCES questions(id),
  probability REAL NOT NULL CHECK(probability>=0 AND probability<=1),
  source TEXT NOT NULL, observed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS resolutions(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  question_id INTEGER NOT NULL REFERENCES questions(id),
  status TEXT NOT NULL CHECK(status IN ('resolved','ambiguous')),
  outcome INTEGER CHECK(outcome IS NULL OR outcome IN (0,1)),
  source TEXT NOT NULL, note TEXT, resolved_at TEXT NOT NULL
);
"""

def _immutable(table):
    return "".join(
        f"CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table} "
        f"BEGIN SELECT RAISE(ABORT,'{table} is append-only'); END;\n" for op in ("UPDATE", "DELETE"))

def connect(path):
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(SCHEMA + "".join(_immutable(t) for t in
                      ("questions", "predictions", "ensembles", "market_snapshots", "resolutions", "runs", "candidate_log")))
    return con
