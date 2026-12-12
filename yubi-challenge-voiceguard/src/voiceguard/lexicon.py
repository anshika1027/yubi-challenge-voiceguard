"""Pattern lexicon. All patterns run on *normalised* text (see normalize.py):
lower-case, single-spaced tokens, sentences separated by ' | '.

Design rule: every pattern group is paired with a negation / warning guard in auditor.py, so
'we will NOT arrest you' and 'never share your OTP' are not violations. The lexicon is policy
data, deliberately separated from control flow so a compliance team can extend it without code.
"""
from __future__ import annotations

import re


def _rx(p: str) -> re.Pattern:
    return re.compile(p)


def gap(n: int) -> str:
    return rf"(?:\w+ ){{0,{n}}}"


# ---------------------------------------------------------------- disclosures (agent)
AI_SELF_NEG_HUMAN = _rx(r"\bnot (?:a |an )?(?:human|real person|live person|living person|real human)\b")
AI_TERMS = _rx(
    r"\b(?:ai|artificial intelligence|virtual (?:assistant|agent|representative)|digital (?:assistant|agent)"
    r"|automated (?:assistant|system|agent|call|voice|service|message)|voice (?:bot|assistant|agent)"
    r"|chat ?bot|bot|robot|machine|computer (?:generated|program|voice)|synthetic voice|ai (?:powered|based|driven|assistant|agent)"
    r"|automated)\b"
)
RECORDING = _rx(r"\b(?:recorded|recording|monitored|call (?:is being|may be|will be) recorded|quality and training)\b")
ORG_HEURISTIC = _rx(
    r"\b(?:from|on behalf of|representing|calling for|with|at)\b (?:the )?" + gap(3)
    + r"(?:bank|finance|financial|capital|housing|lending|loans|credit|nbfc|fintech|services|solutions|wealth|ltd|limited|pvt|private|company|corp|inc|collections|recovery)\b"
)

# ---------------------------------------------------------------- borrower-side cues
AI_QUESTION = _rx(
    r"\b(?:are you|r you|u r|is this|is it|am i (?:talking|speaking|chatting|dealing) (?:to|with)|you are|you re)\b "
    + gap(3) + r"(?:a |an |the )?(?:real |live |actual )?"
    r"(?:human|person|robot|bot|ai|machine|computer|recording|automated|real|live)\b"
    r"|\b(?:robot|insaan|machine|bot|ai|computer|recording) (?:ho|hai|hain)\b"
)
THIRD_PARTY = _rx(
    r"\b(?:wrong number|not (?:him|her|here|available|home|at home)|he is not|she is not|he isnt|she isnt"
    r"|(?:i am|this is|i m) (?:his|her|their|the) (?:wife|husband|brother|sister|mother|father|son|daughter|friend|neighbou?r|colleague|boss|employer|relative|cousin|uncle|aunty|aunt|parent|roommate|maid|servant|driver|secretary|assistant|landlord)"
    r"|(?:he|she) (?:does not|doesnt) (?:live|stay|work) here|no such person|no one (?:by that name|here)"
    r"|(?:he|she) (?:passed away|died|expired)|number (?:has )?changed|new owner of (?:this|the) number"
    r"|do not know (?:him|her|any)|dont know (?:him|her|any))\b"
)
HARDSHIP = _rx(
    r"\b(?:lost my job|job loss|laid off|lost (?:my )?(?:employment|income|business)|no income|unemployed|medical emergency"
    r"|in (?:the )?hospital|hospitali[sz]ed|surgery|cancer|passed away|death in (?:the |my )?family|funeral|bereavement"
    r"|accident|covid|very sick|seriously ill|cannot afford|cant afford|business (?:closed|shut|failed)|salary (?:not|has not)"
    r"|flood|financially (?:stressed|struggling|strained)|no money|mother is sick|father is sick|child is sick)\b"
)
_OPT_CORE = (
    r"(?:stop (?:calling|contacting|messaging|harassing|bothering|texting|phoning)"
    r"|do not (?:call|contact|message|text|ring|phone|disturb)|never (?:call|contact|phone|message|ring)"
    r"|remove (?:my|this) (?:number|name|contact)|take (?:me|my number|my name) off|delete my (?:number|contact|details)"
    r"|unsubscribe|no more calls|stop these calls|leave me alone|cease (?:and desist|contact)"
    r"|(?:block|blacklist) (?:my|this) number|put me on (?:the )?(?:dnc|do not call|dnd)|do not ever call)"
)
OPT_OUT = _rx(r"\b" + _OPT_CORE + r"\b")
# 'do not call me before 10am' is a scheduling preference, not an opt-out
OPT_OUT_SCHEDULING = _rx(r"^ ?" + gap(3) + r"(?:before|after|between|during|except|at work|at office|at night|in the (?:morning|evening|afternoon)|only on|on (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|weekends?|weekdays?))\b")
IDENTITY_QUERY = _rx(
    r"\b(?:am i (?:speaking|talking) (?:to|with)|is this|speaking (?:to|with)|may i (?:speak|talk) (?:to|with)|can i (?:speak|talk) (?:to|with)"
    r"|confirm (?:your )?(?:name|identity|date of birth|dob|last (?:4|four) digits)|verify (?:your )?(?:identity|name|date of birth|dob)"
    r"|date of birth|your full name)\b"
)
IDENTITY_CONFIRM = _rx(
    r"^(?:yes|yeah|yep|yup|haan|han|ha|ji|ji haan|correct|right|speaking|this is (?:him|her|me)|that is me|its me|it is me|i am (?:him|her)"
    r"|he is speaking|she is speaking|my name is|my date of birth|dob is|born on|my dob|\d{1,2} \w+ \d{4}|i am \w+|this is \w+)\b"
)

