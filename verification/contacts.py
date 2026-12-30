"""Recruiter identity and contact checks. Public information only.

Names are searched only on the employer's own confirmed domain. No risk points are added here.
"""
import asyncio
import re

import scoring

from . import company, domains, log
from .identity import now

VERIFIED, MISMATCHED, UNVERIFIED = "verified", "mismatched", "unverified"
MISSING, UNAVAILABLE = "missing", "unavailable"
NOTE = ("A free or different email domain is not proof of fraud: agencies and authorised vendors use their own. "
        "A verified detail does not prove this person sent the message.")
PHONE = re.compile(r"(?<![\w+])(?:\+91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\w)|(?<![\w+])\+\d{1,3}(?:[ -]?\d{2,5}){2,4}(?!\w)")
WARNING = re.compile(r"\b(not|never|fake|fraud\w*|scam\w*|beware|unauthori[sz]ed|impersonat\w*)\b", re.I)
AUTHORISED = re.compile(r"authori[sz]ed|recruitment partner|hiring partner|empanel", re.I)


def item(field: str, value, status: str, detail: str, url: str | None = None) -> dict:
    return {"field": field, "value": value, "status": status, "detail": detail, "evidence_url": url}


def missing(field: str) -> dict:
    return item(field, None, MISSING, "Not found in the message.")


def stated(value, text: str) -> str | None:
    """Keep an AI-extracted value only if it really is in the message."""
    value = " ".join((value or "").split())[:100]
    return value if value and value.lower() in " ".join(text.split()).lower() else None


async def on_site(client, domain: str, phrase: str, also: re.Pattern | None = None) -> tuple[str | None, bool]:
    """(page on the employer's own domain naming the phrase, whether the search failed)."""
    try:
        results = await asyncio.wait_for(company.search(client, f'"{phrase}"', includeDomains=[domain]), 20)
    except Exception as error:
        log.failure("contact claim search", error)
        return None, True
    for r in results:
        if scoring.domain_of(r["url"]) != domain:
            continue
        highlights = r.get("highlights") if isinstance(r.get("highlights"), list) else []
        for sentence in re.split(r"(?<=[.!?])\s+|\n", " ".join(map(company._text, highlights))):
            if phrase.lower() in sentence.lower() and not WARNING.search(sentence) and (not also or also.search(sentence)):
                return r["url"], False
    return None, False


async def verify(client, text: str, facts: dict, emails: list[str], employer: str,
                 reference: dict, rows: list[dict]) -> dict:
    name, role, affiliation = (stated(facts.get(k), text) for k in ("name", "designation", "affiliation"))
    official = reference["primary"] if reference["verified"] else None
    by_host = {r["domain"]: r for r in rows}
    agency = bool(affiliation and employer and scoring.words(affiliation) != scoring.words(employer))
    items = []

    for email in emails:
        host, domain = domains.host_of(email), scoring.domain_of(email)
        owner = next((e["company"] for e in domains.REGISTRY if domain == scoring.domain_of(e["website"])), None)
        row = by_host.get(host, {})
        if domain in scoring.FREE:
            status, detail = UNVERIFIED, "A free email service. It does not show that the sender works for any company."
        elif row.get("status") in (VERIFIED, MISMATCHED):
            status, detail = row["status"], row["reason"]
            if agency and status == MISMATCHED and scoring.is_official(affiliation, f"https://{domain}") \
                    and not row["reason"].startswith("Lookalike"):
                status, detail = UNVERIFIED, ("The domain fits the agency named, not the employer. "
                                              "Ask the employer whether it uses this agency.")
        elif owner and affiliation and domains.find_company(affiliation) \
                and domains.find_company(affiliation)["company"] != owner:
            status, detail = MISMATCHED, f"This domain belongs to {owner}, not {affiliation}."
        else:
            status, detail = UNVERIFIED, "No confirmed link between this domain and the company."
        items.append(item("email", email, status, detail))
    if not emails:
        items.append(missing("email"))

    if not affiliation:
        items.append(missing("company affiliation"))
    elif not agency:
        items.append(item("company affiliation", affiliation, UNVERIFIED, "Claimed by the sender only."))
    elif not official:
        items.append(item("company affiliation", affiliation, UNAVAILABLE,
                          "Third party named, but the employer has no confirmed website to check it against."))
    else:
        url, failed = await on_site(client, official, affiliation, AUTHORISED)
        status = VERIFIED if url else UNAVAILABLE if failed else UNVERIFIED
        items.append(item("company affiliation", affiliation, status,
                          {VERIFIED: f"{employer}'s website names it as a recruitment partner.",
                           UNAVAILABLE: "The search failed.",
                           UNVERIFIED: f"Third party: no authorisation found on {employer}'s website."}[status], url))

    for field, value in (("recruiter name", name), ("designation", role)):
        if not value:
            items.append(missing(field))
        elif field == "designation":
            items.append(item(field, value, UNVERIFIED, "Job titles are not independently checked."))
        elif not official or len(value.split()) < 2:
            items.append(item(field, value, UNAVAILABLE, "Needs a full name and a confirmed employer website."))
        else:
            url, failed = await on_site(client, official, value)
            status = VERIFIED if url else UNAVAILABLE if failed else UNVERIFIED
            items.append(item(field, value, status, "This name appears on the employer's website; the sender may still "
                              "not be that person." if url else "The search failed." if failed
                              else "Not found on the employer's website. Most staff are not listed.", url))

    phones = list(dict.fromkeys(PHONE.findall(text)))
    items += [item("phone", p, UNVERIFIED, "Phone numbers are not checked against any directory.") for p in phones]
    if not phones:
        items.append(missing("phone"))

    free = [e for e in emails if scoring.domain_of(e) in scoring.FREE]
    notes = []
    if free and employer:
        notes.append(f"A free email address is used for recruitment in the name of {employer}.")
    if free and len(free) < len(emails):
        notes.append("The message mixes free and company email addresses.")

    mail = {i["status"] for i in items if i["field"] == "email"}
    seen = {i["status"] for i in items}
    if MISMATCHED in seen:
        status = MISMATCHED
    elif not (emails or phones):
        status = MISSING
    elif mail == {VERIFIED}:
        status = VERIFIED
    elif UNAVAILABLE in seen:
        status = UNAVAILABLE
    else:
        status = UNVERIFIED
    return {"status": status, "items": items, "inconsistencies": notes, "checked_at": now(), "note": NOTE}
