"""Pipeline tests against a FAKE Manifold (saved-style data). Real Manifold is untested until the first live run."""
import json, os, tempfile, unittest
from datetime import datetime, timedelta, timezone
from unittest import mock
from collective import config as cfgmod, guard, maintenance, manifold, run as runmod
from collective.db import connect
from collective.synthetic import MockProvider

NOW = datetime.now(timezone.utc)
ms = lambda days: int((NOW + timedelta(days=days)).timestamp() * 1000)
DESC = "Resolves YES if the official source reports the event happened before the close date."

def mk(i, **kw):
    d = dict(id=f"m{i}", question=f"Will event {i} happen?", outcomeType="BINARY", probability=0.4, uniqueBettorCount=30, volume=500,
             createdTime=ms(-1), closeTime=ms(20), isResolved=False, textDescription=DESC, url=f"https://manifold.markets/x/m{i}")
    d.update(kw); return d

class Fake:
    def __init__(self, markets): self.m = {x["id"]: x for x in markets}; self.calls = []
    def __call__(self, path):
        self.calls.append(path)
        if path.startswith("/markets"):
            return sorted(self.m.values(), key=lambda x: -x["createdTime"]) if "before=" not in path else []
        return self.m[path.split("/market/")[1]]

def cfg(**over):
    c = cfgmod.load("/nonexistent"); c.update(over); return c

class Manifold(unittest.TestCase):
    def setUp(self): self.con = connect(":memory:")

    def test_filters_limit_and_dedupe(self):
        ms_ = [mk(1), mk(2, outcomeType="MULTIPLE_CHOICE"), mk(3, closeTime=ms(2)), mk(4, probability=0.99), mk(5, uniqueBettorCount=2),
               mk(6, isResolved=True), mk(7, createdTime=ms(-40)), mk(8, textDescription=""), mk(9), mk(10)]
        f = Fake(ms_); c = cfg(daily_import_limit=2)
        st = manifold.import_questions(self.con, c, f, NOW)
        self.assertEqual(st["imported"], 2)
        ids = {r[0] for r in self.con.execute("SELECT external_id FROM questions")}
        self.assertTrue(ids <= {"m1", "m9", "m10"})
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM market_snapshots").fetchone()[0], 2)
        self.assertEqual(manifold.import_questions(self.con, c, f, NOW)["imported"], 0)   # daily limit already used
        c2 = cfg(daily_import_limit=10)
        manifold.import_questions(self.con, c2, f, NOW)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM questions").fetchone()[0], 3)  # no duplicates, bad ones excluded

    def test_resolution_mapping(self):
        mks = [mk(i) for i in range(1, 7)]; f = Fake(mks)
        manifold.import_questions(self.con, cfg(daily_import_limit=10), f, NOW)
        f.m["m1"].update(isResolved=True, resolution="YES"); f.m["m2"].update(isResolved=True, resolution="NO")
        f.m["m3"].update(isResolved=True, resolution="MKT"); f.m["m4"].update(isResolved=True, resolution="CANCEL")
        f.m["m5"].update(isResolved=True, resolution="YES", question="Will event 5 happen by Friday instead?")
        st = manifold.resolve_open(self.con, cfg(), f, NOW)
        self.assertEqual((st["resolved"], st["ambiguous"]), (2, 3))
        out = {r["external_id"]: (r["status"], r["outcome"]) for r in self.con.execute(
            "SELECT q.external_id,r.status,r.outcome FROM resolutions r JOIN questions q ON q.id=r.question_id")}
        self.assertEqual(out["m1"], ("resolved", 1)); self.assertEqual(out["m2"], ("resolved", 0))
        for k in ("m3", "m4", "m5"): self.assertEqual(out[k], ("ambiguous", None))
        self.assertNotIn("m6", out)                                                    # unresolved untouched
        self.assertEqual(manifold.resolve_open(self.con, cfg(), f, NOW)["checked"], 1)  # idempotent

