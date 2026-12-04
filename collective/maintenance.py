"""Backup / validation / restore around each run (single-writer safety)."""
import gzip, os, shutil, sqlite3
TABLES = ("questions", "predictions", "ensembles", "market_snapshots", "resolutions", "runs", "candidate_log")

def counts(con): return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}

def snapshot(db_path, dest):
    if not os.path.exists(db_path): return None
    src = sqlite3.connect(db_path); dst = sqlite3.connect(dest)
    with dst: src.backup(dst)
    src.close(); dst.close(); return dest

def validate(db_path, before):
    """Returns list of problems (empty = healthy). Row counts must never shrink; triggers must exist."""
    con = sqlite3.connect(db_path); problems = []
    if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok": problems.append("integrity_check failed")
    if con.execute("PRAGMA foreign_key_check").fetchall(): problems.append("foreign key violations")
    now = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
    for t in TABLES:
        if now[t] < before.get(t, 0): problems.append(f"{t}: rows decreased {before[t]} -> {now[t]}")
    trig = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
    for t in TABLES:
        for op in ("update", "delete"):
            if f"{t}_no_{op}" not in trig: problems.append(f"missing trigger {t}_no_{op}")
    con.close(); return problems

def restore(backup, db_path):
    if backup and os.path.exists(backup): shutil.copyfile(backup, db_path)

def save_last_good(db_path, dest_dir):
    os.makedirs(dest_dir, exist_ok=True)
    with open(db_path, "rb") as f, gzip.open(os.path.join(dest_dir, "collective-last-good.db.gz"), "wb") as g: shutil.copyfileobj(f, g)
