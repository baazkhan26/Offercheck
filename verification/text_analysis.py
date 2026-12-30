"""Reads the message: AI facts, backup pattern rules, contacts and the company name."""
import extract
import rules
import scoring

from . import log
from .result import COULD_NOT_CHECK, PASSED, ModuleResult, check, signal

RULE_TEXT = {
    "money": ("Asks you to pay money", "Genuine employers do not usually charge applicants."),
    "credentials": ("Asks for OTP, password or PIN", "Never share these with anyone."),
    "no_interview": ("Selected without applying or interview", "Real hiring normally involves some assessment."),
    "chat_app": ("Moves you to a chat app", "Check the recruiter through the company website."),
    "task_scam": ("Offers money for simple online tasks", "This is a common pattern in job fraud."),
    "short_link": ("Uses a shortened link", "It hides where you will end up."),
}
AI_FIELDS = {"money": "money_requested", "credentials": "credentials_requested",
             "no_interview": "selected_without_interview"}


def _quoted(key: str, quote: str) -> dict:
    title, detail = RULE_TEXT[key]
    return signal(title, f"Message says: “{quote}”. {detail}")


def company_name(facts: extract.Facts, emails: list[str]) -> str:
    company = (facts.company_name or "").strip()[:100]
    if company:
        return company
    own = [e for e in emails if scoring.domain_of(e) not in scoring.FREE]  # fall back to a company email
    return scoring.domain_of(own[0]).split(".")[0] if own else ""


async def analyse(client, text: str) -> ModuleResult:
    result = ModuleResult("text_analysis")
    try:
        facts = await extract.extract_facts(client, text)
        analysed = True
        kind = f" It looks like: {facts.message_type}." if facts.message_type else ""
        result.checks.append(check("Message analysis", PASSED, "The message was read." + kind))
    except Exception as error:  # Gemini down or bad reply
        log.failure("AI message reading", error)
        facts, analysed = extract.Facts(), False
        result.checks.append(check("Message analysis", COULD_NOT_CHECK,
                                   f"AI reading failed ({type(error).__name__}), so backup pattern rules were used."))

    for key, attribute in AI_FIELDS.items():
        value = getattr(facts, attribute)
        if value:
            result.signals[key] = _quoted(key, value[:200])
    for key, sentence in rules.scan(text).items():
        result.signals.setdefault(key, _quoted(key, sentence))

    emails, links = extract.find_contacts(text)
    result.data = {"analysed": analysed,
                   "recruiter": {"name": facts.recruiter_name, "designation": facts.recruiter_designation,
                                 "affiliation": facts.recruiter_company},
                   "job": {"title": facts.role, "location": facts.location, "department": facts.department,
                           "employment_type": facts.employment_type, "compensation": facts.pay}, "emails": emails, "links": links,
                   "company": company_name(facts, emails),
                   "company_from_ai": bool((facts.company_name or "").strip())}
    return result
