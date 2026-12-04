"""One unattended daily run: backup -> import -> resolve -> (optional) forecast -> validate -> report."""
import json, os, shutil, sys, tempfile, traceback
from datetime import timezone, datetime
from . import config as cfgmod, guard, maintenance, manifold, report as rpt
from .db import connect
from .forecaster import forecast_question, now

def _phase(name, fn, errors, default=None):
    try: return fn()
    except Exception as e:
        errors.append(f"{name}: {str(e)[:300]}"); traceback.print_exc(); return default

def forecast_phase(con, cfg, fetch, warnings, errors):
    provs, refused = guard.allowed_providers(cfg, con)
    warnings += refused
    if not provs: return 0
    today = now()[:10]
    done = con.execute("SELECT COUNT(DISTINCT p.question_id) FROM predictions p JOIN questions q ON q.id=p.question_id "
                       "WHERE q.is_synthetic=0 AND p.created_at>=?", (today,)).fetchone()[0]
    room = max(0, cfg["daily_forecast_limit"] - done)
    qs = con.execute("""SELECT id FROM questions q WHERE source='manifold' AND is_synthetic=0
        AND NOT EXISTS(SELECT 1 FROM resolutions r WHERE r.question_id=q.id)
        AND NOT EXISTS(SELECT 1 FROM predictions p WHERE p.question_id=q.id)
        AND created_at>=datetime('now','-3 day') ORDER BY created_at DESC LIMIT ?""", (room,)).fetchall()
    n = 0
    for q in qs:
        try:
            if not manifold.snapshot_market(con, q["id"], fetch): continue     # skip if already resolved/unavailable
            res = forecast_question(con, q["id"], provs, min_models=2)
            n += 1
            for r in res:
                if r["status"] == "error": warnings.append(f"{r['provider']}: {r['error']}")
        except Exception as e:
            errors.append(f"forecast q{q['id']}: {str(e)[:200]}")
    return n

def run(db_path="data/collective.db", cfg_path="config.json", report_dir="docs", fetch=manifold.http_get_json, backup_dir="data/backup"):
    errors, warnings = [], []
    try: cfg = cfgmod.load(cfg_path)
    except cfgmod.ConfigError as e:
        cfg = cfgmod.load("/nonexistent"); errors.append(f"config: {e} (fell back to safe defaults)")
    os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
    started = now(); con = connect(db_path); before = maintenance.counts(con)
    tmp = tempfile.mkdtemp(); backup = maintenance.snapshot(db_path, os.path.join(tmp, "pre-run.db"))
    imp = _phase("import", lambda: manifold.import_questions(con, cfg, fetch), errors, {"imported": 0})
    res = _phase("resolve", lambda: manifold.resolve_open(con, cfg, fetch), errors, {"resolved": 0, "ambiguous": 0})
    nf = 0
    if cfg["mode"] != "collect_only": nf = _phase("forecast", lambda: forecast_phase(con, cfg, fetch, warnings, errors), errors, 0)
    else: warnings.append("collect-only mode: no AI calls")
    con.execute("INSERT INTO runs(started_at,finished_at,mode,imported,resolved,forecasted,warnings,errors) VALUES(?,?,?,?,?,?,?,?)",
                (started, now(), cfg["mode"], imp.get("imported", 0), res.get("resolved", 0) + res.get("ambiguous", 0), nf,
                 "; ".join(dict.fromkeys(warnings))[:1000], "; ".join(errors)[:1000]))
    con.commit(); con.close()
    problems = maintenance.validate(db_path, before)
    if problems:
        maintenance.restore(backup, db_path)
        print("DATABASE VALIDATION FAILED — restored pre-run copy, nothing will be saved:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 2
    maintenance.save_last_good(db_path, backup_dir)
    con = connect(db_path); rep = rpt.build(con, synthetic=False)
    os.makedirs(report_dir, exist_ok=True)
    with open(os.path.join(report_dir, "index.html"), "w") as fh: fh.write(rpt.to_html(rep, now().replace("T", " ")[:16]))
    con.close()
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"mode={cfg['mode']} imported={imp.get('imported',0)} resolved={res.get('resolved',0)} ambiguous={res.get('ambiguous',0)} forecast={nf}")
    for w in dict.fromkeys(warnings): print("note:", w)
    for er in errors: print("ERROR:", er, file=sys.stderr)
    return 1 if errors else 0
