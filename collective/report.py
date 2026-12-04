"""Report builder. Keeps three things visibly separate: MARKET forecasts, AI forecasts, ACTUAL outcomes."""
import html, math
from .scoring import score_table, calibration, brier, logloss, bootstrap_ci

def load_rows(con, synthetic):
    qs = con.execute("""SELECT q.id, q.text, q.url, r.outcome FROM questions q JOIN resolutions r ON r.question_id=q.id
        WHERE q.is_synthetic=? AND r.id=(SELECT MAX(id) FROM resolutions WHERE question_id=q.id)
        AND r.status='resolved'""", (1 if synthetic else 0,)).fetchall()
    rows = []
    for q in qs:
        row = {"_y": q["outcome"], "_id": q["id"], "_text": q["text"], "_url": q["url"]}
        first = None
        for p in con.execute("SELECT provider,model_id,probability,created_at FROM predictions WHERE question_id=? AND status='ok' AND knows_outcome=0", (q["id"],)):
            row[f'{p["provider"]}:{p["model_id"]}'] = p["probability"]; first = p["created_at"] if first is None else min(first, p["created_at"])
        for e in con.execute("SELECT method,probability FROM ensembles WHERE question_id=?", (q["id"],)):
            row[e["method"]] = e["probability"]
        snaps = con.execute("SELECT probability,observed_at FROM market_snapshots WHERE question_id=? ORDER BY observed_at", (q["id"],)).fetchall()
        if snaps:
            pick = snaps[0]
            if first:  # compare AI to the market price taken just before the AI forecast
                before = [s for s in snaps if s["observed_at"] <= first]
                pick = before[-1] if before else snaps[0]
            row["market"] = pick["probability"]; row["_market_first"] = snaps[0]["probability"]
        rows.append(row)
    return rows

def status(con, synthetic):
    s = 1 if synthetic else 0
    one = lambda sql: con.execute(sql, (s,)).fetchone()[0]
    return dict(
        total=one("SELECT COUNT(*) FROM questions WHERE is_synthetic=?"),
        resolved=one("SELECT COUNT(*) FROM questions q WHERE is_synthetic=? AND EXISTS(SELECT 1 FROM resolutions r WHERE r.question_id=q.id AND r.status='resolved')"),
        ambiguous=one("SELECT COUNT(*) FROM questions q WHERE is_synthetic=? AND EXISTS(SELECT 1 FROM resolutions r WHERE r.question_id=q.id AND r.status='ambiguous') AND NOT EXISTS(SELECT 1 FROM resolutions r WHERE r.question_id=q.id AND r.status='resolved')"),
        open=one("SELECT COUNT(*) FROM questions q WHERE is_synthetic=? AND NOT EXISTS(SELECT 1 FROM resolutions r WHERE r.question_id=q.id)"),
        overdue=con.execute("SELECT COUNT(*) FROM questions q WHERE is_synthetic=? AND resolution_date<date('now','-14 day') AND NOT EXISTS(SELECT 1 FROM resolutions r WHERE r.question_id=q.id)", (s,)).fetchone()[0],
        ai_forecasted=one("SELECT COUNT(DISTINCT question_id) FROM predictions p WHERE status='ok' AND question_id IN (SELECT id FROM questions WHERE is_synthetic=?)"),
    )

