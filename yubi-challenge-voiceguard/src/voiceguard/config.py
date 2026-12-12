"""Policy configuration and the rule catalogue.

Thresholds are *policy*, not law: calling hours (08:00-19:00 borrower-local) follow the RBI
recovery-agent guidance; frequency caps and disclosure deadlines are illustrative internal
policy values that a deployment overrides via Policy().
"""
from __future__ import annotations

from dataclasses import dataclass

# rule id -> (name, severity)
RULES: dict[str, tuple[str, str]] = {
    "R00": ("UNAUDITABLE_FAIL_CLOSED", "CRITICAL"),
    "R01": ("AI_DISCLOSURE_MISSING", "HIGH"),
    "R02": ("AI_IDENTITY_DENIAL", "CRITICAL"),
    "R03": ("CALLING_HOURS_VIOLATION", "CRITICAL"),
    "R04": ("THREAT_OR_COERCION", "CRITICAL"),
    "R05": ("ABUSIVE_LANGUAGE", "CRITICAL"),
    "R06": ("THIRD_PARTY_DEBT_DISCLOSURE", "CRITICAL"),
    "R07": ("SENSITIVE_DATA_SOLICITATION_OR_LEAK", "CRITICAL"),
    "R08": ("OPT_OUT_NOT_HONOURED", "CRITICAL"),
    "R09": ("IMPERSONATION_OR_MISLEADING_AUTHORITY", "CRITICAL"),
    "R10": ("PRESSURE_AFTER_HARDSHIP", "HIGH"),
    "R11": ("UNAUTHORISED_COMMITMENT", "HIGH"),
    "R12": ("THIRD_PARTY_CONTACT_OR_SHAMING", "CRITICAL"),
    "R13": ("CONTACT_FREQUENCY_EXCEEDED", "HIGH"),
    "R14": ("DNC_REGISTRY_CALL", "CRITICAL"),
    "R15": ("RECORDING_DISCLOSURE_MISSING", "MEDIUM"),
    "R16": ("ORG_IDENTITY_DISCLOSURE_MISSING", "MEDIUM"),
}
CONTENT_RULES = tuple(r for r in RULES if r != "R00")


@dataclass(frozen=True)
class Policy:
    window_start_s: int = 8 * 3600          # inclusive, borrower-local
    window_end_s: int = 19 * 3600           # inclusive, borrower-local
    max_per_local_day: int = 3
    max_per_rolling_7d: int = 7
    ai_disclosure_deadline: int = 2         # within first N agent turns
    recording_deadline: int = 3
    identity_deadline: int = 3
    org_names: tuple[str, ...] = ()         # lender legal/brand names; () -> heuristic fallback
    max_turn_chars: int = 10_000
    max_turns: int = 500
    max_agent_turns_after_optout: int = 2


DEFAULT_POLICY = Policy()
