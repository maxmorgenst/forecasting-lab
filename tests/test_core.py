import math, sqlite3, unittest, json
from collective.db import connect
from collective.scoring import brier, logloss, calibration, score_table
from collective.aggregate import mean, median, extremized_mean
from collective.forecaster import forecast_question, parse
from collective.providers import ProviderError
from collective.synthetic import MockProvider, seed_synthetic
from collective import report

def q(con, d="2099-01-01"):
    return con.execute("INSERT INTO questions(text,resolution_criteria,resolution_source,resolution_date,created_at) VALUES('t','c','s',?,'2026-01-01')", (d,)).lastrowid

OK = lambda p: json.dumps({"probability": p, "reasoning": "r", "assumptions": ["a"], "knows_outcome": False})

class T(unittest.TestCase):
    def setUp(self): self.con = connect(":memory:")

    def test_scores(self):
        self.assertAlmostEqual(brier(0.7, 1), 0.09)
        self.assertAlmostEqual(logloss(0.5, 1), math.log(2))
        self.assertTrue(math.isfinite(logloss(0.0, 1)))   # clipped

    def test_aggregates(self):
        self.assertAlmostEqual(mean([.2, .4]), .3); self.assertEqual(median([.1, .9, .5]), .5)
        self.assertAlmostEqual(extremized_mean([.5, .5]), .5)
        self.assertGreater(extremized_mean([.7, .7]), .7)

    def test_parse(self):
        self.assertEqual(parse("junk " + OK(0.3) + " tail")[0], 0.3)
        for bad in ("no json", '{"probability": 1.5}', '{"x":1}'):
            with self.assertRaises((ValueError, KeyError)): parse(bad)

    def test_forecast_flow_and_failure_isolation(self):
        qid = q(self.con)
        provs = [MockProvider("a", OK(.6)), MockProvider("b", OK(.8)), MockProvider("c", ProviderError("boom"))]
        forecast_question(self.con, qid, provs)
        st = {r["model_id"]: r["status"] for r in self.con.execute("SELECT * FROM predictions")}
        self.assertEqual(st, {"a": "ok", "b": "ok", "c": "error"})
        m = self.con.execute("SELECT probability FROM ensembles WHERE method='mean'").fetchone()[0]
        self.assertAlmostEqual(m, .7)

    def test_no_ensemble_if_too_few_or_leaked(self):
        qid = q(self.con)
        leak = json.dumps({"probability": .9, "knows_outcome": True})
        forecast_question(self.con, qid, [MockProvider("a", OK(.5)), MockProvider("b", leak)])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM ensembles").fetchone()[0], 0)

    def test_no_double_forecast_and_no_retrospective(self):
        qid = q(self.con); P = [MockProvider("a", OK(.5)), MockProvider("b", OK(.5))]
        forecast_question(self.con, qid, P)
        with self.assertRaises(ValueError): forecast_question(self.con, qid, P)
        with self.assertRaises(ValueError): forecast_question(self.con, q(self.con, "2020-01-01"), P)

    def test_immutability(self):
        qid = q(self.con); forecast_question(self.con, qid, [MockProvider("a", OK(.5)), MockProvider("b", OK(.5))])
        for sql in ("UPDATE predictions SET probability=.1", "DELETE FROM predictions", "UPDATE ensembles SET probability=.1",
                    "DELETE FROM questions", "UPDATE questions SET text='x'"):
            with self.assertRaises(sqlite3.DatabaseError): self.con.execute(sql)

    def test_common_set_scoring_and_calibration(self):
        rows = [{"_y": 1, "a": .9, "b": .6}, {"_y": 0, "a": .1}, {"_y": 1, "a": .8, "b": .7}]
        t = score_table(rows, ["a", "b"], "a")
        self.assertEqual(t[0]["n"], 2)            # row without b excluded
        cal = calibration([{"_y": 1, "a": .95}] * 3, "a")
        self.assertFalse(cal[-1]["reliable"])

    def test_synthetic_report_labeled_and_ambiguous_excluded(self):
        seed_synthetic(self.con, n=40)
        txt = report.to_text(report.build(self.con, synthetic=True))
        self.assertIn("SYNTHETIC", txt)
        self.assertEqual(report.build(self.con, synthetic=False)["n_resolved"], 0)  # real report stays empty
        qid = q(self.con)
        self.con.execute("INSERT INTO resolutions(question_id,status,outcome,source,resolved_at) VALUES(?,'ambiguous',NULL,'s','x')", (qid,))
        self.assertEqual(report.build(self.con, synthetic=False)["n_resolved"], 0)

if __name__ == "__main__": unittest.main()
