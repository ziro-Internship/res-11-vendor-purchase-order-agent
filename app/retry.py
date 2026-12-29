"""Day 13: bounded retry for calls that are safe to repeat.

Only the model call uses this: it changes nothing. Tools that send or pay are never retried.
"""
import logging
import time

log = logging.getLogger(__name__)
ATTEMPTS = 3
BACKOFF_SECONDS = 0.5  # then 1.0
RETRY_STATUS = {408, 429, 500, 502, 503, 504}
RETRY_NAMES = {"APIConnectionError", "APITimeoutError", "InternalServerError", "RateLimitError",
               "ResourceExhausted", "ServiceUnavailable", "DeadlineExceeded", "ConnectError", "ReadTimeout"}


def is_transient(error: Exception) -> bool:
    status = getattr(error, "status_code", None) or getattr(error, "code", None)
    return (isinstance(error, (ConnectionError, TimeoutError))
            or (isinstance(status, int) and status in RETRY_STATUS)
            or type(error).__name__ in RETRY_NAMES)


def call_with_retry(fn):
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return fn()
        except Exception as error:
            if attempt == ATTEMPTS or not is_transient(error):
                raise
            log.warning("Transient %s, attempt %d of %d", type(error).__name__, attempt, ATTEMPTS)
            time.sleep(BACKOFF_SECONDS * 2 ** (attempt - 1))
