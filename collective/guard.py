"""Spend guard. Decides which providers may be called. Default: none ($0)."""
import os
from datetime import datetime, timezone
from .providers import Anthropic, OpenAI, Google

def spent_this_month(con):
    first = datetime.now(timezone.utc).strftime("%Y-%m-01")
    return con.execute("SELECT COALESCE(SUM(cost_usd),0) FROM predictions WHERE created_at>=?", (first,)).fetchone()[0]

def _all_candidates(cfg):
    """Providers that have a key set AND a model id. Nothing is guessed except Anthropic's default."""
    m = cfg["models"]; out = []
    if os.environ.get("ANTHROPIC_API_KEY"):
        out.append(Anthropic(os.environ.get("COLLECTIVE_ANTHROPIC_MODEL") or m["anthropic"] or "claude-sonnet-5-5"))
    for cls, env, key in ((OpenAI, "OPENAI_API_KEY", "openai"), (Google, "GOOGLE_API_KEY", "google")):
        model = os.environ.get(f"COLLECTIVE_{key.upper()}_MODEL") or m[key]
        if os.environ.get(env) and model: out.append(cls(model))
    return out

def allowed_providers(cfg, con):
    """Returns (providers_allowed, reasons_refused)."""
    refused = []
    if cfg["mode"] == "collect_only":
        return [], ["collect-only mode: no AI calls"]
    free = set(cfg["approved_free_providers"]); ok = []
    paid_ok = cfg["mode"] == "paid_forecast" and cfg["allow_paid"] and cfg["monthly_budget_usd"] > 0
    for p in _all_candidates(cfg):
        if p.name in free: ok.append(p); continue
        if not paid_ok:
            refused.append(f"{p.name}: not in approved_free_providers and paid mode is off"); continue
        if os.environ.get(f"COLLECTIVE_{p.name.upper()}_PRICE_IN") is None or os.environ.get(f"COLLECTIVE_{p.name.upper()}_PRICE_OUT") is None:
            refused.append(f"{p.name}: paid use needs price env vars so spend can be counted"); continue
        if spent_this_month(con) >= cfg["monthly_budget_usd"]:
            refused.append(f"{p.name}: monthly budget reached"); continue
        ok.append(p)
    return ok, refused
