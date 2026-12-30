"""Turns module results into the final answer. The points themselves live in scoring.py."""
import scoring

from .company import CHECK_NAMES
from .result import COULD_NOT_CHECK, PASSED, ModuleResult


def drop_unsupported_report(signals: dict, checks: list[dict]) -> None:
    """An impostor warning about a brand means little if the message itself shows no sign."""
    if "scam_report" not in signals or set(signals) - {"scam_report"}:
        return
    report = signals.pop("scam_report")
    for c in checks:
        if c["name"] == "Scam reports":
            c.update(status=PASSED, detail="Reports mention this name, but this message shows no other warning sign, "
                                           f"so no points were added. Read: {report['source_url']}")


def assess(signals: dict, checks: list[dict], text: ModuleResult) -> dict:
    points = scoring.score(set(signals))
    ran = sum(c["status"] != COULD_NOT_CHECK for c in checks if c["name"] in CHECK_NAMES)
    sure = scoring.confidence(bool(text.data.get("company")), bool(text.data.get("analysed")), ran)
    return {"risk": scoring.risk_level(points), "confidence": sure, "score": points, "summary": "",
            "signals": list(signals.values()), "checks": checks}
