from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from arabic_artwork_index.config import USER_AGENT


class HttpError(RuntimeError):
    def __init__(self, url: str, status: int, message: str):
        super().__init__(f"{status} for {url}: {message}")
        self.url = url
        self.status = status


class HttpClient:
    """Tiny HTTP helper with retries, 429 Retry-After handling, and JSON/text helpers."""

    def __init__(
        self,
        timeout: float = 30.0,
        max_retries: int = 5,
        pause: float = 0.25,
        opener: Any | None = None,
        sleeper=time.sleep,
    ):
        self.timeout = timeout
        self.max_retries = max_retries
        self.pause = pause
        self.opener = opener or urllib.request.urlopen
        self.sleeper = sleeper
        self._last_request_at = 0.0

    def get_json(self, url: str, headers: dict[str, str] | None = None) -> Any:
        body, _ = self.get(url, headers=headers)
        text = body.decode("utf-8", "replace").strip()
        if not text:
            return {}
        return json.loads(text)

    def get_text(self, url: str, headers: dict[str, str] | None = None) -> str:
        body, _ = self.get(url, headers=headers)
        return body.decode("utf-8", "replace")

    def get(
        self, url: str, headers: dict[str, str] | None = None
    ) -> tuple[bytes, dict[str, str]]:
        merged = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/javascript, text/html;q=0.9, */*;q=0.8",
            "Accept-Language": "ar-SA,ar;q=0.9,en;q=0.6",
        }
        if headers:
            merged.update(headers)

        last_error: Exception | None = None
        for attempt in range(self.max_retries):
            self._throttle()
            request = urllib.request.Request(url, headers=merged)
            try:
                with self.opener(request, timeout=self.timeout) as response:
                    status = getattr(response, "status", 200)
                    raw_headers = {
                        k.lower(): v for k, v in getattr(response, "headers", {}).items()
                    }
                    body = response.read()
                    if status == 429:
                        self._sleep_retry(raw_headers, attempt)
                        continue
                    if status >= 400:
                        raise HttpError(url, status, body[:200].decode("utf-8", "replace"))
                    return body, raw_headers
            except urllib.error.HTTPError as exc:
                raw_headers = {k.lower(): v for k, v in (exc.headers or {}).items()}
                if exc.code == 429 or exc.code >= 500:
                    last_error = exc
                    self._sleep_retry(raw_headers, attempt)
                    continue
                raise HttpError(url, exc.code, str(exc.reason)) from exc
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                last_error = exc
                self.sleeper(min(2**attempt, 16))
        raise HttpError(url, 0, f"exhausted retries: {last_error}")

    def _throttle(self) -> None:
        if self.pause <= 0:
            return
        elapsed = time.monotonic() - self._last_request_at
        if elapsed < self.pause:
            self.sleeper(self.pause - elapsed)
        self._last_request_at = time.monotonic()

    def _sleep_retry(self, headers: dict[str, str], attempt: int) -> None:
        retry_after = headers.get("retry-after")
        delay = None
        if retry_after:
            try:
                delay = float(retry_after)
            except ValueError:
                delay = None
        if delay is None:
            delay = min(2**attempt, 30)
        self.sleeper(max(delay, 0.5))


def encode_query(url: str, params: dict[str, Any]) -> str:
    filtered = {k: v for k, v in params.items() if v is not None and v != ""}
    return f"{url}?{urllib.parse.urlencode(filtered, doseq=True)}"
