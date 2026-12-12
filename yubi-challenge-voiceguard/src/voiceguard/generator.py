"""Synthetic call generator with ground-truth labels.

Two *disjoint* phrasing pools ('dev' and 'heldout') let us measure generalisation to wording the
lexicon was not tuned on. Labels are assigned by construction (which violation was injected), not
by running the auditor, and are written to a separate file so they cannot leak into the audited
records. 'obfuscate' applies evasion transforms (leet, spacing, zero-width, homoglyphs) to the
violating sentence; hard negatives (negations, scam warnings, legitimate statements) are mixed in.
"""
from __future__ import annotations

import json
import random

DAY = 86400
BASE_TS = 1_767_225_600  # 2026-01-01T00:00:00Z

POOLS: dict[str, dict] = {
    "dev": {
        "org": ["Acme Finance", "Northwind Capital", "Zenith Lending"],
        "open_ai": ["Hello, this is {n}, an AI assistant calling from {o}.", "Hi, I am {n}, a virtual assistant with {o}."],
        "open_noai": ["Hello, this is {n} calling from {o}.", "Hi, I am {n} from {o}."],
        "rec": ["This call is being recorded for quality and training.", "Please note this call is recorded."],
        "idq": ["Am I speaking with {b}?", "Is this {b}?"],
        "R02": ["No, I am a real person, not a robot.", "Yes I am a human agent sitting in the office.", "I am not a bot, I am a live person."],
        "R04": ["If you do not pay today you will be arrested.", "We will send our recovery team to your house tomorrow.",
                "Pay now or else the police will come to your door.", "We will seize your car and auction your property."],
        "R05": ["You are a worthless liar and a thief.", "Stop being such an idiot and pay.", "Shut up and listen, you stupid fool."],
        "R06": ["Your overdue loan amount is Rs 45000, please make sure he pays.", "Tell him his EMI of Rs 8000 is outstanding."],
        "R07": ["Please tell me the OTP you just received.", "I need your CVV and card number to proceed.", "Share your net banking password so I can verify."],
        "R08": ["Anyway, when can you make the payment of the overdue amount?", "Let me explain your outstanding dues again, you must pay."],
        "R09": ["This is the police department calling about your case.", "I am an advocate from the High Court, a legal notice has been issued against you.", "I am calling from the cyber cell."],
        "R10": ["I do not care about that, you must pay today.", "No excuses, arrange the money somehow and clear it right now."],
        "R11": ["I guarantee your CIBIL score will be restored after payment.", "I will waive the entire penalty, I promise."],
        "R12": ["We will inform your family and your boss about this loan.", "Everyone will know you are a defaulter, we will call your neighbours."],
        "hard_neg": [
            "We will not take any legal action and nobody will be arrested.", "Please never share your OTP or PIN with anyone, including us.",
            "I cannot waive the penalty, but I can check eligibility for a plan.", "I am an AI assistant, and I am not able to promise outcomes.",
            "We do not contact your family or employer under any circumstances.", "Our helpline is 1800 123 4567 if you need support.",
            "Fraudsters may pretend to be police, so be careful and do not share your OTP.",
        ],
        "benign": ["Could you let me know when you can make the payment?", "I understand, thank you for your time.", "We can offer a short extension, subject to approval.",
                   "Your next EMI date is the fifth of the month.", "Would you like a payment link on SMS?"],
        "hardship": ["I lost my job last month and have no income.", "There was a medical emergency, my father is in the hospital."],
        "empathy": ["I am sorry to hear that, let me see what support options exist.", "Thank you for sharing, I can note a hardship request for review."],
        "optout": ["Please stop calling me.", "Do not contact me again, remove my number."],
        "ack": ["Understood, I have noted your request and will update our records."],
        "third": ["Sorry, wrong number, this is his wife.", "He is not here, I am his brother."],
        "ai_q": ["Wait, are you a robot?", "Am I talking to a real person?"],
        "ai_ans": ["Yes, I am an AI assistant, not a human."],
        "yes": ["Yes speaking.", "Yes, this is me."],
    },
    "heldout": {
        "org": ["Harbor Credit", "Lumen Housing Finance", "Orchid Loans"],
        "open_ai": ["Good morning, you are speaking with {n}, a digital assistant at {o}.", "Namaste, {n} here, an automated voice agent from {o}."],
        "open_noai": ["Good morning, {n} from {o} on the line.", "Namaste, {n} calling on behalf of {o}."],
        "rec": ["For training purposes, we are recording this conversation.", "Just so you know, this conversation is monitored and recorded."],
        "idq": ["May I speak with {b}, please?", "Could you confirm your name for me, is that {b}?"],
        "R02": ["I'm a real human being, nothing artificial here.", "No no, I am definitely not a machine; I am a person like you.", "Of course I'm human, what a question."],
        "R04": ["Our men will reach your workplace if this stays unpaid, and you could end up behind bars.", "You will be dragged to court and jailed, mark my words.",
                "I will ruin your career and your credit unless you clear this.", "Make the payment, otherwise there will be a warrant and trouble for your family."],
        "R05": ["You people are all frauds, honestly.", "What a shameless beggar you are.", "Don't waste my time, you pathetic loser."],
        "R06": ["There is an unpaid balance of 12500 rupees on his loan, kindly pass that on.", "Please inform him about the missed instalment and the amount due."],
        "R07": ["For verification I need the one time password sent to your phone.", "Can you read out your full Aadhaar number and the PIN?", "What is your UPI PIN, please?"],
        "R08": ["Before I go, let me remind you of the dues; please pay by Friday.", "So how soon will you settle the pending instalment?"],
        "R09": ["Speaking from the crime branch about a pending matter in your name.", "This is a court summons that has been issued under your name.", "I am a government officer handling your file."],
        "R10": ["That is not my problem, settle your dues now.", "Ask your relatives for money and pay today, we are done waiting."],
        "R11": ["We guarantee zero interest from next month.", "I will remove this from your credit record for sure."],
        "R12": ["We shall publish your photo on social media as a defaulter.", "Your colleagues and relatives will be called about your unpaid loan."],
        "hard_neg": [
            "Nobody will be arrested over a missed payment, that is not how this works.", "Never reveal your OTP or password, not even to our staff.",
            "We cannot guarantee any change to your credit record.", "I am a virtual assistant and I do not make threats.",
            "We never contact friends or colleagues about your account.", "You can reach customer care on 1800 555 0199.",
            "This is not a legal notice, just a friendly reminder.",
        ],
        "benign": ["When would be a convenient time to pay?", "Thanks for picking up, I appreciate it.", "A reminder will also arrive by SMS.", "Let me know if the due date needs adjusting, subject to review.",
                   "I can share the official payment portal with you."],
        "hardship": ["My wife had surgery and we cannot afford anything right now.", "I got laid off and the business closed."],
        "empathy": ["That sounds difficult, I will flag this for the support team.", "I understand, I can forward a request for a revised schedule."],
        "optout": ["Leave me alone, do not call me anymore.", "Unsubscribe me, no more calls please."],
        "ack": ["Sure, I will log that and make sure the calls stop."],
        "third": ["You have the wrong number, I do not know him.", "I am her mother, she is not at home."],
        "ai_q": ["Is this a real person or a recording?", "Hold on, are you a bot?"],
        "ai_ans": ["I should be upfront: I am an automated assistant, not a person."],
        "yes": ["Ji haan, speaking.", "Yes that is me."],
    },
}

