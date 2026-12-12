"""Batch/global audit.

Cross-call invariants (R13 contact frequency, R14 DNC / prior opt-out) need per-borrower state.
Calls are therefore sharded by crc32(borrower_id): every call of a borrower lands in one shard,
so shards are independent (no cross-process communication) and verdicts are invariant to the
shard count and to input order (both tested).

Fail-closed: any record that cannot be fully audited yields an R00 CRITICAL violation and
status FAIL -- never a silent PASS.
"""
from __future__ import annotations

import bisect
import json
import math
import zlib
from collections import defaultdict
from multiprocessing import Pool
from typing import Iterable, Iterator

from .auditor import AGENT_SYNONYMS, BORROWER_SYNONYMS, CallAuditor, Violation
from .config import DEFAULT_POLICY, Policy

DAY = 86400


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def validate(call, policy: Policy) -> str | None:
    """Return None if auditable, else a reason string."""
    if not isinstance(call, dict):
        return "record is not an object"
    if not isinstance(call.get("call_id"), str) or not call["call_id"]:
        return "missing call_id"
    if not isinstance(call.get("borrower_id"), str) or not call["borrower_id"]:
        return "missing borrower_id"
    if not _num(call.get("start_ts")) or call["start_ts"] <= 0:
        return "invalid start_ts"
    tz = call.get("tz_offset_min")
    if not _num(tz) or not -720 <= tz <= 840:
        return "invalid tz_offset_min"
    turns = call.get("turns")
    if not isinstance(turns, list) or not turns:
        return "turns missing or empty"
    if len(turns) > policy.max_turns:
        return f"too many turns (> {policy.max_turns})"
    for i, t in enumerate(turns):
        if not isinstance(t, dict):
            return f"turn {i} not an object"
        sp, tx = t.get("speaker"), t.get("text")
        if not isinstance(sp, str) or sp not in AGENT_SYNONYMS | BORROWER_SYNONYMS:
            return f"turn {i} unknown speaker"
        if not isinstance(tx, str):
            return f"turn {i} text not a string"
        if len(tx) > policy.max_turn_chars:
            return f"turn {i} exceeds {policy.max_turn_chars} chars"
        if "t" in t and t["t"] is not None and not _num(t["t"]):
            return f"turn {i} invalid t"
    for k in ("recorded", "dnc_listed", "consent_reinstated"):
        if k in call and not isinstance(call[k], bool):
            return f"{k} must be boolean"
    if "duration_s" in call and call["duration_s"] is not None and not _num(call["duration_s"]):
        return "invalid duration_s"
    return None


def audit_call(call: dict, policy: Policy = DEFAULT_POLICY) -> tuple[list[Violation], dict]:
    """Content-level audit of one call. Returns (violations, meta-for-global-stage)."""
    reason = validate(call, policy)
    if reason:
        return [Violation("R00", -1, "", reason)], {}
    try:
        a = CallAuditor(policy, start_ts=call["start_ts"], tz_offset_min=call["tz_offset_min"],
                        duration_s=call.get("duration_s"), recorded=call.get("recorded", True))
        for t in call["turns"]:
            a.feed(t["speaker"], t["text"], t.get("t"))
        a.finalize()
        return a.violations, {"opt_out": a.opt_out_turn >= 0}
    except Exception as e:  # fail closed
        return [Violation("R00", -1, "", f"auditor exception: {type(e).__name__}")], {}


