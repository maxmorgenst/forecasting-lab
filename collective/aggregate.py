"""Deliberately simple aggregators. No tuned weights until data justifies them."""
import math

def mean(ps): return sum(ps) / len(ps)

def median(ps):
    s = sorted(ps); n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2

def extremized_mean(ps, a=1.5, eps=1e-3):
    """Mean in log-odds space, pushed away from 0.5 by fixed factor a.
    a=1.5 is an UNTUNED literature-inspired default; treat as a baseline to test, not a truth."""
    ps = [min(max(p, eps), 1 - eps) for p in ps]
    z = a * mean([math.log(p / (1 - p)) for p in ps])
    return 1 / (1 + math.exp(-z))

METHODS = {"mean": mean, "median": median, "extremized_mean_a1.5": extremized_mean}

def aggregate_all(ps):
    return {name: fn(ps) for name, fn in METHODS.items()}
