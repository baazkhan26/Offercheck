"""Safety net: a module that crashes becomes a "could not check" entry."""
from collections.abc import Awaitable, Callable

from . import log
from .result import COULD_NOT_CHECK, ModuleResult, check


def failed(module: str, check_name: str, error: Exception) -> ModuleResult:
    log.failure(module, error)
    detail = f"This check failed unexpectedly: {type(error).__name__}."
    return ModuleResult(module, checks=[check(check_name, COULD_NOT_CHECK, detail)], ok=False)


def run(module: str, check_name: str, function: Callable[..., ModuleResult], *args) -> ModuleResult:
    try:
        return function(*args)
    except Exception as error:
        return failed(module, check_name, error)


async def run_async(module: str, check_name: str, function: Callable[..., Awaitable[ModuleResult]], *args) -> ModuleResult:
    try:
        return await function(*args)
    except Exception as error:
        return failed(module, check_name, error)