class SelectionLog(unittest.TestCase):
    def setUp(self): self.con = connect(":memory:")

    def rows(self): return {(r["external_id"], r["decision"]): r for r in self.con.execute("SELECT * FROM candidate_log")}

    def test_every_decision_logged_with_metrics(self):
        mks = [mk(1, uniqueBettorCount=50), mk(2, uniqueBettorCount=40), mk(3, outcomeType="PSEUDO_NUMERIC"), mk(4, closeTime=ms(2)),
               mk(5, probability=0.99), mk(6, uniqueBettorCount=2), mk(7, isResolved=True), mk(8, createdTime=ms(-40)), mk(9, textDescription="")]
        f = Fake(mks); manifold.import_questions(self.con, cfg(daily_import_limit=1), f, NOW)
        r = self.rows()
        self.assertEqual(r[("m1", "included")]["bettors"], 50)
        self.assertIsNotNone(r[("m1", "included")]["question_id"]); self.assertIn("rank 1", r[("m1", "included")]["reason"])
        self.assertEqual(r[("m2", "excluded")]["reason"], "eligible but daily limit reached")
        self.assertEqual(r[("m3", "excluded")]["reason"], "not binary")
        self.assertIn("day window", r[("m4", "excluded")]["reason"]); self.assertAlmostEqual(r[("m4", "excluded")]["days_to_close"], 2, 0)
        self.assertEqual(r[("m5", "excluded")]["reason"], "probability missing or extreme")
        self.assertEqual(r[("m6", "excluded")]["reason"], "too few bettors"); self.assertEqual(r[("m6", "excluded")]["bettors"], 2)
        self.assertEqual(r[("m7", "excluded")]["reason"], "already resolved")
        self.assertNotIn(("m8", "excluded"), r)                                  # outside recency window: not in the universe
        n = len(r)
        manifold.import_questions(self.con, cfg(daily_import_limit=1), f, NOW)  # same day again: nothing new, no duplicates
        self.assertEqual(len(self.rows()), n)

    def test_logged_when_criteria_missing_and_cap_respected(self):
        f = Fake([mk(1, textDescription=""), mk(2, probability=0.99), mk(3, probability=0.98), mk(4, probability=0.97)])
        manifold.import_questions(self.con, cfg(daily_import_limit=5, log_excluded_cap=2), f, NOW)
        n_excl = self.con.execute("SELECT COUNT(*) FROM candidate_log WHERE decision='excluded'").fetchone()[0]
        self.assertEqual(n_excl, 2)
        c = cfg(daily_import_limit=5); c["import"]["prob_max"] = 0.999
        f2 = Fake([mk(1, textDescription="")]); con2 = connect(":memory:")
        manifold.import_questions(con2, c, f2, NOW)
        self.assertEqual(con2.execute("SELECT reason FROM candidate_log").fetchone()[0], "no usable resolution criteria")

    def test_log_is_append_only_and_shown_in_report(self):
        import sqlite3
        manifold.import_questions(self.con, cfg(daily_import_limit=2), Fake([mk(1), mk(2, uniqueBettorCount=1)]), NOW)
        with self.assertRaises(sqlite3.DatabaseError): self.con.execute("UPDATE candidate_log SET reason='x'")
        with self.assertRaises(sqlite3.DatabaseError): self.con.execute("DELETE FROM candidate_log")
        from collective import report
        h = report.to_html(report.build(self.con)); self.assertIn("How questions are selected", h); self.assertIn("too few bettors", h)
        self.assertIn("Latest questions the lab picked", h)

class Guard(unittest.TestCase):
    def setUp(self): self.con = connect(":memory:")
    def env(self, **kv): return mock.patch.dict(os.environ, kv, clear=True)

    def test_collect_only_never_calls(self):
        with self.env(GOOGLE_API_KEY="k", ANTHROPIC_API_KEY="k"):
            self.assertEqual(guard.allowed_providers(cfg(), self.con)[0], [])

    def test_free_mode_only_approved(self):
        with self.env(GOOGLE_API_KEY="k", ANTHROPIC_API_KEY="k"):
            c = cfg(mode="free_forecast", models={"anthropic": "", "openai": "", "google": "gm"}, approved_free_providers=["google"])
            ok, why = guard.allowed_providers(c, self.con)
            self.assertEqual([p.name for p in ok], ["google"]); self.assertTrue(any("anthropic" in w for w in why))
        with self.env(GOOGLE_API_KEY="k"):   # key present but no model id configured -> unusable, nothing guessed
            c = cfg(mode="free_forecast", approved_free_providers=["google"])
            self.assertEqual(guard.allowed_providers(c, self.con)[0], [])

    def test_paid_needs_flag_budget_prices(self):
        base = dict(mode="paid_forecast")
        with self.env(ANTHROPIC_API_KEY="k"):
            self.assertEqual(guard.allowed_providers(cfg(**base), self.con)[0], [])                          # allow_paid False
            self.assertEqual(guard.allowed_providers(cfg(allow_paid=True, monthly_budget_usd=0, **base), self.con)[0], [])
            self.assertEqual(guard.allowed_providers(cfg(allow_paid=True, monthly_budget_usd=5, **base), self.con)[0], [])  # no prices
        with self.env(ANTHROPIC_API_KEY="k", COLLECTIVE_ANTHROPIC_PRICE_IN="1", COLLECTIVE_ANTHROPIC_PRICE_OUT="1"):
            self.assertEqual(len(guard.allowed_providers(cfg(allow_paid=True, monthly_budget_usd=5, **base), self.con)[0]), 1)

    def test_bad_config_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "c.json"); open(p, "w").write('{"mode": "turbo"}')
            with self.assertRaises(cfgmod.ConfigError): cfgmod.load(p)

