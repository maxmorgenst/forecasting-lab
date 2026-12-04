# The Collective — Future Build Brief (v1, December 2026)

## 1. The idea in one line
A platform where you ask a question and get one clear answer, produced by combining many AI models, human experts and prediction markets, weighted by their *measured* track record.

## 2. The thesis (it might be false)
Combining diverse forecasters beats relying on any one of them. The weak points: AI models share training data, so their mistakes are correlated; prediction markets are hard to beat; published results on AI vs. human forecasters were mixed when this was written. **Nothing here is proven.** The first job is to find out.

## 3. Evidence gate: what must be true before spending real money
1. Real forecasts made *before* outcomes were known, timestamped and never edited.
2. The combined forecast beats the best single model **and** the market, on the Brier score, with a confidence interval that excludes zero. (Sample size depends on the size of the gap; don't hard-code a number.)
3. Cost per forecast is justified by the improvement.
4. One specific kind of customer says they'd pay.
If these fail, stop cheaply. That is a good outcome.

## 4. What already exists (the lab)
A free, automated GitHub project that imports Manifold questions, records market prices, resolves outcomes (clean YES/NO only), logs why each question was or wasn't selected, and publishes a daily report. AI forecasting is built but switched off; a spend guard defaults to $0. It is the measurement system the real product would need.

## 5. What to build later, in order (stop at the first failed gate)
- **A. Prove the thesis.** Turn on 2–3 independent models plus web research; compare against the market; keep every prediction. Add more question sources only after checking their licensing.
- **B. One-box product.** One input, one answer, a 1–5 star confidence. Stars must map to measured accuracy ("4-star answers were right ~X% of the time") and be labelled provisional until they do. Visual first, text short, detail on request.
- **C. Make money.** Free tier with strict limits; paid tier and API only once gate 4 is met.
- **D. Go wider.** Decision support (expected value, "what should I do") and one industry vertical chosen by evidence, not by market size. Forecasts and advice need different scoring; label advice as unscored.

## 6. Non-negotiable rules
Append-only, timestamped records · no look-ahead (test only on questions created after a model's training cutoff) · synthetic data never shown as real results · never present confidence you haven't measured · decision support, not financial or medical advice · hard spending limits, defaulting to $0 · human review for ambiguous outcomes.

## 7. Moat hypothesis
Not model access (a commodity) but the accumulated record of *which sources to trust, when, and how to combine them* — including when one source beats the ensemble and when more computation isn't worth the cost.

## 8. Open questions
Which first customer and use case? Commercial licensing for each data source (Manifold's commercial use needs permission). Real cost per forecast at scale. Whether the speed users expect is achievable.

## 9. Re-visit when any of these happens
3–6 months have passed · a capable agent can set up and run the project end to end · multi-model API access gets much cheaper · someone says they'd pay.

## 10. Prompt for a future AI agent (copy-paste)
> You are building "The Collective." Read FUTURE_BUILD_BRIEF.md and the existing repository first and report what exists. Re-research today's tools, pricing and data licensing before choosing anything; don't assume this brief's technical choices still hold. Build only the smallest thing that tests the next unmet gate in section 3, with automated tests and measurable acceptance criteria. Never invent results, never present synthetic data as real, never spend money or enable paid services without my explicit approval, and keep all records timestamped and append-only. Explain decisions in plain language. When finished, report what works, what's untested, costs, and the next gate.
