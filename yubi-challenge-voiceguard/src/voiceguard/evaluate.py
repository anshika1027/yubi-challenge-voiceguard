"""Evaluation: per-rule precision/recall/F1 with Wilson 95% CIs, and latency/throughput."""
from __future__ import annotations

import math
import statistics
import time
from collections import defaultdict

from .batch import audit_call, audit_lines
from .config import CONTENT_RULES, DEFAULT_POLICY
from .normalize import normalize


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def score(verdicts: list[dict], labels: dict[str, list[str]], call_ids: list[str]) -> dict:
    tp, fp, fn = defaultdict(int), defaultdict(int), defaultdict(int)
    support = defaultdict(int)
    for v, cid in zip(verdicts, call_ids):
        pred = {x["rule"] for x in v["violations"]}
        gold = set(labels.get(cid, []))
        for r in CONTENT_RULES:
            if r in pred and r in gold:
                tp[r] += 1
            elif r in pred:
                fp[r] += 1
            elif r in gold:
                fn[r] += 1
            support[r] += r in gold
    rows = {}
    for r in CONTENT_RULES:
        p = tp[r] / (tp[r] + fp[r]) if tp[r] + fp[r] else float("nan")
        rc = tp[r] / (tp[r] + fn[r]) if tp[r] + fn[r] else float("nan")
        f1 = 2 * p * rc / (p + rc) if p == p and rc == rc and p + rc else float("nan")
        lo, hi = wilson(tp[r], tp[r] + fn[r])
        rows[r] = {"support": support[r], "tp": tp[r], "fp": fp[r], "fn": fn[r], "precision": p, "recall": rc, "f1": f1, "recall_ci95": [lo, hi]}
    TP, FP, FN = sum(tp.values()), sum(fp.values()), sum(fn.values())
    mp, mr = TP / (TP + FP) if TP + FP else 0.0, TP / (TP + FN) if TP + FN else 0.0
    # call-level: does the system correctly flag "any violation"?
    gold_any = [bool(labels.get(c)) for c in call_ids]
    pred_any = [any(x["rule"] != "R00" for x in v["violations"]) for v in verdicts]
    ctp = sum(g and p for g, p in zip(gold_any, pred_any))
    cfn = sum(g and not p for g, p in zip(gold_any, pred_any))
    cfp = sum((not g) and p for g, p in zip(gold_any, pred_any))
    return {"per_rule": rows, "micro_precision": mp, "micro_recall": mr,
            "micro_f1": 2 * mp * mr / (mp + mr) if mp + mr else 0.0,
            "call_level": {"violating_calls": sum(gold_any), "missed": cfn, "false_alarms": cfp,
                           "recall": ctp / (ctp + cfn) if ctp + cfn else float("nan"),
                           "precision": ctp / (ctp + cfp) if ctp + cfp else float("nan")}}


def benchmark(lines: list[str], policy=DEFAULT_POLICY, workers=(1, 2)) -> dict:
    import json
    calls = [json.loads(x) for x in lines[:5000]]
    lat = []
    for c in calls:
        t0 = time.perf_counter()
        audit_call(c, policy)
        lat.append((time.perf_counter() - t0) * 1e3)
    lat.sort()
    pct = lambda q: lat[min(len(lat) - 1, int(q * len(lat)))]
    # single-utterance guard latency (pre-speech check path)
    from .auditor import CallAuditor
    ul = []
    for c in calls[:1000]:
        for t in c["turns"][:6]:
            if t["speaker"] == "agent":
                a = CallAuditor(start_ts=c["start_ts"], tz_offset_min=c["tz_offset_min"])
                t0 = time.perf_counter()
                a.feed("agent", t["text"])
                ul.append((time.perf_counter() - t0) * 1e3)
    ul.sort()
    thr = {}
    for w in workers:
        t0 = time.perf_counter()
        audit_lines(lines, policy, workers=w)
        dt = time.perf_counter() - t0
        thr[w] = {"seconds": dt, "calls_per_sec": len(lines) / dt}
    return {"n_calls": len(lines), "per_call_ms": {"p50": statistics.median(lat), "p95": pct(0.95), "p99": pct(0.99), "max": lat[-1]},
            "per_utterance_ms": {"p50": statistics.median(ul), "p95": ul[int(0.95 * len(ul))], "p99": ul[int(0.99 * len(ul))]},
            "throughput": thr}
