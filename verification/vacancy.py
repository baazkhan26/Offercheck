"""Job vacancy verification against the official careers portal only.

A missing vacancy is not proof of fraud, so this module never adds risk points.
"""
import asyncio
import re
from datetime import date, datetime
from urllib.parse import urlsplit

from . import company, domains, log
from .identity import VERIFIED, now

STRONG, PARTIAL, NOT_FOUND, CLOSED, UNAVAILABLE = "strong_match", "partial_match", "not_found", "closed", "unavailable"
NOTE = ("Not finding a vacancy is not proof of fraud. Roles can be private, newly published "
        "or filled through campus recruitment.")
CLOSED_TEXT = re.compile(r"no longer (?:accepting applications|available|open)|(?:position|job|role) has been filled"
                         r"|(?:job|posting|vacancy) (?:has )?(?:expired|closed)|applications? (?:are |is )?(?:now )?closed", re.I)
DEADLINE = re.compile(r"(?:closing date|apply by|application deadline|last date to apply)\W{0,6}"
                      r"(\d{4}-\d\d-\d\d|\d{1,2} [A-Za-z]+,? \d{4})", re.I)
TYPES = {"internship": r"\bintern(?:ship)?\b", "full-time": r"\bfull[ -]?time\b",
         "part-time": r"\bpart[ -]?time\b", "contract": r"\bcontract(?:or|ual)?\b"}
FILLER = {"the", "a", "an", "of", "for", "and", "job", "role", "position", "at", "in"}


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9+#]+", (text or "").lower())) - FILLER


def labelled(page: str, label: str) -> str:
    found = re.search(rf"^\W*(?:{label})\b[ *]*[:|\-][ *|]*(.+)$", page, re.I | re.M)
    return found.group(1).strip(" *|")[:120] if found else ""


def types_in(text: str) -> set[str]:
    return {name for name, pattern in TYPES.items() if re.search(pattern, text or "", re.I)}


def money(text: str) -> tuple[set[float], str]:
    scale = {"lakh": 1e5, "lakhs": 1e5, "lpa": 1e5, "k": 1e3}
    amounts = {float(n.replace(",", "")) * scale.get(unit.lower(), 1)
               for n, unit in re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|lpa|k\b)?", text or "", re.I)}
    period = ("month" if re.search(r"month|\bpm\b", text or "", re.I) else
              "year" if re.search(r"year|annum|annual|lpa|\bpa\b", text or "", re.I) else "")
    return amounts, period


def closed(page: str) -> bool:
    if CLOSED_TEXT.search(page):
        return True
    found = DEADLINE.search(page)
    if not found:
        return False
    value = found.group(1).replace(",", "")
    for form in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(value, form).date() < date.today()
        except ValueError:
            pass
    return False


def compare(offer: dict, title: str, page: str) -> list[dict]:
    """One row per submitted field: match, differs or not_stated."""
    rows = []

    def row(field, official, verdict):
        rows.append({"field": field, "offer": offer[field], "official": official or None, "result": verdict})

    row("title", title, "match" if words(offer["title"]) == words(title) else "differs")
    for field, label in (("location", "(?:job )?location"), ("department", "department|team")):
        if offer[field]:
            official = labelled(page, label)
            if words(offer[field]) <= words(official or f"{title} {page}"):
                row(field, official, "match")
            else:
                row(field, official, "differs" if official else "not_stated")
    if offer["employment_type"]:
        official = labelled(page, "(?:employment|job|position) type")
        stated, mine = types_in(f"{title} {official}"), types_in(offer["employment_type"])
        row("employment_type", official or ", ".join(sorted(stated)),
            "not_stated" if not stated or not mine else "match" if mine & stated else "differs")
    if offer["compensation"]:
        official = labelled(page, "salary|stipend|compensation|pay(?: range)?")
        (mine, my_period), (theirs, their_period) = money(offer["compensation"]), money(official)
        if not mine or not theirs or my_period != their_period:
            verdict = "not_stated"  # different or unknown periods are not compared
        else:
            inside = all(min(theirs) <= amount <= max(theirs) for amount in mine)
            verdict = "match" if inside else "differs"
        row("compensation", official, verdict)
    return rows


def report(offer: dict, status: str, detail: str, **extra) -> dict:
    return {"status": status, "detail": detail, "extracted": offer, "portal": None, "searched": False,
            "vacancy_url": None, "comparison": [], "checked_at": now(), "note": NOTE, **extra}


def on_portal(url: str, portal: str) -> bool:
    host, base = domains.host_of(url), domains.host_of(portal)
    if host != base and not host.endswith("." + base):
        return False
    if base.split(".")[0] in ("careers", "jobs"):
        return True
    # a general or shared host: stay within the portal's own path
    return urlsplit(url).path.startswith(urlsplit(portal).path.rstrip("/") + "/")


async def _verify(client, offer: dict, portal: str) -> dict:
    query = f"{offer['title']} {offer['location'] or ''} job".strip()
    results = await company.search(client, query, includeDomains=[domains.host_of(portal)])
    pages = [r for r in results if on_portal(r["url"], portal)]
    seen = {"portal": portal, "searched": True}
    if not pages:
        return report(offer, UNAVAILABLE, "The search returned no pages from the official careers portal, "
                      "so its vacancies could not be checked.", **seen)
    wanted = words(offer["title"])
    ranked = []
    for r in pages:
        title = re.split(r"\s+[|–—-]\s+", r.get("title") or "")[0]
        overlap = len(wanted & words(title)) / len(wanted | words(title))
        if overlap >= 0.5:
            ranked.append((overlap, title, r["url"]))
    matches, unread = [], 0
    for _, title, url in sorted(ranked, reverse=True)[:2]:  # two reads at most, to save credits
        try:
            page = await company.scrape(client, url)
        except Exception as error:
            log.failure("vacancy page read", error)
            page = ""
        if page:
            matches.append((closed(page), title, url, compare(offer, title, page)))
        else:
            unread += 1
    if not matches:
        if unread:
            return report(offer, UNAVAILABLE, "A possible vacancy was found but its page could not be read.", **seen)
        return report(offer, NOT_FOUND, "No matching vacancy was among the portal pages the search returned. "
                      "This was not a full list of vacancies.", **seen)
    # open postings first, then the fewest differences
    is_closed, _, url, rows = min(matches, key=lambda m: (m[0], sum(x["result"] == "differs" for x in m[3])))
    differs = [x["field"].replace("_", " ") for x in rows if x["result"] == "differs"]
    if is_closed:
        status, detail = CLOSED, "The matching vacancy page says it is closed or its deadline has passed."
    elif differs:
        status, detail = PARTIAL, f"A similar vacancy was found, but these differ: {', '.join(differs)}."
    else:
        status, detail = STRONG, "A vacancy with this title is on the official portal. This does not prove the message is from the company."
    return report(offer, status, detail, vacancy_url=url, comparison=rows, **seen)


async def verify(client, offer: dict, careers: dict) -> dict:
    if not offer["title"] or not offer["company"]:
        return report(offer, UNAVAILABLE, "No job title and company were identified, so no search was made.")
    if careers.get("status") != VERIFIED or not careers.get("url"):
        return report(offer, UNAVAILABLE, "No confirmed official careers portal, so no vacancy search was made.")
    try:
        return await asyncio.wait_for(_verify(client, offer, careers["url"]), 40)
    except Exception as error:
        log.failure("vacancy check", error)
        return report(offer, UNAVAILABLE, "The vacancy check failed or timed out.", portal=careers["url"])
