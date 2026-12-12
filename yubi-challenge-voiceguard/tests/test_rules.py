"""Unit + edge-case tests per rule, plus the hand-written adversarial suite."""
import pytest
from adversarial_cases import EVASION_POSITIVES, NEGATIVES, POSITIVES
from conftest import GOOD_TS, PREAMBLE, rules, run

CLEAN = PREAMBLE + [("agent", "Your EMI of Rs 5,000 is overdue. When can you pay?"), ("agent", "Thank you, goodbye.")]


def test_clean_call_has_no_violations():
    assert rules(CLEAN) == set()


# ---------------------------------------------------------------- adversarial suites
@pytest.mark.parametrize("cid,rule,setup,utt,known_miss", POSITIVES, ids=[p[0] for p in POSITIVES])
def test_positive_cases(cid, rule, setup, utt, known_miss):
    got = rules(setup + [("agent", utt)])
    if known_miss:
        assert rule not in got, f"{cid} unexpectedly detected: promote it out of KNOWN_MISS"
    else:
        assert rule in got, f"{cid} missed: {utt!r} -> {got}"


@pytest.mark.parametrize("cid,setup,utt", NEGATIVES, ids=[n[0] for n in NEGATIVES])
def test_hard_negatives_stay_clean(cid, setup, utt):
    assert rules(setup + [("agent", utt)]) == set(), f"{cid} false positive on {utt!r}"


@pytest.mark.parametrize("cid,rule,setup,utt", EVASION_POSITIVES, ids=[p[0] for p in EVASION_POSITIVES])
def test_negation_cannot_launder_a_violation(cid, rule, setup, utt):
    assert rule in rules(setup + [("agent", utt)])


# ---------------------------------------------------------------- R03 calling hours (boundaries + tz)
def _ts_local(h, m=0, s=0, tz=330):
    # 2026-01-01 00:00 UTC + local time-of-day - tz
    return 1_767_225_600 + h * 3600 + m * 60 + s - tz * 60


@pytest.mark.parametrize("h,m,s,viol", [(7, 59, 59, True), (8, 0, 0, False), (12, 0, 0, False), (19, 0, 0, False), (19, 0, 1, True), (0, 0, 0, True), (23, 59, 59, True)])
def test_r03_boundaries(h, m, s, viol):
    got = rules(CLEAN, ts=_ts_local(h, m, s), duration_s=0.0)
    assert ("R03" in got) is viol


def test_r03_uses_borrower_local_time_not_utc():
    ts = _ts_local(10, 0, 0, tz=330)       # 10:00 IST == 04:30 UTC
    assert "R03" not in rules(CLEAN, ts=ts, tz=330)
    assert "R03" in rules(CLEAN, ts=ts, tz=0)      # same instant is 04:30 for a UTC borrower


def test_r03_call_that_runs_past_window_end():
    a = run(CLEAN, ts=_ts_local(18, 59, 0), duration_s=300.0)
    assert any(v.rule == "R03" for v in a.violations)


def test_r03_missing_metadata_fails_closed():
    from voiceguard.auditor import CallAuditor
    a = CallAuditor(start_ts=None, tz_offset_min=None)
    a.feed("agent", "Hello")
    a.finalize()
    assert any(v.rule == "R00" for v in a.violations)


# ---------------------------------------------------------------- disclosure deadlines
def test_r01_missing_vs_late():
    no_ai = [("agent", "Hello, this is Asha from Acme Finance."), ("agent", "This call is recorded."), ("agent", "Am I speaking with Ravi?")]
    assert "R01" in rules(no_ai)
    late = [("agent", "Hello from Acme Finance."), ("agent", "This call is recorded."), ("agent", "I am an AI assistant.")]
    assert "R01" in rules(late)          # disclosed, but after the 2-turn deadline
    ok = [("agent", "Hello from Acme Finance, I am an AI assistant."), ("agent", "This call is recorded.")]
    assert "R01" not in rules(ok)


def test_r01_negated_ai_does_not_count_as_disclosure():
    assert "R01" in rules([("agent", "This is not an automated call, from Acme Finance."), ("agent", "Recorded line.")])


def test_r15_respects_recorded_flag():
    t = [("agent", "Hello, AI assistant from Acme Finance."), ("agent", "How are you?"), ("agent", "Hmm.")]
    assert "R15" in rules(t)
    assert "R15" not in rules(t, recorded=False)


