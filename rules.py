"""Pattern rules that run on every message, so a Gemini failure never blinds the check."""
import re

NEGATED = re.compile(r"\b(never|do not|don't|does not|doesn't|will not|won't|not (?:ask|charge|required)|no (?:\w+ )?(?:fee|charge|payment|deposit))", re.I)
RULES = {
    "money": r"\b(you (have to|must|need to|should|are required to)|please|kindly)\s+(pay|deposit|send|transfer)\b|(^|[.!:,] )(pay|deposit)\b.{0,50}(\brs\b|₹|\$|\binr\b|\bfees?\b|charges?)|\b(until|unless) you pay\b|\b(registration|training|security|processing|verification|joining) (fees?|deposit|charges?)\b",
    "credentials": r"\b(share|send|enter|provide|tell|forward|reply with)\b.{0,40}\b(otp|password|pin|cvv)\b",
    "no_interview": r"\b(without (any )?(an )?interview|no interview(?! (fee|charge))|directly selected|you (have been|are) (selected|shortlisted) without)\b",
    "chat_app": r"\b(telegram|whatsapp)\b|\bt\.me/|\bwa\.me/",
    "task_scam": r"\b(like|rate|review)\b.{0,30}\b(videos?|products?|hotels?|posts?)\b|\bearn\b.{0,30}\b(per day|daily)\b|\b(crypto|usdt|gift ?cards?) (task|payment|recharge)",
    "short_link": r"\b(bit\.ly|tinyurl\.com|cutt\.ly|rb\.gy|shorturl\.at|is\.gd)/",
}


# a negation does not carry past these into a new demand
CUT = re.compile(r";|\bbut\b|\b(?:until|unless)\b|,\s*(?=(?:please |kindly )?(?:pay|deposit|send|transfer|share|reply)\b)", re.I)


def negated(sentence: str, pattern: str) -> bool:
    match = re.search(pattern, sentence, re.I)
    clause = CUT.split(sentence[:match.end()])[-1]
    return bool(NEGATED.search(clause + CUT.split(sentence[match.end():])[0]))


def scan(text: str) -> dict[str, str]:
    """Signal name -> the sentence that triggered it."""
    found = {}
    for sentence in re.split(r"(?<=[.!?])\s+|(?<=[a-z0-9][.!?])(?=[A-Z])|\n+", text):
        for name, pattern in RULES.items():
            negatable = name in ("money", "credentials")
            if name not in found and re.search(pattern, sentence, re.I) and not (negatable and negated(sentence, pattern)):
                found[name] = sentence.strip()[:200]
    return found