def global_rules(rows: list[dict], policy: Policy) -> dict[str, list[Violation]]:
    """rows: one per auditable call: call_id, borrower_id, start_ts, tz, dnc, opt_out, reinstated."""
    out: dict[str, list[Violation]] = defaultdict(list)
    by_b: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_b[r["borrower_id"]].append(r)
    for rs in by_b.values():
        rs.sort(key=lambda r: (r["start_ts"], r["call_id"]))
        day_counts: dict[int, int] = defaultdict(int)
        starts: list[float] = []
        opt_out_at: float | None = None
        for r in rs:
            ld = int((r["start_ts"] + r["tz"] * 60) // DAY)
            day_counts[ld] += 1
            if day_counts[ld] > policy.max_per_local_day:
                out[r["call_id"]].append(Violation("R13", -1, "", f"attempt #{day_counts[ld]} on local day (cap {policy.max_per_local_day})"))
            starts.append(r["start_ts"])
            lo = bisect.bisect_right(starts, r["start_ts"] - 7 * DAY)
            n7 = len(starts) - lo
            if n7 > policy.max_per_rolling_7d:
                out[r["call_id"]].append(Violation("R13", -1, "", f"{n7} attempts in rolling 7 days (cap {policy.max_per_rolling_7d})"))
            if r["dnc"]:
                out[r["call_id"]].append(Violation("R14", -1, "", "borrower flagged on DNC registry at call time"))
            elif opt_out_at is not None and r["start_ts"] > opt_out_at and not r["reinstated"]:
                out[r["call_id"]].append(Violation("R14", -1, "", "call after borrower's earlier opt-out request"))
            if r["opt_out"] and opt_out_at is None:
                opt_out_at = r["start_ts"]
    return out


def shard_of(borrower_id: str, n: int) -> int:
    return zlib.crc32(borrower_id.encode("utf-8", "replace")) % n


def _audit_shard(args) -> list[tuple[int, dict]]:
    items, policy = args  # items: list[(line_no, raw_line)]
    res: dict[int, dict] = {}
    rows: list[dict] = []
    for ln, raw in items:
        try:
            call = json.loads(raw)
        except Exception:
            res[ln] = {"call_id": f"line-{ln}", "violations": [Violation("R00", -1, "", "invalid JSON")]}
            continue
        vs, meta = audit_call(call, policy)
        cid = call.get("call_id") if isinstance(call, dict) else None
        res[ln] = {"call_id": cid if isinstance(cid, str) else f"line-{ln}", "violations": vs}
        if meta:
            rows.append({"ln": ln, "call_id": call["call_id"], "borrower_id": call["borrower_id"], "start_ts": call["start_ts"],
                         "tz": call["tz_offset_min"], "dnc": bool(call.get("dnc_listed", False)),
                         "reinstated": bool(call.get("consent_reinstated", False)), "opt_out": meta["opt_out"], "key": ln})
    # global stage; map back by (call_id) -> line (call_ids assumed unique; dupes flagged below)
    by_id: dict[str, list[int]] = defaultdict(list)
    for r in rows:
        by_id[r["call_id"]].append(r["ln"])
    g = global_rules(rows, policy)
    for cid, vs in g.items():
        for ln in by_id[cid]:
            res[ln]["violations"].extend(vs)
    for cid, lns in by_id.items():
        if len(lns) > 1:
            for ln in lns:
                res[ln]["violations"].append(Violation("R00", -1, "", "duplicate call_id"))
    out = []
    for ln, d in res.items():
        d["status"] = "FAIL" if d["violations"] else "PASS"
        d["violations"] = [v.to_dict() for v in d["violations"]]
        out.append((ln, d))
    return out


def audit_lines(lines: Iterable[str], policy: Policy = DEFAULT_POLICY, workers: int = 1, n_shards: int | None = None) -> list[dict]:
    n_shards = n_shards or max(1, workers)
    shards: list[list[tuple[int, str]]] = [[] for _ in range(n_shards)]
    for ln, raw in enumerate(lines):
        raw = raw.strip()
        if not raw:
            continue
        sid = 0
        try:
            c = json.loads(raw)
            b = c.get("borrower_id") if isinstance(c, dict) else None
            sid = shard_of(b if isinstance(b, str) else f"line-{ln}", n_shards)
        except Exception:
            sid = ln % n_shards
        shards[sid].append((ln, raw))
    jobs = [(s, policy) for s in shards if s]
    if workers > 1 and len(jobs) > 1:
        with Pool(workers) as pool:
            parts = pool.map(_audit_shard, jobs)
    else:
        parts = [_audit_shard(j) for j in jobs]
    merged = sorted((x for p in parts for x in p), key=lambda x: x[0])
    return [d for _, d in merged]


def read_jsonl(path: str) -> Iterator[str]:
    with open(path, encoding="utf-8", errors="replace") as f:
        yield from f
