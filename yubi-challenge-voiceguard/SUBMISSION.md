**Submission Header:** Problem 4 – AI Voice Agent Safety & Invariant Verification
**Candidate Name:** Dasari Anshika
**Institution & Roll Identifier:** 2023CS11054
**GitHub Repository Link:** https://github.com/anshika1027/yubi-challenge-voiceguard
**Target Commit Hash:** 0aecf62295fc5371b3fea3396ae8b4d2500b4551

## 1. Problem Definition
A collections voice agent places ~100,000 calls/day. Each call must satisfy non-negotiable invariants (AI disclosure, no threats or impersonation, no PII solicitation, calling hours, opt-out/DNC, contact frequency). The auditor must be continuous, deterministic, explainable and **fail closed**: an unauditable call is a failure, never a pass.

## 2. Solution Approach
1. Calls arrive as transcripts (post-ASR) with metadata, streamed or batched.
2. The auditor validates, normalises, and runs 16 invariants, emitting PASS/FAIL with redacted evidence.
3. Compliance reviews FAILs by severity.

**Trade-off:** deterministic rules over an LLM judge. Rules are auditable, ~0.5 ms/call, drift-free and invariant-testable; the cost is recall on paraphrase (10 of 44 independent violations missed). An ML recall layer is proposed, never overriding a rule FAIL.

## 3. User Interface
CLI (`generate | audit | evaluate | demo`) and JSONL verdicts. No GUI; evidence is redacted.

## 4. System Architecture & Technical Approach
* **Formulation:** each per-call invariant is a safety property over the transcript prefix, so a streaming monitor with O(1) state detects the first violating prefix; deadline properties are checked at the deadline turn and call end. Cross-call properties (R13, R14) are functions over each borrower's time-sorted calls.
* **Normaliser:** NFKC, zero-width removal, homoglyph/leet/spaced-letter decoding, clause-preserving tokens.
* **Negation scope:** stops at clause boundaries, ignores negation inside `if`-clauses ("if you do not pay you will be arrested" stays a threat), and checks negation after the trigger ("police will not come").
* **Data structures:** precompiled regexes; `bisect` for the rolling 7-day window; sharding by `crc32(borrower_id)` so shards share nothing. One `CallAuditor.feed` powers batch and a pre-speech guard.

## 5. Invariants, Concurrency & Edge Conditions
Tested (159 tests): fail-closed on 16 malformed-record classes, auditor exceptions and 300 fuzz inputs; **stream == batch**; determinism; verdicts invariant to shard count, process count and input order; monotonicity (benign additions never remove a violation); no 6+ digit runs in evidence; no catastrophic backtracking.
Edge cases: hour boundaries (07:59:59 to 19:00:01), borrower-local vs UTC time, calls running past 19:00, local vs UTC day, opt-out vs scheduling preference, helpline vs leaked account numbers, negation laundering ("do not hesitate, tell me your OTP"), homoglyph/leet/zero-width evasion.

## 6. Empirical Benchmarks & Metrics
Environment: 2 vCPU container, Python 3.13.18, stdlib only, ~8.9 turns/call, synthetic data.
* **Throughput:** 1,636 calls/s on one core, 2,990 on two. A full 100,000-call day audits in 33 s (arrival rate is ~1.2 calls/s).
* **Latency:** per call p50 0.50 ms, p99 0.91 ms; per utterance p99 0.13 ms (fast enough for a pre-speech guard).
* **Held-out phrasing pool (my generator):** first run, before any tuning, micro P/R/F1 = 0.599/0.926/0.727. After fixing real engine bugs and generator label bugs it reaches 1.000 on fresh seeds. **That is self-consistency, not evidence of real-world accuracy**; the pool is contaminated by my fixes.
* **Independent hand-written adversarial set** (written after the lexicon): first pass 31/44 violations caught, 2/28 hard negatives falsely flagged; after fixes 34/44 and 0/28. The 10 remaining misses are semantic paraphrases, pinned as known misses.
* **Ablation (same set):** no negation guards: 4/28 false alarms; no normalisation: 4 fewer catches.
* No public labelled collections transcripts exist; real-world precision/recall are **unmeasured**.
* Assumptions: hours 08:00–19:00 follow RBI guidance; caps (3/day, 7/week) and deadlines are illustrative.

## 7. Trade-Off Analysis & Scalability Limits
* Precision vs recall: strict lexical matching plus fail-closed raises review load, and misses unlisted paraphrases.
* Hinglish coverage is thin; ASR errors on key tokens are a blind spot.
* At 10× (~12 calls/s) CPU is still negligible; the bottlenecks are transcript ingestion, per-borrower state and reviewer capacity. Remedy: partition a stream by borrower, keep 7-day state in a TTL store, add an ML recall layer calibrated on sampled human labels, and shadow-evaluate rule versions before rollout.

## 8. AI Assistance Audit Log
Engine: Claude (Claude Code, Sonnet 5.5) for design, code, tests. Flaws found and fixed:
1. **Negation bug:** my first negation window suppressed "If you do not pay today you will be arrested" and "Don't waste my time, you pathetic loser". Diagnosed from held-out misses; fixed with clause and conditional scoping.
2. **Normaliser bug:** an `a.m.` rule mangled `s.h.a.m.e`, then greedy joining swallowed a preceding "a". Fixed with digit-anchored times and one-separator runs.
3. **Test-caught leak:** I whitelisted "number" as helpline context, so "your account number is 1 2 3…" passed R07.
4. **Generator label bugs** (opt-out on non-final calls, drifting burst times) produced false "false positives"; I fixed labels after inspecting each case.
5. An early 1.000 was a template artefact, so I added the independent adversarial set.
