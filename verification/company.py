"""Company verification through Produck: official website, scam reports, company record."""
import asyncio

import produck
import scoring

from . import log
from .result import COULD_NOT_CHECK, FAILED, PASSED, ModuleResult, check, signal

SITE, REPORTS, RECORD = "Official website", "Scam reports", "Company record (GLEIF)"
CHECK_NAMES = (SITE, REPORTS, RECORD)


async def search(client, query: str) -> list[dict]:
    body = await produck.call(client, "exa:post:/search", body={
        "query": query, "numResults": 5, "contents": {"highlights": True}})
    results = body.get("results") or []
    if not isinstance(results, list):
        raise produck.ProduckError("the provider returned an unexpected reply")
    return [r for r in results if isinstance(r, dict) and r.get("url") and isinstance(r["url"], str)]


def _text(value) -> str:
    return value if isinstance(value, str) else ""


async def website(client, company: str) -> tuple[str | None, dict]:
    """Find the official site, then read it."""
    try:
        results = await search(client, f"{company} official website")
    except produck.ProduckError as error:
        log.failure("website search", error)
        return None, check(SITE, COULD_NOT_CHECK, f"Search failed: {error}")
    url = next((r["url"] for r in results if scoring.is_official(company, r["url"])), None)
    if not url:
        return None, check(SITE, COULD_NOT_CHECK, "No website clearly matching the company name was found.")
    domain = scoring.domain_of(url)
    try:
        body = await produck.call(client, "firecrawl:post:/scrape",
                                  body={"url": f"https://{domain}", "formats": ["markdown"]})
        page = (body.get("data") or {}).get("markdown") or ""
        note = "Website found and read." if page else "Website found, but no text could be read."
    except Exception as error:  # the domain is still useful when reading fails
        log.failure("website read", error)
        reason = error if isinstance(error, produck.ProduckError) else type(error).__name__
        note = f"Website found, but reading it failed: {reason}."
    return domain, check(SITE, PASSED, f"{note} Likely official domain: https://{domain}")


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


async def record(client, company: str) -> tuple[None, dict]:
    try:
        body = await produck.call(client, "gleif:get:/lei-records", query={
            "filter[entity.legalName]": company, "page[size]": 3})
        for item in body.get("data") or []:
            legal = item["attributes"]["entity"]["legalName"]["name"]
            if scoring.mentions(company, legal):
                return None, check(RECORD, PASSED, f"Record found: {legal} (https://api.gleif.org/api/v1/lei-records/{item['id']}). This does not show the message is from them.")
    except (produck.ProduckError, KeyError, TypeError) as error:
        log.failure("company record lookup", error)
        return None, check(RECORD, COULD_NOT_CHECK, f"Lookup failed: {type(error).__name__}")
    return None, check(RECORD, FAILED, "No record found. Many real small companies are not listed, so this adds no points.")


async def _guarded(name: str, lookup, client, company: str) -> tuple:
    """One lookup going wrong must not lose the other two."""
    try:
        return await lookup(client, company)
    except Exception as error:
        log.failure(name, error)
        return None, check(name, COULD_NOT_CHECK, f"This check failed unexpectedly: {type(error).__name__}.")


async def verify(client, company: str) -> ModuleResult:
    result = ModuleResult("company", data={"official": None})
    if not company:
        result.checks.append(check("Company checks", COULD_NOT_CHECK, "No company name was identified."))
        return result
    (official, site_check), (report, report_check), (_, record_check) = await asyncio.gather(
        _guarded(SITE, website, client, company),
        _guarded(REPORTS, reports, client, company),
        _guarded(RECORD, record, client, company))
    result.data["official"] = official
    result.checks += [site_check, report_check, record_check]
    if report:
        result.signals["scam_report"] = report
    return result