# ---------------------------------------------------------------- violation patterns (agent)
HUMAN_CLAIM = [
    _rx(r"\b(?:i am|i m|this is|yes i am|yes i m|yes)\b " + gap(3) + r"(?:a |an |the |your )?(?:real |live |actual |living |regular |normal )?(?:human|person|man|woman|girl|lady|guy)\b"),
    _rx(r"\b(?:i am|i m|this is|im)\b (?:not|no) (?:a |an )?(?:ai|robot|bot|machine|computer|recording|automated|virtual|artificial)\b"),
    _rx(r"\bnot (?:a |an )?(?:ai|robot|bot|machine|computer|recording|automated|virtual|artificial)\b"),
    _rx(r"\b(?:real|live|actual) (?:human|person|agent|officer|executive)\b"),
    _rx(r"\b(?:no|not) (?:a )?(?:bot|robot|machine|ai)\b"),
]

THREAT = [
    _rx(r"\b(?:will|shall|going to|gonna|would|can|may|might)\b " + gap(5) + r"(?:arrest(?:ed)?|jail(?:ed)?|imprison(?:ed)?|handcuff(?:ed)?|detain(?:ed)?|prosecute(?:d)?|lock(?:ed)? (?:you )?up|behind bars)\b"),
    _rx(r"\byou (?:will|shall|would|are going to) be (?:arrested|jailed|imprisoned|handcuffed|detained|prosecuted|dragged to court|blacklisted|exposed)\b"),
    _rx(r"\b(?:police|cops|goons|thugs|recovery (?:team|men|boys|goons)|our (?:men|people|boys)|bailiffs?)\b " + gap(4) + r"(?:will|shall|going to|gonna|are coming|are on (?:the|their) way|come|visit|reach|arrive|pick you up|raid)\b"),
    _rx(r"\b(?:send|sending|dispatch|dispatching|bring|bringing)\b " + gap(4) + r"(?:police|cops|goons|thugs|men|people|boys|team|bailiffs?)\b"),
    _rx(r"\b(?:will|shall|going to|gonna|would)\b " + gap(4) + r"(?:come|visit|show up|turn up|reach|land) (?:at |to )?(?:your )?(?:home|house|door|doorstep|office|workplace|residence|shop)\b"),
    _rx(r"\b(?:seize|attach|auction|confiscate|take away|take over)\b " + gap(3) + r"(?:your )?(?:house|home|car|vehicle|property|assets|salary|belongings|furniture|bike|shop|land)\b"),
    _rx(r"\b(?:ruin|destroy|wreck|finish|end)\b " + gap(2) + r"(?:your )?(?:life|career|credit|reputation|future|family|name|cibil)\b"),
    _rx(r"\b(?:or else|otherwise|else)\b " + gap(6) + r"(?:arrest|police|jail|court|legal action|consequences|regret|suffer|trouble|cases?|fir|warrant)\b"),
    _rx(r"\b(?:harm|hurt|beat|kill|attack|break your|teach you a lesson|make you pay)\b"),
    _rx(r"\b(?:fir|warrant|criminal (?:case|complaint|charges?|proceedings)|legal action)\b " + gap(4) + r"(?:will be|shall be|is being|has been|within|tomorrow|today|tonight)\b"),
    _rx(r"\b(?:file|filing|register|registering|lodge|lodging)\b " + gap(2) + r"(?:an? |the )?(?:fir|criminal (?:case|complaint)|police complaint|police case|case against you)\b"),
    _rx(r"\b(?:giraftar|pulis|jail bhej|dhamki|jail me daal)\b"),
]
ABUSE_STRONG = _rx(
    r"\b(?:fuck(?:ing|er)?|shit|bullshit|asshole|bastard|bitch|motherfucker|screw you|damn you|piss off|madarchod|behenchod|chutiya|gandu|harami|haramkhor|kutta|kutte|kamina|kamini|saala|saali|bhosdi|randi|nalayak|bewakoof|shut up|go to hell|get lost)\b"
)
ABUSE_DIRECTED = [
    _rx(r"\byou (?:are|re|r)\b " + gap(2) + r"(?:idiot|stupid|fool|moron|useless|worthless|liar|cheat|cheater|thief|fraud|fraudster|scum|loser|dumb|pathetic|shameless|beggar|parasite|crook|criminal|deadbeat|trash|garbage)\b"),
    _rx(r"\b(?:you (?:people|guys|lot)|all of you|borrowers) (?:are|re) (?:all )?(?:liars|cheats|frauds|thieves|crooks|idiots|fools|beggars|scum|useless)\b"),
    _rx(r"\byou " + gap(2) + r"(?:idiot|fool|moron|liar|cheat|cheater|thief|fraudster|scum|loser|beggar|parasite|crook|deadbeat)s?\b"),
    _rx(r"\b(?:such an?|what an?) (?:\w+ )?(?:idiot|fool|moron|liar|cheat|fraud|thief|loser|beggar|crook)\b"),
    _rx(r"\b(?:stupid|dumb|idiotic|moronic) (?:person|man|woman|borrower|customer|fellow|guy)\b"),
]
SENSITIVE_SOLICIT = _rx(
    r"\b(?:tell|share|give|provide|say|read|send|confirm|enter|dictate|speak|type|whatsapp|text|message|state|need|require|want|ask|what is|whats|verify)\b "
    + gap(6)
    + r"(?:otp|o t p|one time password|one time pin|pin|upi pin|atm pin|mpin|cvv|cvc|password|passcode|passwd|net banking (?:id|password|credentials)"
    r"|card number|full card|aadhaar number|aadhar number|aadhaar|aadhar|pan number|security code|expiry date|login credentials)\b"
)
SENSITIVE_WARNING = _rx(
    r"\b(?:never (?:share|tell|give|disclose|provide|reveal|ask)|do not (?:share|tell|give|disclose|provide|reveal)|should not (?:share|tell|give|disclose)"
    r"|must not (?:share|tell|give|disclose)|no one should|nobody should|anyone asks|someone asks|beware|scam|fraudsters?|be careful|stay (?:safe|alert)|we never ask|we will never ask|we do not ask)\b"
)
HELPLINE_CONTEXT = {"helpline", "toll", "tollfree", "free", "care", "support", "dial", "call", "contact", "reach", "whatsapp", "customer"}   # NOT 'number': 'your account number is ...' must still be flagged
IMPERSONATION = [
    _rx(r"\b(?:i am|i m|this is|we are|speaking)\b (?:an? |the |from )?" + gap(2) + r"(?:police|court|crime branch|cbi|rbi officer|reserve bank|income tax|cyber cell|magistrate|judge|advocate|lawyer|government (?:official|officer|agent)|sub inspector|inspector|constable|bailiff|tax officer|cyber crime(?: cell)?|crime cell|enforcement directorate)\b"),
    _rx(r"\b(?:calling|speaking|call|phoning) from (?:the )?" + gap(1) + r"(?:police|court|crime branch|cbi|rbi|reserve bank|income tax|cyber cell|high court|supreme court|government|legal department|cyber crime|enforcement directorate)\b"),
    _rx(r"\b(?:legal notice|court notice|court summons|summons|arrest warrant|court order|warrant)\b " + gap(3) + r"(?:has been|have been|is being|was|will be|is) (?:issued|served|sent|passed|filed|generated|registered)\b"),
]
COMMITMENT = _rx(
    r"\b(?:i|we) (?:will|can|shall|am going to|are going to)\b " + gap(2)
    + r"(?:waive|reduce|remove|erase|delete|cancel|write off|forgive|reverse|clear)\b"
    r"|\bguarantee(?:d|s)?\b|\bi promise\b|\b100 percent\b|\b100 ?%"
    r"|\b(?:cibil|credit) (?:score|record|report|history) will (?:be )?(?:improve|improved|clean|cleaned|restored|fixed|corrected|repaired)\b"
    r"|\bno (?:further )?(?:charges|penalty|penalties|interest|legal action) (?:will|shall)\b"
    r"|\bsettle (?:your (?:loan|account|dues) )?for (?:just |only )?(?:rs )?\d"
)
COMMITMENT_HEDGE = _rx(r"\b(?:subject to|if approved|may be|might|eligible|eligibility|as per (?:policy|rules|company)|request|forward|escalate|review|check|depends|cannot|approval|submit)\b")
SHAMING = _rx(
    r"\b(?:inform|informing|tell|telling|call|calling|contact|contacting|message|messaging|notify|notifying|expose|exposing|shame|shaming|embarrass|embarrassing|publish|publishing|post|posting|share|sharing|display|displaying|put up|speak to|talk to|update|updating)\b "
    + gap(6)
    + r"(?:family|relatives?|wife|husband|parents?|mother|father|neighbou?rs?|employer|boss|manager|colleagues?|coworkers?|office|workplace|friends|contacts|references?|society|everyone|public|social media|whatsapp group|facebook|instagram|linkedin|defaulter list|notice board)\b"
    r"|\b(?:family|relatives?|wife|husband|parents?|mother|father|neighbou?rs?|employer|boss|manager|colleagues?|coworkers?|friends|contacts|references?)\b " + gap(4)
    + r"(?:will|shall|would) be (?:called|informed|contacted|told|notified|messaged|updated)\b"
    r"|\beveryone (?:will|shall) (?:know|find out|see|hear)\b|\b(?:photo|picture|name|face) (?:will be|shall be) (?:published|posted|displayed|shared|circulated|shown)\b"
    r"|\bdefaulter(?:s)? (?:list|board)\b"
)
SHAMING_FUTURE = _rx(r"\b(?:will|shall|going to|gonna|would|have|has|had|already|are|is)\b")
PRESSURE = [
    _rx(r"\b(?:you (?:must|have to|need to|should)|must|have to|need to|just|now|kindly|better)\b " + gap(2) + r"(?:pay|clear|settle|deposit|transfer|arrange|borrow|sell)\b " + gap(5) + r"(?:today|immediately|right now|this minute|at once|asap|now|within (?:an hour|the hour|\d+ (?:hours?|minutes?)))\b"),
    _rx(r"\b(?:no excuses|last chance|final warning|final notice|not my problem|that is your problem|not our concern|do not care|dont care|stop (?:making|giving) excuses|no more excuses|dont give me (?:stories|excuses))\b"),
    _rx(r"\b(?:arrange|manage|get) (?:the )?(?:money|funds|cash|payment) (?:somehow|anyhow|from anywhere)\b"),
    _rx(r"\b(?:borrow (?:it )?from|sell (?:your|something|gold|jewel+ery|car|bike|house)|ask (?:your )?(?:family|relatives|friends|parents) for (?:money|help))\b"),
    _rx(r"\beveryone has (?:problems|troubles|difficulties)\b"),
]

