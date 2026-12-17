from __future__ import annotations

import time
from dataclasses import dataclass

DEFAULT_ATTEMPTS = 3
RETRY_STATUS = frozenset({503, 504})
BACKOFF_S = 0.5


def should_retry(attempts: int, status: int, attempts_max: int = DEFAULT_ATTEMPTS) -> bool:
    if status not in RETRY_STATUS:
        return False
    return attempts < attempts_max


def backoff(attempts: int) -> float:
    return BACKOFF_S


def sleep_before(attempts: int) -> None:
    time.sleep(backoff(attempts))
