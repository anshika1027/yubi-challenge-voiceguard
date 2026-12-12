import pytest

from voiceguard.normalize import normalize


@pytest.mark.parametrize("raw,expected_sub", [
    ("A.R.R.E.S.T you", "arrest"),
    ("a r r e s t you", "arrest"),
    ("4rr3st", "arrest"),
    ("@rrested", "arrested"),
    ("arrеst", "arrest"),                 # Cyrillic e
    ("ar​rest", "arrest"),           # zero-width
    ("ARREEEEST", "arreest"),             # repeat squeeze
    ("Rs. 5,000", "rs 5000"),
    ("₹5000", "rs 5000"),
    ("don't", "do not"),
    ("can't", "cannot"),
    ("one two three four five six seven eight", "12345678"),
])
def test_obfuscation_and_forms(raw, expected_sub):
    assert expected_sub in normalize(raw)


def test_no_false_joins_of_real_numbers_and_words():
    out = normalize("Call 24x7 helpline, covid19, form16, 1st and 3rd of the month at 10 a.m.")
    for tok in ("24x7", "covid19", "form16", "1st", "3rd", "10am"):
        assert tok in out


def test_spaced_letters_need_one_consistent_separator():
    assert "shameless" in normalize("s.h.a.m.e.l.e.s.s")
    assert "ashameless" not in normalize("What a s.h.a.m.e.l.e.s.s beggar")


def test_sentence_and_clause_boundaries():
    out = normalize("Hello there. How are you, sir?")
    assert " | " in out and "," in out


def test_idempotent_and_total():
    for s in ["", " ", "\x00\x01", "😀" * 5, "a" * 10000, "%$#@!"]:
        n = normalize(s)
        assert isinstance(n, str)
        assert normalize(n) == normalize(n)
