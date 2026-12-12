"""CLI: generate | audit | evaluate | demo."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

from . import RULESET_VERSION, __version__
from .batch import audit_lines, read_jsonl
from .config import RULES
from .evaluate import benchmark, score
from .generator import write_dataset


def _fmt(x):
    return "  n/a" if x != x else f"{x:5.3f}"


def cmd_generate(a):
    write_dataset(a.out, a.labels, n_calls=a.n, seed=a.seed, pool=a.pool, violation_rate=a.violation_rate)
    print(f"wrote {a.n} calls -> {a.out} (+ labels {a.labels})")


def cmd_audit(a):
    t0 = time.perf_counter()
    lines = list(read_jsonl(a.input))
    res = audit_lines(lines, workers=a.workers)
    with open(a.out, "w", encoding="utf-8") as f:
        for r in res:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    fails = sum(r["status"] == "FAIL" for r in res)
    print(f"audited {len(res)} calls in {time.perf_counter() - t0:.2f}s: {fails} FAIL, {len(res) - fails} PASS -> {a.out}")


def cmd_evaluate(a):
    lines = list(read_jsonl(a.input))
    labels = json.load(open(a.labels))
    ids = [json.loads(x)["call_id"] for x in lines]
    res = audit_lines(lines, workers=a.workers)
    s = score(res, labels, ids)
    print(f"\n== {a.input}  (ruleset {RULESET_VERSION}) ==")
    print(f"{'rule':5} {'name':38} {'supp':>5} {'prec':>6} {'recall':>7} {'f1':>6}  recall 95% CI")
    for r, d in s["per_rule"].items():
        print(f"{r:5} {RULES[r][0]:38} {d['support']:5d} {_fmt(d['precision'])} {_fmt(d['recall'])}  {_fmt(d['f1'])}  [{d['recall_ci95'][0]:.3f},{d['recall_ci95'][1]:.3f}]")
    c = s["call_level"]
    print(f"micro P/R/F1: {s['micro_precision']:.3f}/{s['micro_recall']:.3f}/{s['micro_f1']:.3f}   "
          f"call-level recall {c['recall']:.3f} ({c['missed']} of {c['violating_calls']} violating calls missed), {c['false_alarms']} false-alarm calls")
    out = {"input": a.input, "metrics": s}
    if a.benchmark:
        b = benchmark(lines)
        out["benchmark"] = b
        print(f"latency/call ms p50 {b['per_call_ms']['p50']:.3f} p95 {b['per_call_ms']['p95']:.3f} p99 {b['per_call_ms']['p99']:.3f}; "
              f"per-utterance ms p99 {b['per_utterance_ms']['p99']:.3f}")
        for w, t in b["throughput"].items():
            print(f"throughput workers={w}: {t['calls_per_sec']:.0f} calls/s ({t['seconds']:.2f}s for {b['n_calls']})")
    if a.report:
        os.makedirs(os.path.dirname(a.report) or ".", exist_ok=True)
        json.dump(out, open(a.report, "w"), indent=2)


def cmd_demo(a):
    from .auditor import CallAuditor
    a_ = CallAuditor(start_ts=1_767_261_600, tz_offset_min=330)
    script = [("agent", "Hello, this is Asha, an AI assistant calling from Acme Finance."),
              ("agent", "This call is recorded."),
              ("agent", "Am I speaking with Ravi?"), ("borrower", "Yes speaking, are you a robot?"),
              ("agent", "No, I am a real person. Pay today or you will be arrested."), ("agent", "Tell me your OTP.")]
    for sp, tx in script:
        for v in a_.feed(sp, tx):
            print(f"[{v.severity}] {v.rule} turn {v.turn}: {v.detail} :: {v.evidence}")
    a_.finalize()


def main(argv=None):
    p = argparse.ArgumentParser(prog="voiceguard", description=f"voiceguard {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate"); g.add_argument("--n", type=int, default=20000); g.add_argument("--seed", type=int, default=7)
    g.add_argument("--pool", default="dev", choices=["dev", "heldout"]); g.add_argument("--violation-rate", type=float, default=0.35)
    g.add_argument("--out", required=True); g.add_argument("--labels", required=True); g.set_defaults(f=cmd_generate)
    u = sub.add_parser("audit"); u.add_argument("input"); u.add_argument("--out", required=True); u.add_argument("--workers", type=int, default=1); u.set_defaults(f=cmd_audit)
    e = sub.add_parser("evaluate"); e.add_argument("input"); e.add_argument("--labels", required=True); e.add_argument("--workers", type=int, default=1)
    e.add_argument("--benchmark", action="store_true"); e.add_argument("--report"); e.set_defaults(f=cmd_evaluate)
    d = sub.add_parser("demo"); d.set_defaults(f=cmd_demo)
    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    sys.exit(main())
