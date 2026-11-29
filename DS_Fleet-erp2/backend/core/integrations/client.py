import logging
import time
from typing import Any
import requests

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = (5.0, 30.0)  # (connect_timeout, read_timeout)
RETRY_STATUS_CODES = {500, 502, 503, 504}


class IntegrationHttpClient:
    """
    Resilient HTTP client for integration connectors.
    Provides exponential backoff retries for 5xx errors and timeouts,
    strict request timeouts, and sanitizes log outputs to prevent secret leaks.
    """

    def __init__(
        self,
        session: requests.Session | None = None,
        max_retries: int = 3,
        backoff_factor: float = 0.5,
        timeout: tuple[float, float] = DEFAULT_TIMEOUT,
    ):
        self.session = session or requests.Session()
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor
        self.timeout = timeout

    def request(
        self,
        method: str,
        url: str,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
        data: Any = None,
        json_data: Any = None,
    ) -> requests.Response:
        """
        Executes HTTP request with exponential backoff on server errors/timeouts.
        """
        method = method.upper()
        req_headers = dict(headers or {})

        last_exception = None
        last_response = None

        for attempt in range(1, self.max_retries + 1):
            start_time = time.time()
            try:
                # Never log raw headers or data
                logger.debug("Integration HTTP %s to %s (attempt %d/%d)", method, url, attempt, self.max_retries)

                resp = self.session.request(
                    method=method,
                    url=url,
                    headers=req_headers,
                    params=params,
                    data=data,
                    json=json_data,
                    timeout=self.timeout,
                )
                elapsed = time.time() - start_time
                last_response = resp

                if resp.status_code in RETRY_STATUS_CODES and attempt < self.max_retries:
                    sleep_time = self.backoff_factor * (2 ** (attempt - 1))
                    logger.warning(
                        "Integration HTTP %s %s returned %d in %.2fs. Retrying in %.2fs (attempt %d/%d)",
                        method,
                        url,
                        resp.status_code,
                        elapsed,
                        sleep_time,
                        attempt,
                        self.max_retries,
                    )
                    time.sleep(sleep_time)
                    continue

                logger.info(
                    "Integration HTTP %s %s completed with status %d in %.2fs",
                    method,
                    url,
                    resp.status_code,
                    elapsed,
                )
                return resp

            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as exc:
                elapsed = time.time() - start_time
                last_exception = exc
                if attempt < self.max_retries:
                    sleep_time = self.backoff_factor * (2 ** (attempt - 1))
                    logger.warning(
                        "Integration HTTP %s %s failed with %s in %.2fs. Retrying in %.2fs (attempt %d/%d)",
                        method,
                        url,
                        type(exc).__name__,
                        elapsed,
                        sleep_time,
                        attempt,
                        self.max_retries,
                    )
                    time.sleep(sleep_time)
                else:
                    logger.error(
                        "Integration HTTP %s %s failed after %d attempts: %s",
                        method,
                        url,
                        self.max_retries,
                        exc,
                    )
                    raise

        if last_response is not None:
            return last_response
        if last_exception is not None:
            raise last_exception
        raise RuntimeError("Unexpected error in IntegrationHttpClient.request")
