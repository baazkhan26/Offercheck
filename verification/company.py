"""Company verification through Produck: identity, official website, scam reports, company record."""
import asyncio
import re

import extract
import produck
import scoring

from . import domains, identity, log
from .identity import UNAVAILABLE, UNKNOWN, VERIFIED, evidence, item
from .result import COULD_NOT_CHECK, FAILED, PASSED, ModuleResult, check, signal

SITE, REPORTS, RECORD = "Official website", "Scam reports", "Company record (GLEIF)"
CHECK_NAMES = (SITE, REPORTS, RECORD)
# the website row of a Wikipedia infobox; links elsewhere in the article are ignored
INFOBOX_SITE = re.compile(r"\bWebsite\**\s*\|[^\n]*?(https?://[^\s)\]|\"<>]+)")
MARKDOWN_LINK = re.compile(r"\[([^\]]*)\]\((https?://[^\s)]+)")


async def search(client, query: str, **extra) -> list[dict]:
    body = await produck.call(client, "exa:post:/search", body={
        "query": query, "numResults": 5, "contents": {"highlights": True}, **extra})
    results = body.get("results") or []
    if not isinstance(results, list):
        raise produck.ProduckError("the provider returned an unexpected reply")
    return [r for r in results if isinstance(r, dict) and r.get("url") and isinstance(r["url"], str)]


def _text(value) -> str:
    return value if isinstance(value, str) else ""


async def scrape(client, url: str) -> str:
    body = await produck.call(client, "firecrawl:post:/scrape", body={"url": url, "formats": ["markdown"]})
    return _text((body.get("data") or {}).get("markdown"))


async def wikipedia(client, company: str) -> tuple[str | None, str | None]:
    """(article address, website listed in its infobox) for an article with exactly this name."""
    results = await search(client, f"{company} company Wikipedia", includeDomains=["wikipedia.org"])
    for r in results:
        title = re.sub(r"\s*(\(.*\)|[-–|]\s*Wikipedia.*)\s*$", "", _text(r.get("title")))
        if domains.host_of(r["url"]).endswith("wikipedia.org") and scoring.words(title) == scoring.words(company):
            found = INFOBOX_SITE.search(await scrape(client, r["url"]))
            site = found.group(1) if found else None
            if site and scoring.domain_of(site) in {"wikipedia.org", "wikimedia.org"}:
                site = None
            return r["url"], site
    return None, None


def careers_link(page: str, accepted: set[str]) -> str | None:
    for text, url in MARKDOWN_LINK.findall(page):
        if re.search(r"career|\bjobs?\b", f"{text} {url}", re.I) and scoring.domain_of(url) in accepted | domains.PLATFORMS:
            return url
    return None


async def website(client, company: str) -> tuple[dict, dict]:
    """Find the official site, say how well it is supported, then read it."""
    info = {"reference": identity.no_reference(), "email_domains": []}
    reference = info["reference"]
    entry = domains.find_company(company)
    if entry:
        proof = [evidence(entry["evidence"], "company's own recruitment guidance", read_on=entry["read_on"])]
        careers_proof = [evidence(entry.get("careers_evidence", entry["evidence"]), "company's own recruitment guidance", read_on=entry["read_on"])]
        reference.update(company=entry["company"], brand=entry["brand"], verified=True,
                         primary=scoring.domain_of(entry["website"]), hosts=set(entry["hosts"]),
                         related=set(entry["related"]),
                         domains={scoring.domain_of(d) for d in entry["web_domains"] + entry["email_domains"]})
        info["website"] = item(VERIFIED, "From the reviewed company list.", entry["website"], proof)
        info["careers"] = item(VERIFIED, "From the reviewed company list.", entry["careers"], careers_proof)
        info["email_domains"] = [{"domain": d, "status": VERIFIED, "evidence_url": entry["evidence"]}
                                 for d in entry["email_domains"]]
        info["exists"] = proof
        url, note = entry["website"], "Known company website."
    else:
        named, listed = await asyncio.gather(
            search(client, f"{company} official website"),
            asyncio.wait_for(wikipedia(client, company), 30), return_exceptions=True)
        for step, value in (("website search", named), ("Wikipedia lookup", listed)):
            if isinstance(value, BaseException):
                log.failure(step, value)
        article, listed_site = (None, None) if isinstance(listed, BaseException) else listed
        failed = isinstance(named, BaseException)
        match = None if failed else next((r["url"] for r in named if scoring.is_official(company, r["url"])), None)
        reference["unavailable"] = failed or isinstance(listed, BaseException)
        info["exists"] = [evidence(article, "Wikipedia article with this name")] if article else []
        url = listed_site or match
        if not url:
            status = UNAVAILABLE if reference["unavailable"] else UNKNOWN
            why = (f"Search failed: {named}" if isinstance(named, produck.ProduckError)
                   else "No website clearly matching the company name was found.")
            info["website"] = info["careers"] = item(status, why)
            return info, check(SITE, COULD_NOT_CHECK, why)
        domain = scoring.domain_of(url)
        url = f"https://{domain}"
        reference.update(company=company, primary=domain, domains={domain},
                         brand="".join(scoring.words(company)), verified=bool(listed_site))
        if listed_site:
            proof = [evidence(article, "Wikipedia infobox website")]
            info["website"] = item(VERIFIED, "Listed on the company's Wikipedia article.", url, proof)
            note = "Website listed on Wikipedia."
        else:
            proof = [evidence(url, "web search, name match only")]
            info["website"] = item(UNKNOWN, "Found by name match only; not independently confirmed.", url, proof)
            note = "Found by name match only, not independently confirmed."

    page = ""
    try:
        page = await scrape(client, url)
        note += " The site was read." if page else " No text could be read from the site."
    except Exception as error:  # the domain is still useful when reading fails
        log.failure("website read", error)
        reason = error if isinstance(error, produck.ProduckError) else type(error).__name__
        note += f" Reading it failed: {reason}."

    if not entry:
        link = careers_link(page, reference["domains"])
        status = VERIFIED if link and reference["verified"] else UNKNOWN
        info["careers"] = item(status, "Linked from the website." if link else "No careers link found on the home page.",
                               link, [evidence(url, "link on the company website")] if link else [])
        for email in extract.find_contacts(page)[0]:
            domain = scoring.domain_of(email)
            if domain in scoring.FREE or any(d["domain"] == domain for d in info["email_domains"]):
                continue
            own = reference["verified"] and domain in reference["domains"]
            if not own:
                reference["related"].add(domain)
            info["email_domains"].append({"domain": domain, "status": VERIFIED if own else UNKNOWN, "evidence_url": url})
        reference["related"] -= reference["domains"]
    return info, check(SITE, PASSED, f"{note} Likely official domain: https://{reference['primary']}")


