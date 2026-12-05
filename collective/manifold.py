"""Manifold Markets importer + resolver. Public read-only API, no key. All network access goes through
`fetch(path)` so tests can inject saved data. NOTE: written from API docs; first live run is the real test."""
import json, time, urllib.request
from datetime import datetime, timedelta, timezone

BASE = "https://api.manifold.markets/v0"
def now(): return datetime.now(timezone.utc)
def iso(dt): return dt.isoformat(timespec="seconds")

def http_get_json(path, retries=3):
    err = None
    for i in range(retries):
        try:
            req = urllib.request.Request(BASE + path, headers={"User-Agent": "collective-lab/0.2 (research)"})
            with urllib.request.urlopen(req, timeout=30) as r: return json.loads(r.read())
        except Exception as e:
            err = e; time.sleep(2 ** (i + 1))
    raise RuntimeError(f"GET {path} failed after {retries} tries: {str(err)[:200]}")

def _ms(ms):
    """Milliseconds -> datetime, or None if missing/absurd (Manifold uses far-future 'never closes' placeholders)."""
    try: return datetime.fromtimestamp(ms / 1000, timezone.utc)
    except (ValueError, OverflowError, OSError, TypeError): return None
def _norm(s): return " ".join((s or "").split()).lower()

def _criteria(full):
    t = (full.get("textDescription") or "").strip()
    return t[:1500]

def candidates(fetch, icfg, t):
    """Newest-first scan. Returns (eligible_markets, decision_log). Every market created inside the recency
    window gets a logged decision with its metrics, so selection bias can be studied later."""
    out, log, before = [], [], None
    oldest_ok = t - timedelta(days=icfg["max_age_days"])
    for _ in range(icfg["max_pages"]):
        page = fetch("/markets?limit=500" + (f"&before={before}" if before else ""))
        if not page: break
        for m in page:
            created = _ms(m.get("createdTime"))
            if created and created < oldest_ok: continue
            close = _ms(m.get("closeTime"))
            base = dict(external_id=m.get("id"), question_text=(m.get("question") or "")[:200], bettors=m.get("uniqueBettorCount"),
                        volume=m.get("volume"), probability=m.get("probability"),
                        days_to_close=round((close - t).total_seconds() / 86400, 2) if close else None,
                        age_days=round((t - created).total_seconds() / 86400, 2) if created else None)
            def no(reason, base=base): log.append(dict(base, decision="excluded", reason=reason))
            if m.get("outcomeType") != "BINARY": no("not binary"); continue
            if m.get("isResolved"): no("already resolved"); continue
            if close is None: no("no usable close time"); continue
            if not (icfg["min_days_to_close"] <= base["days_to_close"] <= icfg["max_days_to_close"]):
                no(f"closes outside {icfg['min_days_to_close']}-{icfg['max_days_to_close']} day window"); continue
            p = m.get("probability")
            if p is None or not (icfg["prob_min"] <= p <= icfg["prob_max"]): no("probability missing or extreme"); continue
            if (m.get("uniqueBettorCount") or 0) < icfg["min_bettors"]: no("too few bettors"); continue
            if (m.get("volume") or 0) < icfg["min_volume"]: no("low volume"); continue
            out.append(m)
        before = page[-1]["id"]
        last = _ms(page[-1].get("createdTime"))
        if last and last < oldest_ok: break
    out.sort(key=lambda m: m.get("uniqueBettorCount") or 0, reverse=True)
    return out, log

def _write_log(con, rows, t, cap):
    n_excl = 0
    for r in rows:
        if r["decision"] == "excluded":
            if n_excl >= cap: continue
            n_excl += 1
        con.execute("INSERT OR IGNORE INTO candidate_log(source,external_id,question_text,decision,reason,bettors,volume,probability,"
                    "days_to_close,age_days,question_id,logged_at) VALUES('manifold',?,?,?,?,?,?,?,?,?,?,?)",
                    (r["external_id"], r["question_text"], r["decision"], r["reason"], r["bettors"], r["volume"], r["probability"],
                     r["days_to_close"], r["age_days"], r.get("question_id"), iso(t)))

