"""Compares the emails and links in the message with the official website."""
import scoring

from .result import COULD_NOT_CHECK, FAILED, PASSED, ModuleResult, check, signal

NAME = "Email and link domains"


def verify(emails: list[str], links: list[str], official: str | None, has_other_signals: bool) -> ModuleResult:
    result = ModuleResult("links")
    contacts = [c for c in emails + links
                if scoring.domain_of(c) not in scoring.FREE | scoring.MAILERS]
    if not (official and contacts):
        result.checks.append(check(NAME, COULD_NOT_CHECK, "Needs both a company website and a company email or link."))
        return result
    other = [c for c in contacts if scoring.domain_of(c) != official]
    # same name, different ending (acme.news / acme.com): only counted alongside other signs
    same_name = all(scoring.domain_of(c).split(".")[0] == official.split(".")[0] for c in other)
    if other and same_name and not has_other_signals:
        result.checks.append(check(NAME, COULD_NOT_CHECK,
                                   f"Uses {scoring.domain_of(other[0])}; the website found is {official}. Same name, but ownership is not confirmed."))
        return result
    if other:
        result.signals["domain"] = signal("Email or link does not match the company website",
                                          f"{other[0]} is not on {official}.", f"https://{official}")
    result.checks.append(check(NAME, FAILED if other else PASSED, f"Compared with {official}."))
    return result
