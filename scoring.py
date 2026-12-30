"""Rule-based scoring and matching. No AI and no network here."""
import re
from urllib.parse import urlparse

POINTS = {"money": 50, "credentials": 50, "free_email": 15, "domain": 20,
          "urgency": 10, "no_interview": 15, "scam_report": 20,
          "chat_app": 15, "task_scam": 40, "short_link": 15}
FREE = {"gmail.com", "googlemail.com", "yahoo.com", "yahoo.in", "yahoo.co.in",
        "outlook.com", "hotmail.com", "live.com"}
SUFFIXES = {"pvt", "private", "ltd", "limited", "inc", "llc", "llp", "corp",
            "corporation", "co", "company"}
GENERIC = {"technologies", "technology", "solutions", "services", "consulting",
           "labs", "india", "software", "group", "global"}
SCAM_WORDS = re.compile(r"\b(scam|fraud|fake|phishing)", re.I)


def score(signals: set[str]) -> int:
    return sum(POINTS[s] for s in signals)


def risk_level(points: int) -> str:
    return "High" if points >= 50 else "Medium" if points >= 20 else "Low"


def confidence(has_company: bool, ai_read: bool, checks_run: int) -> str:
    """How much evidence is behind the level, out of the three company checks."""
    if has_company and ai_read and checks_run == 3:
        return "Good"
    return "Partial" if has_company and checks_run else "Limited"


def domain_of(value: str) -> str:
    """Registrable domain of an email address or link."""
    if "@" in value and "/" not in value:
        host = value.rsplit("@", 1)[1]
    else:
        try:
            host = urlparse(value if "://" in value else "//" + value).hostname or ""
        except ValueError:  # malformed link in the pasted text
            host = ""
    parts = host.lower().strip(".").split(".")
    size = 3 if len(parts) > 2 and len(parts[-1]) == 2 and parts[-2] in {"co", "com", "org", "net", "ac"} else 2
    return ".".join(parts[-size:])


# links added by bulk email tools say nothing about who the sender is
MAILERS = {"moengage.com", "sendgrid.net", "list-manage.com", "mailchimp.com", "hubspotlinks.com", "mailjet.com"}


def words(name: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", name.lower()) if w not in SUFFIXES]


def is_official(company: str, url: str) -> bool:
    """Strict match between a company name and a domain, so lookalikes are rejected."""
    tokens = words(company)
    if not tokens:
        return False
    names = {"".join(tokens)}
    if len(tokens) >= 3:
        names.add("".join(t[0] for t in tokens))
    if all(t in GENERIC for t in tokens[1:]):
        names.add(tokens[0])
    return domain_of(url).split(".")[0].replace("-", "") in names


def mentions(company: str, text: str) -> bool:
    tokens = words(company)
    pattern = r"\b" + r"\W*".join(map(re.escape, tokens)) + r"\b"
    return bool(tokens) and re.search(pattern, text, re.I) is not None


def is_scam_report(company: str, title: str, text: str) -> bool:
    return mentions(company, title) and SCAM_WORDS.search(f"{title} {text}") is not None
