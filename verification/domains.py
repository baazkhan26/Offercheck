"""Domain matching and lookalike detection. No network and no AI."""
import json
import re
from pathlib import Path
from urllib.parse import urlparse

import scoring

REGISTRY = json.loads(Path(__file__).with_name("registry.json").read_text(encoding="utf-8"))
# Recruitment and job platforms. Anyone can post there, so they prove nothing either way.
PLATFORMS = {"greenhouse.io", "lever.co", "myworkdayjobs.com", "smartrecruiters.com", "ashbyhq.com",
             "icims.com", "successfactors.com", "taleo.net", "linkedin.com", "naukri.com",
             "internshala.com", "unstop.com", "indeed.com"}
RECRUIT_WORDS = {"hr", "career", "careers", "job", "jobs", "hiring", "hire", "recruit", "recruitment",
                 "talent", "team", "india", "work", "offer", "apply", "intern", "internship", "onboarding"}
HOST = re.compile(r"(?:[\w-]+\.)+(?:xn--[a-z0-9-]+|[a-z]{2,})\b", re.I)


def host_of(value: str) -> str:
    """Full host name of an email address or link."""
    if "@" in value and "/" not in value:
        return value.rsplit("@", 1)[1].lower().strip(".")
    try:
        return (urlparse(value if "://" in value else "//" + value).hostname or "").lower().strip(".")
    except ValueError:
        return ""


def label_of(domain: str) -> str:
    return domain.split(".")[0]


def find_company(name: str) -> dict | None:
    tokens = scoring.words(name)
    if len(tokens) > 1 and tokens[-1] == "india":
        tokens = tokens[:-1]
    wanted = " ".join(tokens)
    return next((e for e in REGISTRY
                 if wanted and any(wanted == " ".join(scoring.words(a)) for a in e["aliases"])), None)


def hosts_in(text: str, contacts: list[str]) -> list[str]:
    """Every host in the message, including endings the link pattern does not know."""
    hosts = [host_of(c) for c in contacts] + [h.lower() for h in HOST.findall(text)]
    hosts = [h for h in dict.fromkeys(hosts) if h]
    # drop a shorter match that is only the start of a longer host
    return [h for h in hosts if not any(other.startswith(h + ".") for other in hosts)]


def _distance(a: str, b: str) -> int:
    """Edits between two words, counting a swap of neighbours as one."""
    rows = [list(range(len(b) + 1))]
    for i in range(1, len(a) + 1):
        row = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            row[j] = min(rows[i - 1][j] + 1, row[j - 1] + 1, rows[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                row[j] = min(row[j], rows[i - 2][j - 2] + 1)
        rows.append(row)
    return rows[-1][-1]


def _skeleton(word: str) -> str:
    word = word.replace("rn", "m").replace("vv", "w")
    return word.translate(str.maketrans("01i35", "olles"))


def resembles(host: str, brand: str, official: str, claimed: bool) -> str | None:
    """Why this host looks like an imitation of the brand, or None.

    `claimed` means the message says it is from this company, so matching is wider.
    """
    domain = scoring.domain_of(host)
    label = label_of(domain)
    subdomain = host[: -len(domain)].strip(".") if host.endswith(domain) else ""
    if subdomain and official and (subdomain == official or subdomain.startswith((official + ".", official + "-"))
                                   or f".{official}" in subdomain):
        return f"puts {official} in front of a different domain ({domain})"
    if label == brand:
        return None  # same name, different ending: judged separately
    if claimed and brand in re.split(r"[.-]", subdomain):
        return f"uses “{brand}” as a subdomain of a different domain ({domain})"
    if len(brand) >= 4 and _skeleton(label) == _skeleton(brand):
        return f"swaps similar-looking characters to imitate “{brand}”"
    if claimed and len(brand) >= 5 and _distance(label, brand) <= (2 if len(brand) >= 10 else 1):
        return f"is a near-misspelling of “{brand}”"
    parts = label.split("-")
    glued = label.replace(brand, "", 1) if label.startswith(brand) or label.endswith(brand) else None
    if brand in parts and len(parts) > 1:
        if claimed or RECRUIT_WORDS & set(parts):
            return f"adds extra words to “{brand}”"
    elif glued in RECRUIT_WORDS:
        return f"adds extra words to “{brand}”"
    return None


def lookalikes(hosts: list[str], references: list[tuple[str, str]], claimed: str, accepted: set[str]) -> dict[str, str]:
    """host -> reason. `references` are (brand, official domain) for the claimed company."""
    found = {}
    everyone = [(e["brand"], scoring.domain_of(e["website"]), False) for e in REGISTRY if e["company"] != claimed]
    for host in hosts:
        domain = scoring.domain_of(host)
        if domain in accepted | scoring.FREE | scoring.MAILERS | PLATFORMS:
            continue
        known = any(domain in e["web_domains"] + e["related"] + e["email_domains"] for e in REGISTRY)
        if known:
            continue
        if not host.isascii() or "xn--" in host:
            found[host] = "uses unusual characters that can imitate another name"
            continue
        for brand, official, is_claimed in [(b, d, True) for b, d in references] + everyone:
            reason = resembles(host, brand, official, is_claimed)
            if reason:
                found[host] = reason
                break
    return found
