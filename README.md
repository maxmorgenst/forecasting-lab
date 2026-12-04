# The Collective — Forecasting Lab

An unattended, near-$0 research lab that asks one question: do AI forecasts (alone or combined) beat prediction-market prices?
**Start with START_HERE.md** (plain-language setup). The long-term plan is in FUTURE_BUILD_BRIEF.md. Stdlib Python 3.10+, SQLite, GitHub Actions + Pages.

Stages: (1) collect-only: import Manifold questions, record market prices, auto-resolve, publish report — no AI, no keys.
(2) free forecasting: one free-tier AI model vs the market. (3) only then consider spending anything.

## Safety design
- Default mode is `collect_only`. Paid providers are blocked unless `mode=paid_forecast` AND `allow_paid` AND `monthly_budget_usd>0`
  AND price env vars are set; the workflow never passes paid keys. A free provider must be listed in `approved_free_providers`.
- Daily caps on imports and forecasts. Models never see the market price. A market that has resolved before forecasting is skipped.
- Records are append-only (DB triggers). Every run: backup → work → validate (integrity, row counts never shrink, triggers present)
  → on failure restore and save nothing. One run at a time (workflow concurrency lock).
- Selection log: every market considered gets a recorded decision (included/excluded + reason + bettors, volume, probability, days to close),
  shown on the report, so results can be read against the filtered sample.
- Resolution: only clean YES/NO counts; MKT/CANCEL or an edited question text → ambiguous, excluded from scoring.
- The published report only shows real data. Synthetic data is available only via `python -m collective demo-synthetic` in a separate DB.

## Local commands
    python -m unittest discover -s tests          # 23 tests
    python -m collective run                       # one full daily run (uses data/ and docs/)
    python -m collective --db /tmp/syn.db demo-synthetic && python -m collective --db /tmp/syn.db report --synthetic

## Known limitations
- The Manifold client was written from API docs and tested only against a fake server. The first live GitHub run is the real test.
- Manifold is play-money and creator-resolved; treat as an experimental source. Check its terms before any commercial use.
- Market price at import is the baseline; AI forecasts are compared with the market price taken just before they were made.
- OpenAI/Anthropic/Google adapters exist, but only Google is wired into the workflow, and none have been run live.
- No accuracy claim is supportable until there are many resolved questions with intervals that exclude zero.
