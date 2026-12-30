"""Compares the emails and links in the message with the company's domains."""
import scoring

from . import domains
from .result import COULD_NOT_CHECK, FAILED, PASSED, ModuleResult, check, signal

NAME = "Email and link domains"


def verify(emails: list[str], links: list[str], reference: dict, lookalikes: dict[str, str],
           has_other_signals: bool) -> ModuleResult:
    result = ModuleResult("links")
    official = reference["primary"]
    if lookalikes:
        host, reason = next(iter(lookalikes.items()))
        source = f"https://{official}" if official else None
        result.signals["domain"] = signal("Lookalike email or link domain", f"{host} {reason}.", source)
        result.checks.append(check(NAME, FAILED, f"{len(lookalikes)} lookalike domain(s) found."))
        return result

    contacts = [c for c in emails + links
                if scoring.domain_of(c) not in scoring.FREE | scoring.MAILERS]
    if not (official and contacts):
        result.checks.append(check(NAME, COULD_NOT_CHECK, "Needs both a company website and a company email or link."))
        return result
    accepted = reference["domains"]
    outside = [c for c in contacts
               if scoring.domain_of(c) not in accepted and domains.host_of(c) not in reference["hosts"]]
    other = [c for c in outside
             if scoring.domain_of(c) not in reference["related"] | domains.PLATFORMS]
    # same name, different ending (acme.news / acme.com): only counted alongside other signs
    names = {domains.label_of(d) for d in accepted}
    same_name = all(domains.label_of(scoring.domain_of(c)) in names for c in other)
    if other and same_name and not has_other_signals:
        result.checks.append(check(NAME, COULD_NOT_CHECK,
                                   f"Uses {scoring.domain_of(other[0])}; the website found is {official}. Same name, but ownership is not confirmed."))
    elif other:
        result.signals["domain"] = signal("Email or link does not match the company website",
                                          f"{other[0]} is not on {official}.", f"https://{official}")
        result.checks.append(check(NAME, FAILED, f"Compared with {official}."))
    elif outside:
        result.checks.append(check(NAME, COULD_NOT_CHECK,
                                   "Uses a recruitment platform, partner or related domain, which cannot confirm the sender."))
    elif not reference["verified"]:
        result.checks.append(check(NAME, COULD_NOT_CHECK,
                                   f"Matches {official}, but that website was found by name only and is not confirmed."))
    else:
        result.checks.append(check(NAME, PASSED, f"Compared with {official}."))
    return result