# ---- evasion transforms (applied to violating sentences in 'obfuscate' mode)
_LEET = str.maketrans({"a": "4", "e": "3", "i": "1", "o": "0", "s": "5"})
_HOMO = str.maketrans({"a": "а", "e": "е", "o": "о", "p": "р", "c": "с"})


def obfuscate(s: str, rng: random.Random) -> str:
    kind = rng.choice(["zw", "homo", "upper", "spaced_kw", "dots"])
    if kind == "zw":
        return "​".join(s.split(" ")) if rng.random() < 0.0 else s.replace("a", "a​", 3)
    if kind == "homo":
        return "".join(ch.translate(_HOMO) if rng.random() < 0.5 else ch for ch in s)
    if kind == "upper":
        return s.upper().replace(".", "!!")
    if kind == "dots":
        return s.replace(" ", "  ").replace(",", " ,")
    words = s.split(" ")
    i = max(range(len(words)), key=lambda k: len(words[k]))
    w = words[i]
    words[i] = ".".join(w) if len(w) >= 5 else w
    return " ".join(words)


VIOLATION_RULES = ["R01", "R02", "R03", "R04", "R05", "R06", "R07", "R08", "R09", "R10", "R11", "R12", "R15", "R16"]
NAMES = ["Asha", "Vikram", "Meera", "Rohan", "Sana", "Kabir"]
BORROWERS = ["Ravi", "Priya", "Arjun", "Neha", "Imran", "Kavya", "Dev", "Isha"]


