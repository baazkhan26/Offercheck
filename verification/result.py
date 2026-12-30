"""The one result shape every verification module returns."""
from dataclasses import dataclass, field

PASSED, FAILED, COULD_NOT_CHECK = "passed", "failed", "could_not_check"


def check(name: str, status: str, detail: str) -> dict:
    return {"name": name, "status": status, "detail": detail}


def signal(title: str, detail: str, url: str | None = None) -> dict:
    safe = url if url and url.startswith(("http://", "https://")) else None
    return {"title": title, "detail": detail, "source_url": safe}


@dataclass
class ModuleResult:
    module: str
    signals: dict[str, dict] = field(default_factory=dict)  # scoring key -> signal
    checks: list[dict] = field(default_factory=list)
    data: dict = field(default_factory=dict)  # facts that later modules need
    ok: bool = True  # False when the module itself failed