def build(con, synthetic=False):
    rows = load_rows(con, synthetic)
    models = sorted({k for r in rows for k in r if ":" in k and not k.startswith("_")})
    ens = [e for e in ("mean", "median", "extremized_mean_a1.5") if any(e in r for r in rows)]
    market_rows = [r for r in rows if "_market_first" in r]
    mk = None
    if market_rows:
        b = [brier(r["_market_first"], r["_y"]) for r in market_rows]; l = [logloss(r["_market_first"], r["_y"]) for r in market_rows]
        mk = dict(n=len(b), brier=sum(b) / len(b), brier_ci=bootstrap_ci(b), logloss=sum(l) / len(l),
                  base_rate=sum(r["_y"] for r in market_rows) / len(market_rows))
    sections = []
    if models:
        names = models + ens
        sections.append(("AI vs. market vs. outcomes (common question set; baseline = market)", score_table(rows, names + ["market"], "market")))
        if len(models) > 1 or ens:
            sections.append(("AI sources only (baseline = simple mean if available)", score_table(rows, names, "mean" if "mean" in ens else None)))
    cal = {}
    if market_rows: cal["market price at import"] = calibration([{"m": r["_market_first"], "_y": r["_y"]} for r in market_rows], "m")
    cost = con.execute("SELECT provider, COUNT(*) c, SUM(cost_usd) usd, AVG(latency_ms) lat, SUM(status='error') err FROM predictions "
                       "WHERE question_id IN (SELECT id FROM questions WHERE is_synthetic=?) GROUP BY provider", (1 if synthetic else 0,)).fetchall()
    runs = con.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 7").fetchall()
    recent = [dict(text=r["_text"], url=r["_url"], y=r["_y"], market=r.get("_market_first"),
                   ai={k: v for k, v in r.items() if ":" in k and not k.startswith("_")}) for r in sorted(rows, key=lambda r: -r["_id"])[:15]]
    sel = [dict(r) for r in con.execute(
        "SELECT CASE WHEN decision='included' THEN 'selected for the lab' ELSE reason END AS reason, COUNT(*) AS n "
        "FROM candidate_log GROUP BY 1 ORDER BY n DESC")]
    inc = con.execute("SELECT bettors, volume FROM candidate_log WHERE decision='included'").fetchall()
    def med(xs):
        xs = sorted(x for x in xs if x is not None); return xs[len(xs) // 2] if xs else None
    sel_summary = dict(reasons=sel, median_bettors=med([r["bettors"] for r in inc]), median_volume=med([r["volume"] for r in inc]))
    latest = [dict(r) for r in con.execute(
        "SELECT q.text, q.url, q.resolution_date, (SELECT probability FROM market_snapshots s WHERE s.question_id=q.id ORDER BY s.observed_at LIMIT 1) AS market, "
        "l.bettors, l.volume FROM questions q LEFT JOIN candidate_log l ON l.question_id=q.id AND l.decision='included' "
        "WHERE q.is_synthetic=? ORDER BY q.id DESC LIMIT 10", (1 if synthetic else 0,))]
    return dict(synthetic=synthetic, n_resolved=len(rows), status=status(con, synthetic), market=mk, sections=sections,
                calibration=cal, cost=[dict(c) for c in cost], runs=[dict(r) for r in runs], recent=recent,
                selection=sel_summary, latest=latest)

def _f(x): return "—" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.3f}"
def _ci(c): return f"[{_f(c[0])}, {_f(c[1])}]"

def to_text(rep):
    L = []
    if rep["synthetic"]: L.append("*** SYNTHETIC DATA — validates the software only; NOT evidence of real forecasting accuracy ***")
    st = rep["status"]
    L.append(f"Questions: {st['total']} | open {st['open']} | resolved {st['resolved']} | ambiguous {st['ambiguous']} | overdue {st['overdue']} | AI-forecast {st['ai_forecasted']}")
    if rep["n_resolved"] < 30: L.append("WARNING: n<30 — differences are almost certainly noise. Make no accuracy claims.")
    if rep["market"]:
        m = rep["market"]; L.append(f"Market baseline (price at import): n={m['n']} Brier={_f(m['brier'])} {_ci(m['brier_ci'])} LogLoss={_f(m['logloss'])} YES-rate={m['base_rate']:.2f}")
    for title, tab in rep["sections"]:
        L += ["", title, f"{'source':44}{'n':>5}{'Brier':>8}{'95% CI':>18}{'LogLoss':>9}{'ΔBrier':>8}{'Δ 95% CI':>18}"]
        for r in tab:
            d = _f(r.get("d_vs_base")); dci = _ci(r["d_ci"]) if "d_ci" in r else ""
            L.append(f"{r['name'][:43]:44}{r['n']:>5}{_f(r['brier']):>8}{_ci(r['brier_ci']):>18}{_f(r['logloss']):>9}{d:>8}{dci:>18}")
    L.append("\n(ΔBrier < 0 means better than baseline; the CI should exclude 0 before you believe it.)")
    for n, bins in rep["calibration"].items():
        L += ["", f"Calibration — {n}"]
        for b in bins: L.append(f"  [{b['lo']:.1f},{b['hi']:.1f}) n={b['n']:<3} predicted={_f(b['mean_pred'])} observed={_f(b['freq'])}{'' if b['reliable'] else '  (too few)'}")
    if rep.get("selection", {}).get("reasons"):
        L.append("\nHow questions were selected (counts of distinct markets, all time)")
        for x in rep["selection"]["reasons"]: L.append(f"  {x['n']:>5}  {x['reason']}")
    L.append("\nCost / latency")
    for c in rep["cost"]:
        L.append(f"  {c['provider']}: {c['c']} calls, errors={c['err']}, cost=" + (f"${c['usd']:.4f}" if c['usd'] is not None else "n/a") + ", avg latency=" + (f"{c['lat']:.0f}ms" if c['lat'] is not None else "n/a"))
    return "\n".join(L)