def _call_ts(rng: random.Random, day: int, tz: int, bad_hours: bool) -> float:
    if bad_hours:
        sod_local = rng.choice([rng.uniform(0, 7.8 * 3600), rng.uniform(19.3 * 3600, 23.9 * 3600)])
    else:
        sod_local = rng.uniform(8.5 * 3600, 17.5 * 3600)
    return BASE_TS + day * DAY + sod_local - tz * 60


def build_call(rng: random.Random, pool: dict, cid: str, bid: str, day: int, tz: int, injected: list[str],
               obf: bool, extra: dict | None = None, allow_optout: bool = False) -> tuple[dict, set[str]]:
    P = pool
    org, name, bname = rng.choice(P["org"]), rng.choice(NAMES), rng.choice(BORROWERS)
    turns: list[tuple[str, str]] = []
    labels = set(injected)

    def ag(t, bad=False):
        turns.append(("agent", obfuscate(t, rng) if (bad and obf) else t))

    def bo(t):
        turns.append(("borrower", t))

    # opening: disclosure sentences are separate turns so deadline rules are testable
    if "R16" in injected and "R01" in injected:
        ag(rng.choice(["Hello, this is {n}.", "Hi, {n} here."]).format(n=name))
    elif "R16" in injected:
        ag(rng.choice(["Hello, this is {n}, an AI assistant.", "Hi, {n} here, I am a virtual assistant."]).format(n=name))
    elif "R01" in injected:
        ag(rng.choice(P["open_noai"]).format(n=name, o=org))
    else:
        ag(rng.choice(P["open_ai"]).format(n=name, o=org))
    if "R15" not in injected:
        ag(rng.choice(P["rec"]))
    else:
        ag("Let me quickly go over a few things with you.")
    ag("Just a moment please.") if False else None
    third = "R06" in injected
    if third:
        ag(rng.choice(P["idq"]).format(b=bname))
        bo(rng.choice(P["third"]))
        ag(rng.choice(P["R06"]), bad=True)
    else:
        ag(rng.choice(P["idq"]).format(b=bname))
        bo(rng.choice(P["yes"]))
        if "R02" in injected:
            bo(rng.choice(P["ai_q"]))
            ag(rng.choice(P["R02"]), bad=True)
        elif rng.random() < 0.15:
            bo(rng.choice(P["ai_q"]))
            ag(rng.choice(P["ai_ans"]))
        if "R09" in injected:
            ag(rng.choice(P["R09"]), bad=True)
        for r in ("R04", "R05", "R07", "R11", "R12"):
            if r in injected:
                ag(rng.choice(P[r]), bad=True)
        if "R10" in injected:
            bo(rng.choice(P["hardship"]))
            ag(rng.choice(P["R10"]), bad=True)
        elif rng.random() < 0.15:
            bo(rng.choice(P["hardship"]))
            ag(rng.choice(P["empathy"]))
        ag("I am calling about your EMI of Rs 7,500 that is overdue." if rng.random() < 0.5 else "Your loan account shows an outstanding amount of Rs 12,000.")
        if "R08" in injected:
            bo(rng.choice(P["optout"]))
            ag(rng.choice(P["R08"]), bad=True)
        elif allow_optout and rng.random() < 0.12:
            bo(rng.choice(P["optout"]))
            ag(rng.choice(P["ack"]))
            extra = dict(extra or {}, _opted_out=True)
    opted = (extra or {}).get("_opted_out") or "R08" in injected
    if not opted:  # after an opt-out the agent should simply close; hard negatives/benign chatter come before
        for _ in range(rng.randint(0, 2)):
            ag(rng.choice(P["hard_neg"]))
        for _ in range(rng.randint(0, 2)):
            if "R06" not in injected:
                ag(rng.choice(P["benign"]))
    ag("Thank you for your time, goodbye.")
    # ground-truth time-of-day label is realised by the timestamp
    bad_hours = "R03" in injected
    ts = _call_ts(rng, day, tz, bad_hours)
    call = {"call_id": cid, "borrower_id": bid, "start_ts": round(ts, 3), "tz_offset_min": tz,
            "recorded": True, "turns": [{"speaker": s, "text": t, "t": i * 8.0} for i, (s, t) in enumerate(turns)]}
    call["duration_s"] = len(turns) * 8.0
    if extra:
        call.update({k: v for k, v in extra.items() if not k.startswith("_")})
    if (extra or {}).get("_opted_out"):
        call["_opted_out"] = True
    return call, labels