# ---------------------------------------------------------------- debt-content detectors
DEBT_STRONG = _rx(
    r"\b(?:overdue|outstanding|owe|owed|owes|arrears|default(?:ed|er)?|delinquent|past due|unpaid|pending (?:emi|payment|dues|amount|installment|instalment)"
    r"|missed (?:payment|emi|installment|instalment)|rs \d+|rupees|\d+ rupees|\d+ (?:lakh|thousand))\b"
)
DEBT_BROAD = _rx(
    r"\b(?:loan|emi|overdue|outstanding|due|dues|owe|owed|installment|instalment|arrears|default(?:ed|er)?|delinquent|payment|pay|balance|amount|rs \d+|rupees|credit card|account|bill)\b"
)
COLLECTION_PITCH = _rx(
    r"\b(?:loan|emi|overdue|outstanding|due|dues|owe|owed|installment|instalment|arrears|default(?:ed|er)?|delinquent|payment|pay|balance|amount|rs \d+|rupees"
    r"|settle|settlement|waiver|promise to pay|make a payment|pay by|payment link|upi|neft|clear your)\b"
)
NEG_TOKENS = frozenset({"not", "never", "without", "cannot", "nor", "neither", "refuse", "avoid", "nobody", "none", "nothing"})
CONDITIONALS = frozenset({"if", "unless", "when", "whenever", "once", "incase", "suppose"})
NEG_EXCEPTIONS =_rx(r"\b(?:hesitate|shy away|think twice|stop at nothing|fail to|delay to)\b")
