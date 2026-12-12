"""Text normalisation that makes lexical rules robust to cheap obfuscation.

Output is lower-case ASCII-ish text where sentence terminators become ' | ' (so patterns can
refuse to match across sentences) and every other punctuation mark becomes a space.
All steps are pure functions -> deterministic.
"""
from __future__ import annotations

import re
import unicodedata

_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿­‎‏"), None)

# Cyrillic / Greek look-alikes -> Latin
_HOMOGLYPH = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "і": "i",
    "ѕ": "s", "ј": "j", "ԁ": "d", "һ": "h", "ɡ": "g", "ԛ": "q", "ԝ": "w",
    "ο": "o", "α": "a", "ν": "v", "ρ": "p", "ι": "i", "κ": "k", "τ": "t", "υ": "u",
})
_APOS = str.maketrans({"’": "'", "‘": "'", "`": "'", "´": "'", "ʼ": "'"})

_CONTRACTIONS = [
    (re.compile(r"\bcan't\b"), "cannot"),
    (re.compile(r"\bwon't\b"), "will not"),
    (re.compile(r"\bshan't\b"), "shall not"),
    (re.compile(r"n't\b"), " not"),
    (re.compile(r"'m\b"), " am"),
    (re.compile(r"'ll\b"), " will"),
    (re.compile(r"'re\b"), " are"),
    (re.compile(r"'ve\b"), " have"),
    (re.compile(r"'d\b"), " would"),
    (re.compile(r"'s\b"), ""),
]

_LEET = str.maketrans({"@": "a", "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "$": "s", "7": "t", "!": "i", "|": "l"})
_LEET_RUN = re.compile(r"(?<=[a-z])[@01345$7!|]+(?=[a-z])")
# a-r-r-e-s-t / a r r e s t / a.r.r.e.s.t  (>=4 single letters)
_SPACED = re.compile(r"(?<![a-z])[a-z]([ .\-_*])(?:[a-z]\1){2,}[a-z](?![a-z])")   # one consistent separator per run
_INWORD_SEP = re.compile(r"(?<=[a-z])[\-_*](?=[a-z])")
_REPEAT = re.compile(r"([a-z])\1{2,}")
_SENT_END = re.compile(r"(?<!\d)[.!?;\n]+|[.!?;\n]+(?!\d)")
_CLAUSE = re.compile(r"[,:()–—]+|\s-\s")
_RS_DOT = re.compile(r"\brs\.\s*")
_ABBREV = re.compile(r"\b(mr|mrs|ms|dr|sr|jr|st|no)\.")
_AMPM = re.compile(r"(?<=\d)\s?([ap])\.m\b\.?")   # only after digits: '10 a.m.' (not 's.h.a.m.e')
_LEET_TOKEN = re.compile(r"^[a-z0-9@$!]+$")
_LEET_DIGITS = frozenset("013457@$!")
_SAFE_DIGITS = frozenset("0123456789")
_NUM_COMMA = re.compile(r"(?<=\d),(?=\d{2,3}\b)")
_NON_ALNUM = re.compile(r"[^a-z0-9|, ]+")   # ',' survives as a clause-boundary token
_WS = re.compile(r"\s+")

_DIGIT_WORDS = {
    "zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
    "shunya": "0", "ek": "1", "do": "2", "teen": "3", "char": "4", "paanch": "5",
    "chhe": "6", "saat": "7", "aath": "8", "nau": "9",
}
# Only collapse runs of >=6 digit words so ordinary prose ("one or two days", "do not") is untouched.
_DIGIT_RUN_MIN = 6


def _unleet_tokens(text: str) -> str:
    """'4rr3st' -> 'arrest', but leave '24x7', 'covid19', '1st', 'form16' alone.

    A token is decoded only if it has >=3 letters and every non-letter char is a leet char
    (so any token containing 2,6,8,9 is untouched).
    """
    out = []
    for tok in text.split(" "):
        if tok and _LEET_TOKEN.match(tok):
            letters = sum(c.isalpha() for c in tok)
            specials = [c for c in tok if not c.isalpha()]
            if letters >= 3 and specials and all(c in _LEET_DIGITS for c in specials):
                tok = tok.translate(_LEET)
        out.append(tok)
    return " ".join(out)


def _join_spaced(m: re.Match) -> str:
    return re.sub(r"[ .\-_*]", "", m.group(0))


def _collapse_digit_words(text: str) -> str:
    toks = text.split(" ")
    out: list[str] = []
    i = 0
    n = len(toks)
    while i < n:
        j = i
        while j < n and toks[j] in _DIGIT_WORDS:
            j += 1
        if j - i >= _DIGIT_RUN_MIN:
            out.append("".join(_DIGIT_WORDS[t] for t in toks[i:j]))
            i = j
        else:
            out.append(toks[i])
            i += 1
    return " ".join(out)


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKC", text)
    t = t.translate(_ZERO_WIDTH)
    t = t.lower().translate(_APOS)
    t = t.translate(_HOMOGLYPH)
    t = t.replace("₹", " rs ")
    t = _RS_DOT.sub("rs ", t)
    t = _ABBREV.sub(r"\1", t)
    t = _AMPM.sub(r"\1m", t)
    t = _NUM_COMMA.sub("", t)
    for rx, rep in _CONTRACTIONS:
        t = rx.sub(rep, t)
    t = t.replace("'", "")
    t = _SPACED.sub(_join_spaced, t)
    t = _INWORD_SEP.sub("", t)
    t = _LEET_RUN.sub(lambda m: m.group(0).translate(_LEET), t)
    t = _REPEAT.sub(r"\1\1", t)
    t = _SENT_END.sub(" | ", t)
    t = _CLAUSE.sub(" , ", t)          # keep clause boundaries: negation must not cross them
    t = _unleet_tokens(t)              # after sentence split so trailing '.' does not hide a token
    t = _NON_ALNUM.sub(" ", t)
    t = _WS.sub(" ", t).strip()
    t = _collapse_digit_words(t)
    return t
