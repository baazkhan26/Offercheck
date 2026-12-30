"""Logging that never records the pasted message or anything taken from it.

Only the step name, the error type and the code location are logged. Error
messages and tracebacks are left out because they can quote the input.
"""
import logging
import traceback

logger = logging.getLogger("offercheck")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


def failure(step: str, error: BaseException) -> None:
    frames = traceback.extract_tb(error.__traceback__)
    where = f"{frames[-1].filename}:{frames[-1].lineno}" if frames else "unknown"
    logger.warning("%s failed: %s at %s", step, type(error).__name__, where)
