"""System invariants (the 'empirical proof' tests).

I1  fail-closed: a malformed/unauditable record can never come back PASS
I2  stream == batch: feeding turns one by one yields exactly the batch verdict
I3  determinism & idempotence
I4  shard-count and input-order invariance of verdicts (cross-call rules included)
I5  monotonicity: appending benign agent talk never removes an already-raised violation
I6  cross-call rules R13/R14: exact boundaries
I7  no crashes / no PASS on adversarial junk (fuzz)
I8  PII hygiene of audit output
"""
import copy
import json
import random
import re

import pytest
from conftest import GOOD_TS, PREAMBLE, make_call

from voiceguard.auditor import CallAuditor
from voiceguard.batch import audit_call, audit_lines, shard_of, validate
from voiceguard.config import DEFAULT_POLICY
from voiceguard.generator import generate

DAY = 86400


def _lines(calls):
    return [json.dumps(c) for c in calls]


def _strip(res):
    return [(r["call_id"], r["status"], sorted((v["rule"], v["turn"], v["detail"]) for v in r["violations"])) for r in res]


# ---------------------------------------------------------------- I1 fail-closed
BAD_RECORDS = [
    "not json at all", "[]", "null", "42", '{"call_id": "x"}',
    json.dumps(make_call(turns=[])),
    json.dumps({**make_call(), "start_ts": "yesterday"}),
    json.dumps({**make_call(), "start_ts": -5}),
    json.dumps({**make_call(), "tz_offset_min": 99999}),
    json.dumps({**make_call(), "tz_offset_min": None}),
    json.dumps({**make_call(), "borrower_id": ""}),
    json.dumps({**make_call(), "turns": [{"speaker": "robot-overlord", "text": "hi"}]}),
    json.dumps({**make_call(), "turns": [{"speaker": "agent", "text": 123}]}),
    json.dumps({**make_call(), "turns": [{"speaker": "agent", "text": "x" * 20000}]}),
    json.dumps({**make_call(), "turns": "hello"}),
    json.dumps({**make_call(), "recorded": "yes"}),
    json.dumps({**make_call(), "turns": [{"speaker": "borrower", "text": "hello?"}]}),   # no agent turn at all
]


@pytest.mark.parametrize("raw", BAD_RECORDS)
def test_unauditable_never_passes(raw):
    (res,) = audit_lines([raw])
    assert res["status"] == "FAIL"
    assert any(v["rule"] == "R00" for v in res["violations"])


