"""Runs providers independently and in parallel; stores every result (including failures)."""
import json, re, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from .aggregate import aggregate_all
from .providers import ProviderError

SYSTEM = ("You are a careful probabilistic forecaster. Reply with ONLY a JSON object: "
          '{"probability": <number 0-1>, "reasoning": "<=60 words", "assumptions": ["..."], '
          '"knows_outcome": <true|false>}. Set knows_outcome to true ONLY if you already know how this '
          "question resolved; otherwise forecast honestly. Never output 0 or 1 exactly unless certain.")

def now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")

def build_prompt(q):
    return (f"Today's date: {now()[:10]}\nQuestion: {q['text']}\nResolution criteria: {q['resolution_criteria']}\n"
            f"Resolution source: {q['resolution_source']}\nResolves by: {q['resolution_date']}\n"
            "Give the probability the question resolves YES.")

def parse(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m: raise ValueError("no JSON object in response")
    d = json.loads(m.group(0))
    p = float(d["probability"])
    if not (0.0 <= p <= 1.0): raise ValueError(f"probability out of range: {p}")
    return p, str(d.get("reasoning", ""))[:500], json.dumps(d.get("assumptions", []))[:1000], int(bool(d.get("knows_outcome", False)))

def _call(provider, q):
    t0 = time.time()
    try:
        text, usage = provider.complete(SYSTEM, build_prompt(q))
        p, why, assum, leak = parse(text)
        return dict(provider=provider.name, model_id=provider.model_id, status="ok", probability=p, reasoning=why,
                    assumptions=assum, knows_outcome=leak, error=None, latency_ms=int((time.time() - t0) * 1000),
                    input_tokens=usage.get("in"), output_tokens=usage.get("out"), cost_usd=provider.cost(usage))
    except (ProviderError, ValueError, KeyError, json.JSONDecodeError) as e:
        return dict(provider=provider.name, model_id=provider.model_id, status="error", probability=None, reasoning=None,
                    assumptions=None, knows_outcome=0, error=str(e)[:300], latency_ms=int((time.time() - t0) * 1000),
                    input_tokens=None, output_tokens=None, cost_usd=None)

def forecast_question(con, qid, providers, min_models=2):
    q = con.execute("SELECT * FROM questions WHERE id=?", (qid,)).fetchone()
    if q is None: raise ValueError("no such question")
    if con.execute("SELECT 1 FROM predictions WHERE question_id=? LIMIT 1", (qid,)).fetchone():
        raise ValueError("question already forecast; predictions are never overwritten")
    if q["resolution_date"] <= now()[:10] and not q["is_synthetic"]:
        raise ValueError("resolution date has passed; refusing retrospective forecast")
    with ThreadPoolExecutor(max_workers=max(1, len(providers))) as ex:   # independent: no model sees another's output
        results = list(ex.map(lambda p: _call(p, dict(q)), providers))
    ts = now()
    for r in results:
        con.execute("INSERT INTO predictions(question_id,provider,model_id,status,probability,reasoning,assumptions,knows_outcome,"
                    "error,latency_ms,input_tokens,output_tokens,cost_usd,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (qid, r["provider"], r["model_id"], r["status"], r["probability"], r["reasoning"], r["assumptions"],
                     r["knows_outcome"], r["error"], r["latency_ms"], r["input_tokens"], r["output_tokens"], r["cost_usd"], ts))
    good = [r for r in results if r["status"] == "ok" and not r["knows_outcome"]]
    if len(good) >= min_models:
        inputs = json.dumps([f'{r["provider"]}:{r["model_id"]}' for r in good])
        for method, p in aggregate_all([r["probability"] for r in good]).items():
            con.execute("INSERT INTO ensembles(question_id,method,probability,inputs,created_at) VALUES(?,?,?,?,?)",
                        (qid, method, p, inputs, ts))
    con.commit()
    return results