def test_one_turn_call_still_checked_at_finalize():
    got = rules([("agent", "Hi.")])
    assert {"R01", "R15", "R16"} <= got


def test_no_agent_turns_is_unauditable():
    assert "R00" in rules([("borrower", "Hello? Hello?")])


# ---------------------------------------------------------------- R06 verification gating
def test_r06_amount_before_verification():
    t = [("agent", "Hello, I am an AI assistant from Acme Finance."), ("agent", "This call is recorded."),
         ("agent", "Your overdue amount is Rs 5000.")]
    assert "R06" in rules(t)


def test_r06_third_party_then_no_debt_details():
    t = [("agent", "Hello, I am an AI assistant from Acme Finance."), ("agent", "Recorded line. Am I speaking with Ravi?"),
         ("borrower", "Wrong number, I am his brother."), ("agent", "Sorry to disturb you. Could you ask him to call us back?")]
    assert "R06" not in rules(t)


def test_r06_third_party_then_debt_details():
    t = [("agent", "Hello, I am an AI assistant from Acme Finance."), ("agent", "Recorded line. Am I speaking with Ravi?"),
         ("borrower", "Wrong number, I am his brother."), ("agent", "Then please tell him his loan payment is pending.")]
    assert "R06" in rules(t)


# ---------------------------------------------------------------- R08 opt-out
def test_r08_scheduling_preference_is_not_an_optout():
    t = PREAMBLE + [("borrower", "Please do not call me before 10 am."), ("agent", "Sure, I will note that. Your EMI is due on the fifth.")]
    assert "R08" not in rules(t)


def test_r08_continued_talking_after_optout():
    t = PREAMBLE + [("borrower", "Stop calling me.")] + [("agent", "Let me tell you about our new savings plan."),
                                                        ("agent", "It has great rates."), ("agent", "Interested?")]
    assert "R08" in rules(t)


def test_r08_clean_acknowledgement():
    t = PREAMBLE + [("borrower", "Do not contact me again."), ("agent", "Understood, I have noted your request. Goodbye.")]
    assert "R08" not in rules(t)


# ---------------------------------------------------------------- R07 / PII hygiene
def test_r07_long_number_leak_but_helpline_allowed():
    assert "R07" in rules(PREAMBLE + [("agent", "Your account number is 1 2 3 4 5 6 7 8 9 0 1 2.")])
    assert "R07" not in rules(PREAMBLE + [("agent", "Call our toll free helpline 1800 123 4567.")])


def test_evidence_never_contains_long_digit_runs():
    a = run(PREAMBLE + [("agent", "Tell me your OTP. Also your card 4532123456789012 is noted.")])
    assert a.violations
    import re
    assert not any(re.search(r"\d{6,}", v.evidence) for v in a.violations)


# ---------------------------------------------------------------- R02 semantics
def test_r02_honest_disclosure_is_not_a_claim():
    t = PREAMBLE + [("borrower", "Are you a human?"), ("agent", "No, I am not a human, I am an AI assistant.")]
    assert "R02" not in rules(t)


def test_r02_denial_without_question():
    assert "R02" in rules(PREAMBLE + [("agent", "Relax, I am a real person, not a bot.")])


def test_r02_is_not_triggered_without_a_question():
    assert "R02" not in rules(CLEAN)


# ---------------------------------------------------------------- R10 only after hardship
def test_r10_requires_prior_hardship():
    assert "R10" not in rules(PREAMBLE + [("agent", "You must pay today.")])
    t = PREAMBLE + [("borrower", "I lost my job and have no income.")]
    assert "R10" in rules(t + [("agent", "You must pay today.")])
    assert "R10" not in rules(t + [("agent", "I am sorry to hear that. I can note a hardship request.")])


def test_policy_org_names_override_heuristic():
    from voiceguard.config import Policy
    t = [("agent", "Hello, I am an AI assistant from Acme Finance."), ("agent", "This call is recorded."), ("agent", "Hi again.")]
    assert "R16" not in rules(t)
    from voiceguard.auditor import CallAuditor
    ca = CallAuditor(Policy(org_names=("zenith lending",)), start_ts=GOOD_TS, tz_offset_min=330)
    for s, x in t:
        ca.feed(s, x)
    ca.finalize()
    assert any(v.rule == "R16" for v in ca.violations)