async def reports(client, company: str) -> tuple[dict | None, dict]:
    try:
        results = await search(client, f"{company} job offer scam")
    except produck.ProduckError as error:
        log.failure("scam report search", error)
        return None, check(REPORTS, COULD_NOT_CHECK, f"Search failed: {error}")
    for r in results:
        title = _text(r.get("title"))
        highlights = r.get("highlights")
        body = " ".join(map(_text, highlights)) if isinstance(highlights, list) else ""
        if scoring.is_scam_report(company, title, body):
            found = signal("Scam report mentions this company name",
                           f"“{title[:150]}”. It may describe impostors using the name; read it.", r["url"])
            return found, check(REPORTS, FAILED, "A related report was found.")
    return None, check(REPORTS, PASSED, "No relevant report in the top results.")


async def record(client, company: str) -> tuple[list, dict]:
    try:
        body = await produck.call(client, "gleif:get:/lei-records", query={
            "filter[entity.legalName]": company, "page[size]": 3})
        for found in body.get("data") or []:
            legal = found["attributes"]["entity"]["legalName"]["name"]
            if scoring.mentions(company, legal):
                url = f"https://api.gleif.org/api/v1/lei-records/{found['id']}"
                return ([evidence(url, f"GLEIF record with a similar name: {legal}")],
                        check(RECORD, PASSED, f"Record found: {legal} ({url}). This does not show the message is from them."))
    except (produck.ProduckError, KeyError, TypeError) as error:
        log.failure("company record lookup", error)
        return [], check(RECORD, COULD_NOT_CHECK, f"Lookup failed: {type(error).__name__}")
    return [], check(RECORD, FAILED, "No record found. Many real small companies are not listed, so this adds no points.")


async def _guarded(name: str, lookup, client, company: str) -> tuple:
    """One lookup going wrong must not lose the other two."""
    try:
        return await lookup(client, company)
    except Exception as error:
        log.failure(name, error)
        return None, check(name, COULD_NOT_CHECK, f"This check failed unexpectedly: {type(error).__name__}.")


async def verify(client, company: str) -> ModuleResult:
    report = identity.empty(company)
    result = ModuleResult("company", data={"reference": identity.no_reference(), "report": report})
    if not company:
        result.checks.append(check("Company checks", COULD_NOT_CHECK, "No company name was identified."))
        return result
    (info, site_check), (warning, report_check), (records, record_check) = await asyncio.gather(
        _guarded(SITE, website, client, company),
        _guarded(REPORTS, reports, client, company),
        _guarded(RECORD, record, client, company))
    result.checks += [site_check, report_check, record_check]
    if warning:
        result.signals["scam_report"] = warning

    info = info or {"reference": {**identity.no_reference(), "unavailable": True}, "email_domains": [],
                    "exists": [], "website": item(UNAVAILABLE, site_check["detail"]),
                    "careers": item(UNAVAILABLE, site_check["detail"])}
    result.data["reference"] = info["reference"]
    proof = info["exists"] + (records or [])
    if info["exists"]:
        existence = item(VERIFIED, "A company of this name is documented. That does not make this offer genuine.", proof=proof)
    elif records:
        existence = item(UNKNOWN, "A registered entity has a similar name; it may be a different business.", proof=proof)
    elif info["reference"]["unavailable"] or record_check["status"] == COULD_NOT_CHECK:
        existence = item(UNAVAILABLE, "A lookup failed, so existence could not be checked.")
    else:
        existence = item(UNKNOWN, "No supporting record found. Many small businesses are not listed.")
    report.update(existence=existence, official_website=info["website"], careers_portal=info["careers"],
                  email_domains=info["email_domains"])
    return result
