"""OfferCheck API."""
import asyncio
from pathlib import Path

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

import extract
import produck
import rules
import scoring

load_dotenv(Path(__file__).with_name(".env"))
app = FastAPI(title="OfferCheck")


class Offer(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=30, max_length=5000)


RULE_TEXT = {
    "money": ("Asks you to pay money", "Genuine employers do not usually charge applicants."),
    "credentials": ("Asks for OTP, password or PIN", "Never share these with anyone."),
    "urgency": ("Pressure to act immediately", "Urgency is used to stop you from verifying."),
    "no_interview": ("Selected without applying or interview", "Real hiring normally involves some assessment."),
    "chat_app": ("Moves you to a chat app", "Check the recruiter through the company website."),
    "task_scam": ("Offers money for simple online tasks", "This is a common pattern in job fraud."),
    "short_link": ("Uses a shortened link", "It hides where you will end up."),
}


def check(name, status, detail):
    return {"name": name, "status": status, "detail": detail}


def signal(title, detail, url=None):
    safe = url if url and url.startswith(("http://", "https://")) else None
    return {"title": title, "detail": detail, "source_url": safe}


async def search(client, query):
    body = await produck.call(client, "exa:post:/search", body={
        "query": query, "numResults": 5, "contents": {"highlights": True}})
    return [r for r in body.get("results") or [] if isinstance(r, dict) and r.get("url")]


async def website(client, company):
    """Find the official site, then read it."""
    name = "Official website"
    try:
        results = await search(client, f"{company} official website")
    except produck.ProduckError as error:
        return None, check(name, "could_not_check", f"Search failed: {error}")
    url = next((r["url"] for r in results if scoring.is_official(company, r["url"])), None)
    if not url:
        return None, check(name, "could_not_check", "No website clearly matching the company name was found.")
    domain = scoring.domain_of(url)
    try:
        body = await produck.call(client, "firecrawl:post:/scrape",
                                  body={"url": f"https://{domain}", "formats": ["markdown"]})
        page = (body.get("data") or {}).get("markdown") or ""
        note = "Website found and read." if page else "Website found, but no text could be read."
    except produck.ProduckError as error:
        note = f"Website found, but reading it failed: {error}."
    return domain, check(name, "passed", f"{note} Likely official domain: https://{domain}")


async def reports(client, company):
    name = "Scam reports"
    try:
        results = await search(client, f"{company} job offer scam")
    except produck.ProduckError as error:
        return None, check(name, "could_not_check", f"Search failed: {error}")
    for r in results:
        title = r.get("title") or ""
        if scoring.is_scam_report(company, title, " ".join(r.get("highlights") or [])):
            found = signal("Scam report mentions this company name",
                           f"“{title[:150]}”. It may describe impostors using the name; read it.", r["url"])
            return found, check(name, "failed", "A related report was found.")
    return None, check(name, "passed", "No relevant report in the top results.")


async def record(client, company):
    name = "Company record (GLEIF)"
    try:
        body = await produck.call(client, "gleif:get:/lei-records", query={
            "filter[entity.legalName]": company, "page[size]": 3})
        for item in body.get("data") or []:
            legal = item["attributes"]["entity"]["legalName"]["name"]
            if scoring.mentions(company, legal):
                return check(name, "passed", f"Record found: {legal} (https://api.gleif.org/api/v1/lei-records/{item['id']}). This does not show the message is from them.")
    except (produck.ProduckError, KeyError, TypeError) as error:
        return check(name, "could_not_check", f"Lookup failed: {type(error).__name__}")
    return check(name, "failed", "No record found. Many real small companies are not listed, so this adds no points.")


