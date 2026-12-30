"""Checks on who sent the message. For now: a free email address."""
import scoring

from .result import ModuleResult, signal


def verify(emails: list[str]) -> ModuleResult:
    result = ModuleResult("recruiter")
    free = [e for e in emails if scoring.domain_of(e) in scoring.FREE]
    if free:
        result.signals["free_email"] = signal("Uses a free email service", f"{free[0]} is not a company address.")
    return result