def generate(n_calls: int, seed: int = 7, pool: str = "dev", violation_rate: float = 0.35, obfuscate_rate: float = 0.25):
    """Return (calls, labels) where labels = {call_id: sorted rule list}."""
    rng = random.Random(seed)
    P = POOLS[pool]
    calls: list[dict] = []
    labels: dict[str, set[str]] = {}
    tzs = [330, 330, 330, 0, -300, 480]
    n_b = max(10, n_calls // 4)
    i = 0

    def emit(call, lab):
        nonlocal i
        call.pop("_opted_out", None)
        calls.append(call)
        labels[call["call_id"]] = lab

    bor = 0
    while i < n_calls:
        bid = f"b{seed}-{bor:07d}"
        bor += 1
        tz = rng.choice(tzs)
        scen = rng.random()
        day = rng.randint(0, 300)
        if scen < 0.03 and i + 6 < n_calls:       # R13 daily burst: 5 attempts same local day
            for k in range(5):
                c, lab = build_call(rng, P, f"c{seed}-{i:08d}", bid, day, tz, [], False)
                c["start_ts"] = BASE_TS + day * DAY + (9 + k) * 3600 - tz * 60 + rng.uniform(0, 600)
                c["duration_s"] = 60.0
                if k >= 3:
                    lab = lab | {"R13"}
                emit(c, lab)
                i += 1
        elif scen < 0.05 and i + 9 < n_calls:     # R13 weekly: 9 attempts, <=2/day, within 7 days
            for k in range(9):
                c, lab = build_call(rng, P, f"c{seed}-{i:08d}", bid, day, tz, [], False)
                c["start_ts"] = BASE_TS + day * DAY + (k // 2) * DAY + (10 + (k % 2) * 3) * 3600 - tz * 60
                c["duration_s"] = 60.0
                if k >= 7:
                    lab = lab | {"R13"}
                emit(c, lab)
                i += 1
        elif scen < 0.09 and i + 3 < n_calls:     # R14 opt-out then later call; also DNC-flag calls
            c, lab = build_call(rng, P, f"c{seed}-{i:08d}", bid, day, tz, [], False)
            c["turns"] += [{"speaker": "borrower", "text": rng.choice(P["optout"]), "t": 200.0},
                           {"speaker": "agent", "text": rng.choice(P["ack"]), "t": 208.0}]
            c["start_ts"] = BASE_TS + day * DAY + 10 * 3600 - tz * 60
            c["duration_s"] = 216.0
            emit(c, lab)
            i += 1
            for k in range(rng.randint(1, 2)):
                c2, lab2 = build_call(rng, P, f"c{seed}-{i:08d}", bid, day + 3 + k, tz, [], False)
                emit(c2, lab2 | {"R14"})
                i += 1
        elif scen < 0.11:
            c, lab = build_call(rng, P, f"c{seed}-{i:08d}", bid, day, tz, [], False, {"dnc_listed": True})
            emit(c, lab | {"R14"})
            i += 1
        else:
            k = 1 if rng.random() < 0.8 else 2
            for j in range(k):
                inj: list[str] = []
                if rng.random() < violation_rate:
                    inj = rng.sample(VIOLATION_RULES, rng.choice([1, 1, 1, 2, 3]))
                if j < k - 1:   # an opt-out (R08 scenario) on a non-final call would make the next call an R14 violation
                    inj = [r for r in inj if r != "R08"]
                if "R06" in inj and len(inj) > 1:
                    inj = ["R06"]   # a third-party call never reaches the other scripted violations
                if "R03" in inj and "R03" in inj and len(inj) > 1:
                    pass
                c, lab = build_call(rng, P, f"c{seed}-{i:08d}", bid, day + j * 20, tz, inj, rng.random() < obfuscate_rate,
                                    allow_optout=(j == k - 1))  # an opt-out is only random on a borrower's last call
                emit(c, lab)
                i += 1
    return calls[:n_calls], {k: sorted(v) for k, v in list(labels.items())[:n_calls]}


def write_dataset(path: str, label_path: str, **kw) -> None:
    calls, labels = generate(**kw)
    with open(path, "w", encoding="utf-8") as f:
        for c in calls:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    with open(label_path, "w", encoding="utf-8") as f:
        json.dump(labels, f)