def import_questions(con, cfg, fetch=http_get_json, t=None):
    t = t or now()
    already_today = con.execute("SELECT COUNT(*) FROM questions WHERE source='manifold' AND created_at>=?", (iso(t)[:10],)).fetchone()[0]
    room = max(0, cfg["daily_import_limit"] - already_today)
    stats = dict(imported=0, scanned_candidates=0, skipped={}, room=room)
    if room == 0: return stats
    cands, log = candidates(fetch, cfg["import"], t)
    stats["scanned_candidates"] = len(cands)
    for i, m in enumerate(cands):
        if con.execute("SELECT 1 FROM questions WHERE source='manifold' AND external_id=?", (m["id"],)).fetchone(): continue
        base = dict(external_id=m["id"], question_text=(m.get("question") or "")[:200], bettors=m.get("uniqueBettorCount"), volume=m.get("volume"),
                    probability=m.get("probability"), age_days=round((t - _ms(m["createdTime"])).total_seconds() / 86400, 2) if _ms(m.get("createdTime")) else None,
                    days_to_close=round((_ms(m["closeTime"]) - t).total_seconds() / 86400, 2))
        if stats["imported"] >= room:
            log.append(dict(base, decision="excluded", reason="eligible but daily limit reached")); continue
        full = fetch(f"/market/{m['id']}")
        crit = _criteria(full)
        if full.get("isResolved") or len(crit) < 30:
            log.append(dict(base, decision="excluded", reason="no usable resolution criteria")); continue
        url = full.get("url") or m.get("url") or f"https://manifold.markets/market/{m['id']}"
        cur = con.execute("INSERT INTO questions(text,resolution_criteria,resolution_source,resolution_date,created_at,domain,source,external_id,url) "
                          "VALUES(?,?,?,?,?,?,?,?,?)",
                          (full["question"], crit, f"Manifold market (resolved by its creator): {url}", iso(_ms(m["closeTime"]))[:10],
                           iso(t), "general", "manifold", m["id"], url))
        con.execute("INSERT INTO market_snapshots(question_id,probability,source,observed_at) VALUES(?,?,?,?)",
                    (cur.lastrowid, float(full.get("probability", m["probability"])), "manifold@import", iso(t)))
        log.append(dict(base, decision="included", reason=f"selected (rank {i + 1} of {len(cands)} eligible, by bettor count)", question_id=cur.lastrowid))
        stats["imported"] += 1
    for r in log:
        if r["decision"] == "excluded": stats["skipped"][r["reason"]] = stats["skipped"].get(r["reason"], 0) + 1
    _write_log(con, log, t, cfg.get("log_excluded_cap", 300))
    con.commit(); return stats

def snapshot_market(con, qid, fetch=http_get_json, t=None):
    """Fresh market price right before forecasting. Returns False (and records nothing) if resolved/unavailable."""
    t = t or now()
    q = con.execute("SELECT external_id FROM questions WHERE id=?", (qid,)).fetchone()
    full = fetch(f"/market/{q['external_id']}")
    if full.get("isResolved") or full.get("probability") is None: return False
    con.execute("INSERT INTO market_snapshots(question_id,probability,source,observed_at) VALUES(?,?,?,?)",
                (qid, float(full["probability"]), "manifold@forecast", iso(t)))
    con.commit(); return True

def resolve_open(con, cfg, fetch=http_get_json, t=None):
    """Record outcomes. Only clean YES/NO count; MKT/CANCEL/edited-question => ambiguous (excluded from scoring)."""
    t = t or now()
    rows = con.execute("""SELECT id,text,external_id FROM questions q WHERE source='manifold' AND is_synthetic=0
        AND NOT EXISTS(SELECT 1 FROM resolutions WHERE question_id=q.id) ORDER BY resolution_date LIMIT ?""", (cfg["resolve_cap"],)).fetchall()
    stats = dict(checked=len(rows), resolved=0, ambiguous=0, fetch_errors=0)
    for q in rows:
        try: full = fetch(f"/market/{q['external_id']}")
        except Exception: stats["fetch_errors"] += 1; continue
        if not full.get("isResolved"): continue
        res = (full.get("resolution") or "").upper()
        src = f"https://manifold.markets/market/{q['external_id']}" if not full.get("url") else full["url"]
        if _norm(full.get("question")) != _norm(q["text"]):
            status, outcome, note = "ambiguous", None, "question text was edited after import"
        elif res in ("YES", "NO"):
            status, outcome, note = "resolved", 1 if res == "YES" else 0, f"Manifold resolution={res}"
        else:
            status, outcome, note = "ambiguous", None, f"Manifold resolution={res or 'unknown'}"
        con.execute("INSERT INTO resolutions(question_id,status,outcome,source,note,resolved_at) VALUES(?,?,?,?,?,?)",
                    (q["id"], status, outcome, src, note, iso(t)))
        stats["resolved" if status == "resolved" else "ambiguous"] += 1
    con.commit()
    if rows and stats["fetch_errors"] > len(rows) / 2:
        raise RuntimeError(f"resolver: {stats['fetch_errors']} of {len(rows)} lookups failed")
    return stats