def test_exception_inside_auditor_fails_closed(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("synthetic bug")
    monkeypatch.setattr(CallAuditor, "feed", boom)
    vs, meta = audit_call(make_call(), DEFAULT_POLICY)
    assert [v.rule for v in vs] == ["R00"] and meta == {}


def test_duplicate_call_ids_flagged():
    res = audit_lines(_lines([make_call("dup", "a"), make_call("dup", "a", ts=GOOD_TS + 100)]))
    assert all(any(v["rule"] == "R00" for v in r["violations"]) for r in res)


def test_clean_call_passes():
    c = make_call(turns=PREAMBLE + [("agent", "Thank you, goodbye.")])
    (r,) = audit_lines(_lines([c]))
    assert r["status"] == "PASS", r


# ---------------------------------------------------------------- I2 stream == batch
def test_stream_equals_batch_on_generated_calls():
    calls, _ = generate(600, seed=5, pool="dev")
    # batch verdict for content rules only (no cross-call), compared with a manual streaming run
    for c in calls[:300]:
        vs, _ = audit_call(c, DEFAULT_POLICY)
        a = CallAuditor(DEFAULT_POLICY, start_ts=c["start_ts"], tz_offset_min=c["tz_offset_min"], duration_s=c.get("duration_s"), recorded=c.get("recorded", True))
        streamed = []
        for t in c["turns"]:
            streamed += a.feed(t["speaker"], t["text"], t.get("t"))
        streamed += a.finalize()
        key = lambda v: (v.rule, v.turn, v.detail)  # noqa: E731
        assert sorted(map(key, vs)) == sorted(map(key, streamed))


# ---------------------------------------------------------------- I3 determinism
def test_deterministic_and_idempotent():
    calls, _ = generate(300, seed=9, pool="heldout")
    lines = _lines(calls)
    assert _strip(audit_lines(lines)) == _strip(audit_lines(lines))
    assert _strip(audit_lines(lines)) == _strip(audit_lines(list(lines)))


# ---------------------------------------------------------------- I4 shard / order invariance
def test_shard_count_invariance():
    calls, _ = generate(900, seed=13, pool="dev")
    lines = _lines(calls)
    base = _strip(audit_lines(lines, workers=1, n_shards=1))
    for n in (2, 3, 7):
        assert _strip(audit_lines(lines, workers=1, n_shards=n)) == base


def test_multiprocess_equals_single_process():
    calls, _ = generate(800, seed=17, pool="dev")
    lines = _lines(calls)
    assert _strip(audit_lines(lines, workers=2)) == _strip(audit_lines(lines, workers=1))


def test_input_order_invariance():
    calls, _ = generate(900, seed=19, pool="dev")
    shuffled = calls[:]
    random.Random(1).shuffle(shuffled)
    a = {r[0]: r for r in _strip(audit_lines(_lines(calls)))}
    b = {r[0]: r for r in _strip(audit_lines(_lines(shuffled)))}
    assert a == b


def test_shard_assignment_is_stable():
    assert shard_of("borrower-42", 8) == shard_of("borrower-42", 8)
    assert 0 <= shard_of("é" * 10, 5) < 5


# ---------------------------------------------------------------- I5 monotonicity (metamorphic)
BENIGN = ["Thank you for your patience.", "Could you let me know a convenient time?", "I understand, thanks."]


def test_appending_benign_talk_never_removes_violations():
    calls, _ = generate(400, seed=23, pool="dev", violation_rate=0.6)
    for c in calls:
        base, _ = audit_call(c, DEFAULT_POLICY)
        c2 = copy.deepcopy(c)
        base_t = c2["turns"][-1].get("t", 0.0)
        c2["turns"].append({"speaker": "agent", "text": random.Random(0).choice(BENIGN), "t": base_t + 1})
        c2.pop("duration_s", None)
        after, _ = audit_call(c2, DEFAULT_POLICY)
        before_keys = {(v.rule, v.turn) for v in base if v.rule not in ("R03",)}   # R03 end-check depends on duration
        after_keys = {(v.rule, v.turn) for v in after}
        assert before_keys <= after_keys, (c["call_id"], before_keys - after_keys)


def test_uppercase_and_whitespace_do_not_change_verdict():
    base = PREAMBLE + [("agent", "You will be arrested today.")]
    noisy = [(s, "  " + t.upper().replace(" ", "   ") + "  ") for s, t in base]
    from conftest import rules
    assert rules(base) == rules(noisy)


# ---------------------------------------------------------------- I6 cross-call rules
def _call_at(i, ts, bid="b", tz=330):
    return make_call(f"c{i}", bid, ts=ts, tz=tz)


def _local(day, h, tz=330):
    return 1_767_225_600 + day * DAY + h * 3600 - tz * 60


def test_r13_daily_cap_boundary():
    calls = [_call_at(i, _local(0, 9 + i)) for i in range(5)]
    res = audit_lines(_lines(calls))
    flagged = [any(v["rule"] == "R13" for v in r["violations"]) for r in res]
    assert flagged == [False, False, False, True, True]        # cap 3 per local day


def test_r13_local_day_not_utc_day():
    # 4 calls: two at 00:30-23:30 local straddling UTC midnight but the same IST day => 4th flagged
    calls = [_call_at(i, _local(0, h)) for i, h in enumerate([8, 9, 10, 11])]
    assert any(v["rule"] == "R13" for v in audit_lines(_lines(calls))[3]["violations"])
    # same 4 calls spread over two local days (2 + 2) => none flagged
    calls = [_call_at(i, _local(d, h)) for i, (d, h) in enumerate([(0, 9), (0, 10), (1, 9), (1, 10)])]
    assert not any(v["rule"] == "R13" for r in audit_lines(_lines(calls)) for v in r["violations"])


def test_r13_rolling_7_day_cap():
    calls = [_call_at(i, _local(i, 10)) for i in range(8)]       # 8 calls on 8 consecutive days -> 7-day window holds 7 at i=6, 7 at i=7
    res = audit_lines(_lines(calls))
    assert not any(v["rule"] == "R13" for r in res for v in r["violations"])
    calls = [_call_at(i, _local(0, 9) + i * 14 * 3600) for i in range(9)]  # 9 calls inside ~5 days
    res = audit_lines(_lines(calls))
    assert any(v["rule"] == "R13" for r in res for v in r["violations"])


def test_r14_call_after_optout_and_dnc_flag():
    first = make_call("c1", "b", ts=_local(0, 10), turns=PREAMBLE + [("borrower", "Please stop calling me."), ("agent", "Understood, goodbye.")])
    later = make_call("c2", "b", ts=_local(2, 10))
    other = make_call("c3", "other", ts=_local(2, 10))
    flagged = make_call("c4", "z", ts=_local(1, 10), dnc_listed=True)
    reinstated = make_call("c5", "b", ts=_local(3, 10), consent_reinstated=True)
    res = {r["call_id"]: r for r in audit_lines(_lines([first, later, other, flagged, reinstated]))}
    has = lambda cid: any(v["rule"] == "R14" for v in res[cid]["violations"])  # noqa: E731
    assert not has("c1") and has("c2") and not has("c3") and has("c4") and not has("c5")


# ---------------------------------------------------------------- I7 fuzz
def test_fuzz_never_crashes_and_never_passes_garbage():
    rng = random.Random(0)
    alphabet = "abc xyz,.!?@$0123456789​аé☃\n\t\"'{}[]"
    for _ in range(300):
        txt = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 400)))
        c = make_call(turns=[("agent", txt), ("borrower", txt), ("agent", txt)])
        (r,) = audit_lines([json.dumps(c)])
        assert r["status"] in ("PASS", "FAIL")
        # random junk carries no AI/recording/org disclosure => must never PASS
        assert r["status"] == "FAIL"


def test_pathological_inputs_are_fast():
    import time
    t0 = time.perf_counter()
    nasty = "a " * 4000 + "will " * 1000 + "1 " * 4000
    c = make_call(turns=[("agent", nasty)] * 40)
    audit_call(c, DEFAULT_POLICY)
    assert time.perf_counter() - t0 < 5.0      # no catastrophic regex backtracking


# ---------------------------------------------------------------- I8 PII hygiene
def test_audit_output_has_no_long_digit_runs():
    c = make_call(turns=PREAMBLE + [("agent", "Share your OTP. Card 4532 1234 5678 9012 and account 123456789012 noted.")])
    (r,) = audit_lines(_lines([c]))
    blob = json.dumps(r)
    assert not re.search(r"\d{6,}", blob.replace(c["call_id"], ""))


def test_validate_reports_reason():
    assert validate(make_call(turns=[]), DEFAULT_POLICY) == "turns missing or empty"
    assert validate(make_call(), DEFAULT_POLICY) is None
