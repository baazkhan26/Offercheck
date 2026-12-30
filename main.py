"""OfferCheck API. The checks themselves are in verification/."""
from pathlib import Path

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

import extract
from verification import base, company, links, log, recruiter, risk, text_analysis

load_dotenv(Path(__file__).with_name(".env"))
app = FastAPI(title="OfferCheck")


class Offer(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=30, max_length=5000)


async def analyse(client, text):
    message = await base.run_async("text_analysis", "Message analysis", text_analysis.analyse, client, text)
    emails = message.data.get("emails", [])
    sender = base.run("recruiter", "Recruiter check", recruiter.verify, emails)
    employer = await base.run_async("company", "Company checks", company.verify,
                                    client, message.data.get("company", ""))

    signals = {**message.signals, **sender.signals, **employer.signals}
    checks = message.checks + sender.checks + employer.checks
    risk.drop_unsupported_report(signals, checks)

    domains = base.run("links", "Email and link domains", links.verify, emails,
                       message.data.get("links", []), employer.data.get("official"), bool(signals))
    signals.update(domains.signals)
    checks += domains.checks

    result = risk.assess(signals, checks, message)
    try:
        result["summary"] = await extract.summarise(client, result)
    except Exception as error:
        log.failure("AI summary", error)
        result["summary"] = f"Risk level: {result['risk']}. Warning signs found: {len(signals)}. See the details below."
    return result


@app.post("/api/check")
async def api_check(offer: Offer):
    async with httpx.AsyncClient(timeout=30) as client:
        return await analyse(client, offer.text)


static = Path(__file__).with_name("static")
if static.is_dir():  # added in phase 3
    app.mount("/", StaticFiles(directory=static, html=True))
