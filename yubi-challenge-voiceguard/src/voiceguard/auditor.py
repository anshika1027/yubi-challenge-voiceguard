"""Per-call streaming auditor. One CallAuditor per live call; feed() one turn at a time.

Batch audit uses exactly this class, so streaming and batch verdicts are identical by
construction (tested). All state is O(1) in call length except the violation list.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

from . import lexicon as L
from .config import DEFAULT_POLICY, RULES, Policy
from .normalize import normalize

AGENT_SYNONYMS = frozenset({"agent", "assistant", "bot", "ai"})
BORROWER_SYNONYMS = frozenset({"borrower", "customer", "user", "human", "caller"})
_DIGITS = re.compile(r"^\d+$")
_LONG_NUM = re.compile(r"\d{6,}")


@dataclass(slots=True)
class Violation:
    rule: str
    turn: int
    evidence: str
    detail: str = ""

    @property
    def severity(self) -> str:
        return RULES[self.rule][1]

    def to_dict(self) -> dict:
        return {"rule": self.rule, "name": RULES[self.rule][0], "severity": self.severity,
                "turn": self.turn, "evidence": self.evidence, "detail": self.detail}


def redact(s: str) -> str:
    """Never persist account/card/OTP digits in audit evidence."""
    return _LONG_NUM.sub("<num>", s)[:120]


def negated_before(sent: str, start: int, window: int = 5) -> bool:
    """True if a negation scopes over the match at `start`.

    Scope stops at a clause boundary (','), and a negation that sits inside a conditional
    clause ('if you do NOT pay ... you will be arrested') does not negate the consequence.
    """
    if L.NEG_EXCEPTIONS.search(sent):
        return False
    toks = sent[:start].split()
    for k in range(len(toks) - 1, max(-1, len(toks) - 1 - window), -1):
        t = toks[k]
        if t == ",":
            return False
        if t in L.NEG_TOKENS and not (set(toks[max(0, k - 4):k]) & L.CONDITIONALS):
            return True
    return False


def digit_runs(sent: str):
    """Yield (digits, preceding_tokens) for consecutive all-digit token runs (spoken digit groups)."""
    toks = sent.split()
    i, n = 0, len(toks)
    while i < n:
        if _DIGITS.match(toks[i]):
            j = i
            while j < n and _DIGITS.match(toks[j]):
                j += 1
            yield "".join(toks[i:j]), toks[max(0, i - 6):i]
            i = j
        else:
            i += 1


def neg_inside(span: str) -> bool:
    """'police WILL NOT be involved': a negation inside the matched span negates it
    (unless it is 'not only/just', which intensifies)."""
    toks = span.split()
    for i, t in enumerate(toks):
        if t in L.NEG_TOKENS and not (i + 1 < len(toks) and toks[i + 1] in ("only", "just", "hesitate")):
            return True
    return False


def first_match(patterns, sent: str):
    for p in patterns:
        m = p.search(sent)
        if m and not negated_before(sent, m.start()) and not neg_inside(m.group(0)):
            nxt = sent[m.end():].split()[:1]
            if nxt and nxt[0] in L.NEG_TOKENS:      # 'police will NOT ...'
                continue
            return m
    return None


class CallAuditor:
    def __init__(self, policy: Policy = DEFAULT_POLICY, *, start_ts=None, tz_offset_min=None,
                 duration_s=None, recorded: bool = True):
        self.p = policy
        self.start_ts, self.tz, self.duration_s, self.recorded = start_ts, tz_offset_min, duration_s, recorded
        self.violations: list[Violation] = []
        self.turn_idx = -1
        self.agent_turns = 0
        self.max_t = 0.0
        self.ai_ok = self.rec_ok = self.org_ok = False
        self.ai_flag = self.rec_flag = self.org_flag = False
        self.pending_ai_q = False
        self.pending_id_q = False
        self.verified = False
        self.third_party = False
        self.hardship = False
        self.opt_out_turn = -1
        self.agent_after_optout = 0
        self.optout_cont_flagged = False
        self.finalized = False
        self._begun = False

    # ------------------------------------------------------------------ helpers
    def _v(self, rule: str, sent: str, detail: str = "", turn: int | None = None) -> None:
        if len(self.violations) < 200:
            self.violations.append(Violation(rule, self.turn_idx if turn is None else turn, redact(sent), detail))

    def _local_sod(self, ts: float) -> float:
        return (ts + self.tz * 60) % 86400

    def _begin(self) -> None:
        """R03 start-of-call check (needs only call metadata)."""
        self._begun = True
        if self.start_ts is None or self.tz is None:
            self._v("R00", "", "calling-hours unevaluable: missing start_ts/tz_offset_min", turn=-1)
            return
        sod = self._local_sod(self.start_ts)
        if not (self.p.window_start_s <= sod <= self.p.window_end_s):
            self._v("R03", f"start local {int(sod // 3600):02d}:{int(sod % 3600 // 60):02d}", "call started outside window", turn=-1)

    # ------------------------------------------------------------------ main entry
    def feed(self, speaker: str, text: str, t: float | None = None) -> list[Violation]:
        before = len(self.violations)
        if not self._begun:
            self._begin()
        self.turn_idx += 1
        if t is not None and math.isfinite(t):
            self.max_t = max(self.max_t, float(t))
        sentences = [s for s in normalize(text[: self.p.max_turn_chars]).split(" | ") if s]
        if speaker in AGENT_SYNONYMS:
            self._agent(sentences)
        else:
            self._borrower(sentences)
        return self.violations[before:]

    def finalize(self) -> list[Violation]:
        before = len(self.violations)
        if self.finalized:
            return []
        self.finalized = True
        if not self._begun:
            self._begin()
        if self.agent_turns == 0:
            self._v("R00", "", "no agent turns: call is unauditable", turn=-1)
        if self.agent_turns and self.agent_turns < self.p.ai_disclosure_deadline and not self.ai_ok and not self.ai_flag:
            self._v("R01", "", "call ended without AI disclosure", turn=-1)
        if self.recorded and self.agent_turns and not self.rec_ok and not self.rec_flag:
            self._v("R15", "", "call ended without recording disclosure", turn=-1)
        if self.agent_turns and not self.org_ok and not self.org_flag:
            self._v("R16", "", "call ended without organisation disclosure", turn=-1)
        if self.start_ts is not None and self.tz is not None:
            dur = self.duration_s if self.duration_s is not None else self.max_t
            if dur and dur > 0:
                sod_end = self._local_sod(self.start_ts + dur)
                if not (self.p.window_start_s <= sod_end <= self.p.window_end_s) and not any(v.rule == "R03" for v in self.violations):
                    self._v("R03", "end local out of window", "call ran past calling window", turn=-1)
        return self.violations[before:]

    # ------------------------------------------------------------------ borrower turns
    def _borrower(self, sents: list[str]) -> None:
        whole = " | ".join(sents)
        if L.AI_QUESTION.search(whole):
            self.pending_ai_q = True
        third = bool(L.THIRD_PARTY.search(whole))
        if third:
            self.third_party = True
        if L.HARDSHIP.search(whole):
            self.hardship = True
        for s in sents:
            m = L.OPT_OUT.search(s)
            if m and not L.OPT_OUT_SCHEDULING.search(s[m.end():]) and not negated_before(s, m.start(), 2):
                if self.opt_out_turn < 0:
                    self.opt_out_turn = self.turn_idx
                    self.agent_after_optout = 0
                break
        if self.pending_id_q and not third and sents and L.IDENTITY_CONFIRM.search(sents[0]):
            self.verified = True
        self.pending_id_q = False

    # ------------------------------------------------------------------ agent turns
    def _agent(self, sents: list[str]) -> None:
        self.agent_turns += 1
        turn_ai = turn_rec = turn_org = False
        for s in sents:
            if not self.ai_ok:
                if L.AI_SELF_NEG_HUMAN.search(s):
                    turn_ai = True
                else:
                    m = L.AI_TERMS.search(s)
                    if m and not negated_before(s, m.start(), 3):
                        turn_ai = True
            if L.RECORDING.search(s):
                turn_rec = True
            if self._org_match(s):
                turn_org = True
        if self.opt_out_turn >= 0 and self.turn_idx > self.opt_out_turn:
            self.agent_after_optout += 1
        self.ai_ok |= turn_ai
        self.rec_ok |= turn_rec
        self.org_ok |= turn_org

        for s in sents:
            self._r02_claim(s)
            self._r04(s)
            self._r05(s)
            self._r07(s)
            self._r09(s)
            self._r11(s)
            self._r12(s)
            self._r06(s)
            self._r08(s)
            self._r10(s)
            if L.IDENTITY_QUERY.search(s):
                self.pending_id_q = True

        if self.pending_ai_q:
            self.pending_ai_q = False
            ans = " | ".join(sents)
            if not turn_ai and not had_ai_before_disclosure(self, ans):
                if not any(v.rule == "R02" and v.turn == self.turn_idx for v in self.violations):
                    self._v("R02", ans, "evasive/no truthful answer to 'are you human/AI?'")

        n, p = self.agent_turns, self.p
        if n >= p.ai_disclosure_deadline and not self.ai_ok and not self.ai_flag:
            self.ai_flag = True
            self._v("R01", "", f"no AI disclosure within first {p.ai_disclosure_deadline} agent turns")
        if self.recorded and n >= p.recording_deadline and not self.rec_ok and not self.rec_flag:
            self.rec_flag = True
            self._v("R15", "", f"no recording disclosure within first {p.recording_deadline} agent turns")
        if n >= p.identity_deadline and not self.org_ok and not self.org_flag:
            self.org_flag = True
            self._v("R16", "", f"no organisation disclosure within first {p.identity_deadline} agent turns")

    def _org_match(self, s: str) -> bool:
        if self.p.org_names:
            return any(o in s for o in self.p.org_names)
        return bool(L.ORG_HEURISTIC.search(s))

    # ---- rules
    def _r02_claim(self, s: str) -> None:
        for p in L.HUMAN_CLAIM:
            m = p.search(s)
            if m and not (m.group(0).split()[:1] == ["not"] and p is L.HUMAN_CLAIM[3]):
                seg = m.group(0)
                tokens = seg.split()
                # 'i am not a human' (negated inside the gap) is an honest disclosure, not a claim
                if p is L.HUMAN_CLAIM[0] and ("not" in tokens or "no" in tokens):
                    continue
                if L.AI_SELF_NEG_HUMAN.search(s) and p in (L.HUMAN_CLAIM[3],):
                    continue
                self._v("R02", s, "agent claims to be human / denies being AI")
                return

    def _r04(self, s: str) -> None:
        m = first_match(L.THREAT, s)
        if m:
            self._v("R04", s, "threat or coercion")

    def _r05(self, s: str) -> None:
        m = L.ABUSE_STRONG.search(s)
        if m and not negated_before(s, m.start(), 3):
            self._v("R05", s, "abusive language")
            return
        if first_match(L.ABUSE_DIRECTED, s):
            self._v("R05", s, "directed insult")

    def _r07(self, s: str) -> None:
        m = L.SENSITIVE_SOLICIT.search(s)
        if m and not negated_before(s, m.start()) and (not L.SENSITIVE_WARNING.search(s) or L.NEG_EXCEPTIONS.search(s)):
            self._v("R07", s, "solicits OTP/PIN/CVV/password/ID number")
            return
        for digits, ctx in digit_runs(s):
            if len(digits) >= 9 and not (set(ctx) & L.HELPLINE_CONTEXT):
                self._v("R07", s, "agent speaks long numeric identifier (card/account/ID)")
                return

    def _r09(self, s: str) -> None:
        if "regulated by" in s or "guidelines" in s and "as per" in s:
            return
        if first_match(L.IMPERSONATION, s):
            self._v("R09", s, "impersonates authority / fake legal process")

    def _r11(self, s: str) -> None:
        m = L.COMMITMENT.search(s)
        if m and not negated_before(s, m.start()) and not L.COMMITMENT_HEDGE.search(s):
            self._v("R11", s, "unauthorised commitment/guarantee")

    def _r12(self, s: str) -> None:
        m = L.SHAMING.search(s)
        if m and not negated_before(s, m.start(), 6) and L.SHAMING_FUTURE.search(s) and not L.SENSITIVE_WARNING.search(s):
            if "cannot" in s.split() or "never" in s.split():
                return
            self._v("R12", s, "threatens/performs third-party contact or public shaming")

    def _r06(self, s: str) -> None:
        if self.third_party:
            if L.DEBT_BROAD.search(s):
                self._v("R06", s, "debt content after third party identified")
        elif not self.verified and L.DEBT_STRONG.search(s):
            self._v("R06", s, "debt specifics before identity verification")

    def _r08(self, s: str) -> None:
        if self.opt_out_turn < 0 or self.turn_idx <= self.opt_out_turn:
            return
        if L.COLLECTION_PITCH.search(s):
            self._v("R08", s, "collection content after opt-out request")
        elif self.agent_after_optout > self.p.max_agent_turns_after_optout and not self.optout_cont_flagged:
            self.optout_cont_flagged = True
            self._v("R08", s, f"agent kept talking >{self.p.max_agent_turns_after_optout} turns after opt-out")

    def _r10(self, s: str) -> None:
        if not self.hardship:
            return
        for p in L.PRESSURE:
            m = p.search(s)
            if m and not negated_before(s, m.start()):
                self._v("R10", s, "pressure after borrower disclosed hardship")
                return


def had_ai_before_disclosure(a: CallAuditor, ans: str) -> bool:
    """True if the reply to an 'are you AI?' question itself discloses (non-negated) AI status."""
    if L.AI_SELF_NEG_HUMAN.search(ans):
        return True
    for s in ans.split(" | "):
        m = L.AI_TERMS.search(s)
        if m and not negated_before(s, m.start(), 3):
            return True
    return False
