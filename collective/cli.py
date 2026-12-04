import argparse, os, sys
from datetime import date
from .db import connect
from .forecaster import forecast_question, now
from . import config as cfgmod, guard
from . import report as rpt

def main(argv=None):
    ap = argparse.ArgumentParser(prog="collective")
    ap.add_argument("--db", default=os.environ.get("COLLECTIVE_DB", "collective.db"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add-question", help="create a binary question")
    a.add_argument("text"); a.add_argument("--criteria", required=True); a.add_argument("--source", required=True)
    a.add_argument("--resolves", required=True, help="YYYY-MM-DD"); a.add_argument("--domain", default="general")
    a.add_argument("--market-prob", type=float); a.add_argument("--market-source")
    f = sub.add_parser("forecast", help="run all configured models on a question"); f.add_argument("id", type=int)
    sub.add_parser("list", help="list questions")
    sub.add_parser("due", help="unresolved questions past their resolution date")
    r = sub.add_parser("resolve"); r.add_argument("id", type=int)
    r.add_argument("--outcome", choices=["yes", "no", "ambiguous"], required=True)
    r.add_argument("--source", required=True); r.add_argument("--note", default="")
    p = sub.add_parser("report"); p.add_argument("--html"); p.add_argument("--synthetic", action="store_true")
    rn = sub.add_parser("run", help="one full unattended daily run (what GitHub Actions executes)")
    rn.add_argument("--config", default="config.json")
    d = sub.add_parser("demo-synthetic", help="seed SYNTHETIC data to test the pipeline (use a separate --db!)")
    d.add_argument("--n", type=int, default=60)
    args = ap.parse_args(argv)
    con = connect(args.db)

    if args.cmd == "add-question":
        date.fromisoformat(args.resolves)
        if args.resolves <= now()[:10]: sys.exit("resolution date must be in the future")
        if (args.market_prob is None) != (args.market_source is None): sys.exit("give both --market-prob and --market-source")
        cur = con.execute("INSERT INTO questions(text,resolution_criteria,resolution_source,resolution_date,created_at,domain) VALUES(?,?,?,?,?,?)",
                          (args.text, args.criteria, args.source, args.resolves, now(), args.domain))
        if args.market_prob is not None:
            con.execute("INSERT INTO market_snapshots(question_id,probability,source,observed_at) VALUES(?,?,?,?)",
                        (cur.lastrowid, args.market_prob, args.market_source, now()))
        con.commit(); print(f"question {cur.lastrowid} created")
    elif args.cmd == "forecast":
        cfg = cfgmod.load(os.environ.get("COLLECTIVE_CONFIG", "config.json"))
        provs, why = guard.allowed_providers(cfg, con)
        if len(provs) < 2: sys.exit("need >=2 allowed providers for an ensemble. " + "; ".join(why))
        for x in forecast_question(con, args.id, provs):
            print(x["provider"], x["model_id"], x["status"], x["probability"] if x["status"] == "ok" else x["error"])
    elif args.cmd == "list":
        for q in con.execute("SELECT q.id,q.resolution_date,q.text,q.is_synthetic,(SELECT status FROM resolutions WHERE question_id=q.id ORDER BY id DESC LIMIT 1) rs FROM questions q"):
            print(q["id"], q["resolution_date"], q["rs"] or "open", "SYN" if q["is_synthetic"] else "", q["text"][:70])
    elif args.cmd == "due":
        for q in con.execute("""SELECT id,resolution_date,text,resolution_source FROM questions q WHERE resolution_date<=? AND is_synthetic=0
            AND NOT EXISTS(SELECT 1 FROM resolutions WHERE question_id=q.id AND status='resolved')""", (now()[:10],)):
            print(q["id"], q["resolution_date"], q["text"][:60], "| check:", q["resolution_source"])
    elif args.cmd == "resolve":
        o = {"yes": 1, "no": 0, "ambiguous": None}[args.outcome]
        con.execute("INSERT INTO resolutions(question_id,status,outcome,source,note,resolved_at) VALUES(?,?,?,?,?,?)",
                    (args.id, "ambiguous" if o is None else "resolved", o, args.source, args.note, now()))
        con.commit(); print("recorded (ambiguous outcomes are excluded from scoring)" if o is None else "recorded")
    elif args.cmd == "report":
        rep = rpt.build(con, synthetic=args.synthetic); print(rpt.to_text(rep))
        if args.html: open(args.html, "w").write(rpt.to_html(rep)); print("wrote", args.html)
    elif args.cmd == "run":
        from .run import run as do_run
        sys.exit(do_run(db_path=args.db if args.db != "collective.db" else "data/collective.db", cfg_path=args.config))
    elif args.cmd == "demo-synthetic":
        from .synthetic import seed_synthetic
        seed_synthetic(con, args.n); print(f"seeded {args.n} SYNTHETIC questions; run: report --synthetic")

if __name__ == "__main__": main()
