"""Proper scoring rules, calibration, bootstrap uncertainty. Pure functions, no DB."""
import math, random

EPS = 0.01
def brier(p, y): return (p - y) ** 2
def logloss(p, y):
    p = min(max(p, EPS), 1 - EPS)
    return -(y * math.log(p) + (1 - y) * math.log(1 - p))

def bootstrap_ci(xs, iters=2000, seed=0):
    """95% percentile bootstrap CI of the mean, resampling questions."""
    if len(xs) < 2: return (float("nan"), float("nan"))
    rng = random.Random(seed); n = len(xs)
    means = sorted(sum(xs[rng.randrange(n)] for _ in range(n)) / n for _ in range(iters))
    return means[int(0.025 * iters)], means[int(0.975 * iters) - 1]

def score_table(rows, names, baseline=None):
    """rows: list of {name: prob, '_y': 0/1}. Only questions where ALL `names` have a forecast are used
    (fair comparison on a common set). Returns list of dicts."""
    common = [r for r in rows if all(n in r for n in names)]
    out = []
    for n in names:
        b = [brier(r[n], r["_y"]) for r in common]
        l = [logloss(r[n], r["_y"]) for r in common]
        row = dict(name=n, n=len(common), brier=sum(b) / len(b) if b else float("nan"),
                   brier_ci=bootstrap_ci(b), logloss=sum(l) / len(l) if l else float("nan"))
        if baseline and n != baseline and common:
            d = [brier(r[n], r["_y"]) - brier(r[baseline], r["_y"]) for r in common]
            row["d_vs_base"] = sum(d) / len(d); row["d_ci"] = bootstrap_ci(d)
        out.append(row)
    return out

def calibration(rows, name, bins=5, min_bin=5):
    """Equal-width bins; bins with fewer than min_bin items are flagged, not hidden."""
    pts = [(r[name], r["_y"]) for r in rows if name in r]
    out = []
    for i in range(bins):
        lo, hi = i / bins, (i + 1) / bins
        b = [(p, y) for p, y in pts if lo <= p < hi or (i == bins - 1 and p == 1.0)]
        out.append(dict(lo=lo, hi=hi, n=len(b),
                        mean_pred=sum(p for p, _ in b) / len(b) if b else None,
                        freq=sum(y for _, y in b) / len(b) if b else None, reliable=len(b) >= min_bin))
    return out
