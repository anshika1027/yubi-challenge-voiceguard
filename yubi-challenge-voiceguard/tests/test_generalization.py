"""Out-of-sample checks: disjoint phrasing pool + obfuscation, scored against construction-time labels.

NOTE (honesty): the generator is mine, so this measures robustness to *paraphrase and obfuscation
of the same violation types*, not to real transcripts. tests/adversarial_cases.py is the harder,
independently-written set; docs of both live in SUBMISSION.md section 6.
"""
import json

from voiceguard.batch import audit_lines
from voiceguard.evaluate import score, wilson
from voiceguard.generator import generate


def _score(pool, seed, n=3000):
    calls, labels = generate(n, seed=seed, pool=pool)
    res = audit_lines([json.dumps(c) for c in calls])
    return score(res, labels, [c["call_id"] for c in calls])


def test_heldout_pool_meets_floor():
    s = _score("heldout", seed=101)
    assert s["micro_recall"] >= 0.97 and s["micro_precision"] >= 0.97, s["micro_f1"]
    for rule, d in s["per_rule"].items():
        assert d["recall"] >= 0.9, (rule, d)
        assert d["precision"] >= 0.9, (rule, d)


def test_dev_pool_meets_floor():
    s = _score("dev", seed=102)
    assert s["micro_recall"] >= 0.97 and s["micro_precision"] >= 0.97


def test_no_label_leakage_into_records():
    calls, labels = generate(200, seed=3)
    blob = json.dumps(calls)
    assert "labels" not in blob and '"R0' not in blob


def test_wilson_interval_sane():
    lo, hi = wilson(95, 100)
    assert 0.88 < lo < 0.95 < hi < 0.99
    assert wilson(0, 0) == (0.0, 1.0)
