"""SYNTHETIC forecasters with known skill, to test the pipeline. Never real accuracy."""
import random
from .providers import Provider
from .forecaster import now

def seed_synthetic(con, n=60, seed=1):
    """Creates n synthetic questions with hidden true probabilities and resolves them."""
    rng = random.Random(seed); ids = []
    for i in range(n):
        p_true = rng.betavariate(0.8, 0.8)
        y = 1 if rng.random() < p_true else 0
        cur = con.execute("INSERT INTO questions(text,resolution_criteria,resolution_source,resolution_date,created_at,domain,is_synthetic) VALUES(?,?,?,?,?,?,1)",
                          (f"[SYNTHETIC] event {i}", "synthetic", "simulation", "2099-01-01", now(), "synthetic"))
        qid = cur.lastrowid; ids.append(qid)
        shared = rng.gauss(0, 0.6)            # correlated error shared by all "models"
        ts = now()
        for name, noise in (("synthA", 0.5), ("synthB", 0.8), ("synthC", 1.2)):
            z = _logit(p_true) + shared + rng.gauss(0, noise)
            con.execute("INSERT INTO predictions(question_id,provider,model_id,status,probability,knows_outcome,created_at) VALUES(?,?,?,?,?,0,?)",
                        (qid, "synthetic", name, "ok", _clip(_sig(z)), ts))
        ps = [r[0] for r in con.execute("SELECT probability FROM predictions WHERE question_id=?", (qid,))]
        from .aggregate import aggregate_all
        for m, p in aggregate_all(ps).items():
            con.execute("INSERT INTO ensembles(question_id,method,probability,inputs,created_at) VALUES(?,?,?,?,?)", (qid, m, p, "synthetic", ts))
        con.execute("INSERT INTO market_snapshots(question_id,probability,source,observed_at) VALUES(?,?,?,?)",
                    (qid, _clip(_sig(_logit(p_true) + rng.gauss(0, 0.4))), "synthetic", ts))
        con.execute("INSERT INTO resolutions(question_id,status,outcome,source,note,resolved_at) VALUES(?, 'resolved',?,?,?,?)",
                    (qid, y, "simulation", "synthetic", ts))
    con.commit(); return ids

import math
def _logit(p): p = min(max(p, 1e-3), 1 - 1e-3); return math.log(p / (1 - p))
def _sig(z): return 1 / (1 + math.exp(-z))
def _clip(p): return min(max(p, 0.01), 0.99)

class MockProvider(Provider):
    """Test double for unit tests. Clearly not a real model."""
    name = "mock"
    def __init__(self, model_id, reply): super().__init__(model_id); self.reply = reply
    def complete(self, system, prompt):
        if isinstance(self.reply, Exception): raise self.reply
        return self.reply, {"in": 10, "out": 10}
