"""Settings live in config.json (editable on GitHub's website). Safe defaults = $0, collect-only."""
import copy, json, os

DEFAULTS = {
    "mode": "collect_only",              # collect_only | free_forecast | paid_forecast
    "daily_import_limit": 5,             # new questions per run
    "daily_forecast_limit": 5,           # questions forecast per day
    "approved_free_providers": [],       # e.g. ["google"]: ONLY providers you confirm are on a no-billing free tier
    "allow_paid": False,                 # paid mode needs this AND a budget > 0
    "monthly_budget_usd": 0,
    "models": {"anthropic": "", "openai": "", "google": ""},
    "import": {"min_days_to_close": 7, "max_days_to_close": 60, "max_age_days": 14,
               "min_bettors": 10, "min_volume": 0, "prob_min": 0.03, "prob_max": 0.97, "max_pages": 4},
    "resolve_cap": 400,
    "log_excluded_cap": 300,             # max skipped-question rows logged per run (keeps the file small)
}
MODES = ("collect_only", "free_forecast", "paid_forecast")

class ConfigError(Exception): pass

def _merge(base, over):
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict): _merge(base[k], v)
        else: base[k] = v
    return base

def load(path="config.json"):
    cfg = copy.deepcopy(DEFAULTS)
    if os.path.exists(path):
        try:
            with open(path) as fh: _merge(cfg, json.load(fh))
        except json.JSONDecodeError as e: raise ConfigError(f"config.json is not valid JSON: {e}")
    if os.environ.get("COLLECTIVE_MODE"): cfg["mode"] = os.environ["COLLECTIVE_MODE"]
    if cfg["mode"] not in MODES: raise ConfigError(f"mode must be one of {MODES}, got {cfg['mode']!r}")
    return cfg