async def analyse(client, text):
    checks, found = [], {}
    try:
        facts = await extract.extract_facts(client, text)
        analysed = True
        kind = f" It looks like: {facts.message_type}." if facts.message_type else ""
        checks.append(check("Message analysis", "passed", "The message was read." + kind))
    except Exception as error:  # Gemini down or bad reply; the offer is never logged
        facts, analysed = extract.Facts(), False
        checks.append(check("Message analysis", "could_not_check", f"AI reading failed ({type(error).__name__}), so backup pattern rules were used."))

    for key, value, title, detail in [
        ("money", facts.money_requested, "Asks you to pay money", "Genuine employers do not usually charge applicants."),
        ("credentials", facts.credentials_requested, "Asks for OTP, password or PIN", "Never share these with anyone."),
        ("no_interview", facts.selected_without_interview, "Selected without applying or interview", "Real hiring normally involves some assessment."),
        ("urgency", "; ".join(facts.urgency_phrases or []), "Pressure to act immediately", "Urgency is used to stop you from verifying."),
    ]:
        if value:
            found[key] = signal(title, f"Message says: “{value[:200]}”. {detail}")

    for key, sentence in rules.scan(text).items():
        title, detail = RULE_TEXT[key]
        found.setdefault(key, signal(title, f"Message says: “{sentence}”. {detail}"))

    emails, links = extract.find_contacts(text)
    free = [e for e in emails if scoring.domain_of(e) in scoring.FREE]
    if free:
        found["free_email"] = signal("Uses a free email service", f"{free[0]} is not a company address.")

    company = (facts.company_name or "").strip()[:100]
    if not company:  # fall back to a company email address
        own = [e for e in emails if scoring.domain_of(e) not in scoring.FREE]
        company = scoring.domain_of(own[0]).split(".")[0] if own else ""
    official = None
    if company:
        (official, site_check), (report, report_check), record_check = await asyncio.gather(
            website(client, company), reports(client, company), record(client, company))
        checks += [site_check, report_check, record_check]
        if report:
            found["scam_report"] = report
    else:
        checks.append(check("Company checks", "could_not_check", "No company name was identified."))

    # an impostor warning about a brand means little if the message itself shows no sign
    if "scam_report" in found and not set(found) - {"scam_report"}:
        report = found.pop("scam_report")
        for c in checks:
            if c["name"] == "Scam reports":
                c.update(status="passed", detail="Reports mention this name, but this message shows no other warning sign, "
                                                 f"so no points were added. Read: {report['source_url']}")

    contacts = [c for c in emails + links
                if scoring.domain_of(c) not in scoring.FREE | scoring.MAILERS]
    if official and contacts:
        other = [c for c in contacts if scoring.domain_of(c) != official]
        # same name, different ending (acme.news / acme.com): only counted alongside other signs
        same_name = all(scoring.domain_of(c).split(".")[0] == official.split(".")[0] for c in other)
        if other and same_name and not found:
            checks.append(check("Email and link domains", "could_not_check",
                                f"Uses {scoring.domain_of(other[0])}; the website found is {official}. Same name, but ownership is not confirmed."))
        else:
            if other:
                found["domain"] = signal("Email or link does not match the company website",
                                         f"{other[0]} is not on {official}.", f"https://{official}")
            checks.append(check("Email and link domains", "failed" if other else "passed",
                                f"Compared with {official}."))
    else:
        checks.append(check("Email and link domains", "could_not_check",
                            "Needs both a company website and a company email or link."))

    points = scoring.score(set(found))
    risk = scoring.risk_level(points)
    ran = sum(c["status"] != "could_not_check" for c in checks
              if c["name"] in ("Official website", "Scam reports", "Company record (GLEIF)"))
    sure = scoring.confidence(bool(company), analysed, ran)
    result = {"risk": risk, "confidence": sure, "score": points, "summary": "",
              "signals": list(found.values()), "checks": checks}
    try:
        result["summary"] = await extract.summarise(client, result)
    except Exception:
        result["summary"] = f"Risk level: {risk}. Warning signs found: {len(found)}. See the details below."
    return result


@app.post("/api/check")
async def api_check(offer: Offer):
    async with httpx.AsyncClient(timeout=30) as client:
        return await analyse(client, offer.text)


static = Path(__file__).with_name("static")
if static.is_dir():  # added in phase 3
    app.mount("/", StaticFiles(directory=static, html=True))