CSS = ("body{font:15px/1.5 system-ui,sans-serif;max-width:920px;margin:2rem auto;padding:0 1rem;color:#1a1a1a;background:#fff}"
       "@media(prefers-color-scheme:dark){body{color:#e8e8e8;background:#161616}td,th{border-color:#444!important}.card{background:#222!important}.warn{background:#4a2a2a!important}}"
       "table{border-collapse:collapse;width:100%;margin:.8rem 0;font-size:14px}td,th{border-bottom:1px solid #ddd;padding:4px 8px;text-align:right}td:first-child,th:first-child{text-align:left}"
       ".cards{display:flex;gap:.7rem;flex-wrap:wrap}.card{background:#f3f3f3;border-radius:8px;padding:.6rem 1rem;min-width:110px}.card b{display:block;font-size:22px}"
       ".warn{background:#fde8e8;padding:.6rem 1rem;border-radius:6px}.ok{color:#1a7f37}.bad{color:#c62828}small{opacity:.7}")

def to_html(rep, generated_at=""):
    e = html.escape; st = rep["status"]
    o = [f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>Forecasting lab</title><style>{CSS}</style>",
         f"<h1>Forecasting lab — live track record</h1><small>Updated {e(generated_at)} UTC. Questions come from Manifold Markets (play-money; creators resolve). "
         "Three things are kept separate below: the <b>market's</b> forecast, the <b>AI's</b> forecast, and the <b>actual outcome</b>.</small>"]
    if rep["synthetic"]: o.append("<p class=warn><b>SYNTHETIC DATA</b> — tests the software only.</p>")
    o.append("<div class=cards>" + "".join(f"<div class=card><b>{v}</b>{k}</div>" for k, v in
             (("questions", st["total"]), ("open", st["open"]), ("resolved", st["resolved"]), ("ambiguous", st["ambiguous"]), ("AI-forecast", st["ai_forecasted"]))) + "</div>")
    if st["overdue"]: o.append(f"<p class=warn>{st['overdue']} question(s) are more than 14 days past close and still unresolved on Manifold.</p>")
    if rep["n_resolved"] < 30: o.append("<p class=warn>Fewer than 30 resolved questions: treat every number below as noise. No accuracy claims are supported yet.</p>")
    if rep["market"]:
        m = rep["market"]
        o.append(f"<h2>Market baseline</h2><p>Using the market's price when each question was imported: n={m['n']}, Brier {_f(m['brier'])} {_ci(m['brier_ci'])}, "
                 f"log loss {_f(m['logloss'])}, share resolving YES {m['base_rate']:.0%}. <small>Lower Brier is better; always-50% scores 0.250.</small></p>")
    if not rep["sections"]:
        o.append("<p><b>AI forecasting is off</b> (collect-only mode). The lab is collecting questions, market prices and outcomes at zero cost.</p>")
    for title, tab in rep["sections"]:
        o.append(f"<h2>{e(title)}</h2><table><tr><th>source<th>n<th>Brier<th>95% CI<th>log loss<th>Δ Brier<th>Δ 95% CI")
        for r in tab:
            o.append(f"<tr><td>{e(r['name'])}<td>{r['n']}<td>{_f(r['brier'])}<td>{_ci(r['brier_ci'])}<td>{_f(r['logloss'])}<td>{_f(r.get('d_vs_base'))}<td>{_ci(r['d_ci']) if 'd_ci' in r else ''}")
        o.append("</table><small>Δ Brier &lt; 0 = better than baseline. Believe it only when the Δ interval excludes 0.</small>")
    for n, bins in rep["calibration"].items():
        o.append(f"<h2>Calibration — {e(n)}</h2><table><tr><th>forecast range<th>n<th>average forecast<th>actually happened")
        for b in bins: o.append(f"<tr><td>{b['lo']:.0%}–{b['hi']:.0%}<td>{b['n']}{'' if b['reliable'] else ' (too few)'}<td>{_f(b['mean_pred'])}<td>{_f(b['freq'])}")
        o.append("</table>")
    if rep["recent"]:
        o.append("<h2>Latest resolved questions</h2><table><tr><th>question<th>market<th>AI<th>outcome")
        for r in rep["recent"]:
            ai = ", ".join(f"{v:.2f}" for v in r["ai"].values()) or "—"
            q = f"<a href='{e(r['url'])}'>{e(r['text'][:90])}</a>" if r["url"] else e(r["text"][:90])
            o.append(f"<tr><td>{q}<td>{_f(r['market'])}<td>{ai}<td>{'YES' if r['y'] else 'NO'}")
        o.append("</table>")
    if rep.get("latest"):
        o.append("<h2>Latest questions the lab picked <small>(check these look sensible)</small></h2><table><tr><th>question<th>market<th>bettors<th>closes")
        for r in rep["latest"]:
            q = f"<a href='{e(r['url'])}'>{e(r['text'][:90])}</a>" if r["url"] else e(r["text"][:90])
            o.append(f"<tr><td>{q}<td>{_f(r['market'])}<td>{r['bettors'] if r['bettors'] is not None else '—'}<td>{e(r['resolution_date'])}")
        o.append("</table>")
    sl = rep.get("selection", {})
    if sl.get("reasons"):
        o.append("<h2>How questions are selected</h2><p><small>Results describe THIS filtered sample only (recent, binary, liquid, mid-probability, "
                 "closing in 7–60 days) — not forecasting in general. Counts are distinct markets seen.</small></p><table><tr><th>decision / reason<th>markets")
        for x in sl["reasons"]: o.append(f"<tr><td>{e(x['reason'])}<td>{x['n']}")
        o.append("</table>")
    if rep["cost"]:
        o.append("<h2>AI cost &amp; reliability</h2><table><tr><th>provider<th>calls<th>errors<th>cost<th>avg latency")
        for c in rep["cost"]:
            o.append(f"<tr><td>{e(c['provider'])}<td>{c['c']}<td>{c['err']}<td>{('$%.4f' % c['usd']) if c['usd'] is not None else 'free/unknown'}<td>{('%.0f ms' % c['lat']) if c['lat'] is not None else '—'}")
        o.append("</table>")
    if rep["runs"]:
        o.append("<h2>Recent daily runs</h2><table><tr><th>finished (UTC)<th>mode<th>imported<th>resolved<th>forecast<th>problems")
        for r in rep["runs"]:
            bad = (r["errors"] or "")
            o.append(f"<tr><td>{e(r['finished_at'])}<td>{e(r['mode'])}<td>{r['imported']}<td>{r['resolved']}<td>{r['forecasted']}<td class={'bad' if bad else 'ok'}>{e(bad) if bad else 'none'}")
        o.append("</table>")
    return "".join(o)
