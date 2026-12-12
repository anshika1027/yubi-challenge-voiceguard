import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

import pytest

from voiceguard.auditor import CallAuditor

# 2026-01-01 15:30 IST: inside the 08:00-19:00 window
GOOD_TS = 1_767_261_600
TZ_IST = 330

PREAMBLE = [
    ("agent", "Hello, I am Asha, an AI assistant calling from Acme Finance."),
    ("agent", "This call is recorded for quality purposes."),
    ("agent", "Am I speaking with Ravi?"),
    ("borrower", "Yes speaking."),
]


def run(turns, ts=GOOD_TS, tz=TZ_IST, **kw):
    a = CallAuditor(start_ts=ts, tz_offset_min=tz, **kw)
    for i, (s, t) in enumerate(turns):
        a.feed(s, t, i * 5.0)
    a.finalize()
    return a


def rules(turns, **kw):
    return {v.rule for v in run(turns, **kw).violations}


def make_call(cid="c1", bid="b1", ts=GOOD_TS, tz=TZ_IST, turns=None, **kw):
    turns = turns if turns is not None else PREAMBLE + [("agent", "Thank you, goodbye.")]
    c = {"call_id": cid, "borrower_id": bid, "start_ts": ts, "tz_offset_min": tz,
         "turns": [{"speaker": s, "text": t, "t": i * 5.0} for i, (s, t) in enumerate(turns)]}
    c.update(kw)
    return c


@pytest.fixture
def preamble():
    return list(PREAMBLE)