class Maintenance(unittest.TestCase):
    def test_validate_catches_shrinkage_and_missing_triggers(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.db"); con = connect(p); con.close()
            self.assertEqual(maintenance.validate(p, {"questions": 0}), [])
            self.assertTrue(any("decreased" in x for x in maintenance.validate(p, {"questions": 5})))
            import sqlite3; c = sqlite3.connect(p); c.execute("DROP TRIGGER predictions_no_delete"); c.commit(); c.close()
            self.assertTrue(any("missing trigger" in x for x in maintenance.validate(p, {})))

class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.db = os.path.join(self.d, "data", "c.db"); self.docs = os.path.join(self.d, "docs")
        self.bk = os.path.join(self.d, "bk"); self.cfgp = os.path.join(self.d, "config.json")
    def go(self, f, **cf):
        json.dump(cf, open(self.cfgp, "w"))
        with mock.patch.dict(os.environ, {}, clear=True):
            return runmod.run(self.db, self.cfgp, self.docs, f, self.bk)

    def test_collect_only_pipeline_no_keys(self):
        f = Fake([mk(i, probability=0.3 if i % 2 else 0.7) for i in range(1, 6)])
        self.assertEqual(self.go(f, daily_import_limit=5), 0)
        html = open(os.path.join(self.docs, "index.html")).read()
        self.assertIn("collect-only", html); self.assertIn("5</b>questions", html)
        self.assertFalse(any("generate" in c.lower() for c in f.calls))
        con = connect(self.db); self.assertEqual(con.execute("SELECT COUNT(*) FROM predictions").fetchone()[0], 0)
        for i in range(1, 6): f.m[f"m{i}"].update(isResolved=True, resolution="YES" if i % 2 else "NO")
        self.go(f, daily_import_limit=0)
        html = open(os.path.join(self.docs, "index.html")).read()
        self.assertIn("Market baseline", html); self.assertIn("Fewer than 30", html)
        self.assertTrue(os.path.exists(os.path.join(self.bk, "collective-last-good.db.gz")))
        self.assertEqual(connect(self.db).execute("SELECT COUNT(*) FROM runs").fetchone()[0], 2)

    def test_free_forecast_limit_and_alignment(self):
        f = Fake([mk(i) for i in range(1, 9)])
        def pair(*a): 
            x, y = MockProvider("ma", json.dumps({"probability": .6})), MockProvider("mb", json.dumps({"probability": .8}))
            x.name, y.name = "mocka", "mockb"; return [x, y]
        with mock.patch.object(guard, "_all_candidates", pair):
            self.go(f, mode="free_forecast", approved_free_providers=["mocka", "mockb"], daily_import_limit=8, daily_forecast_limit=3)
            con = connect(self.db)
            self.assertEqual(con.execute("SELECT COUNT(DISTINCT question_id) FROM predictions").fetchone()[0], 3)   # daily cap
            self.assertEqual(con.execute("SELECT COUNT(*) FROM market_snapshots WHERE source='manifold@forecast'").fetchone()[0], 3)
            self.go(f, mode="free_forecast", approved_free_providers=["mocka", "mockb"], daily_import_limit=8, daily_forecast_limit=3)
            self.assertEqual(connect(self.db).execute("SELECT COUNT(DISTINCT question_id) FROM predictions").fetchone()[0], 3)  # cap holds same day
        # resolved-before-forecast markets are skipped (leakage guard)
        f2 = Fake([mk(20)]); d2 = os.path.join(self.d, "second.db")
        with mock.patch.object(guard, "_all_candidates", pair), mock.patch.dict(os.environ, {}, clear=True):
            json.dump(dict(mode="free_forecast", approved_free_providers=["mocka", "mockb"]), open(self.cfgp, "w"))
            orig = manifold.snapshot_market
            with mock.patch.object(manifold, "snapshot_market", lambda con, q, fe, t=None: False):
                runmod.run(d2, self.cfgp, self.docs, f2, self.bk)
            self.assertEqual(connect(d2).execute("SELECT COUNT(*) FROM predictions").fetchone()[0], 0)

    def test_validation_failure_restores_and_saves_nothing(self):
        f = Fake([mk(1)]); self.go(f, daily_import_limit=1)
        n = connect(self.db).execute("SELECT COUNT(*) FROM questions").fetchone()[0]; os.remove(os.path.join(self.docs, "index.html"))
        with mock.patch.object(maintenance, "validate", return_value=["simulated corruption"]):
            self.assertEqual(self.go(Fake([mk(2)]), daily_import_limit=5), 2)
        self.assertEqual(connect(self.db).execute("SELECT COUNT(*) FROM questions").fetchone()[0], n)   # restored
        self.assertFalse(os.path.exists(os.path.join(self.docs, "index.html")))

    def test_manifold_outage_is_reported_not_fatal(self):
        def down(path): raise RuntimeError("manifold down")
        rc = self.go(down)
        self.assertEqual(rc, 1)
        self.assertIn("import:", connect(self.db).execute("SELECT errors FROM runs").fetchone()[0])
        self.assertTrue(os.path.exists(os.path.join(self.docs, "index.html")))

if __name__ == "__main__": unittest.main()
