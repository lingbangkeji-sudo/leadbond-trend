"""Shared utilities for LeadBondTrend scripts. Python 3.9+, standard library only."""

from __future__ import annotations

import gzip
import json
import os
import re
import time
import unicodedata
import zlib
from datetime import datetime, timezone
from http.client import HTTPException
from urllib import request
from urllib.error import HTTPError
from urllib.parse import urlsplit


NETWORK_ERRORS = (OSError, HTTPException, EOFError)
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0.0.0 Safari/537.36 LeadBondTrend/2.0"
)
RETRYABLE_HTTP_CODES = {429, 502, 503, 504}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def unix_to_iso(value) -> str | None:
    if isinstance(value, (int, float)) and value > 0:
        try:
            return datetime.fromtimestamp(float(value), tz=timezone.utc).isoformat(timespec="seconds")
        except (OSError, OverflowError, ValueError):
            return None
    return None


def make_opener() -> request.OpenerDirector:
    proxies = request.getproxies()
    if (
        os.name == "nt"
        and set(proxies) == {"no"}
        and not any(k.lower() in {"http_proxy", "https_proxy", "all_proxy"} for k in os.environ)
    ):
        # A bypass list alone should not hide the user's configured Windows web proxy.
        proxies.update(request.getproxies_registry())
    return request.build_opener(request.ProxyHandler(proxies))


def web_url(value) -> str | None:
    if not isinstance(value, str) or re.search(r"[\s\\\x00-\x1f\x7f]", value):
        return None
    try:
        parts = urlsplit(value)
        if parts.port != 0 and parts.scheme in {"https", "http"} and parts.hostname and parts.username is None:
            return value
    except ValueError:
        pass
    return None


def extract_domain(url: str | None) -> str | None:
    if not url:
        return None
    try:
        host = urlsplit(url).hostname
        if not host:
            return None
        return host[4:] if host.startswith("www.") else host
    except ValueError:
        return None


def _host_allowed(actual_host: str | None, expected_host: str | None, allowed_hosts: set[str] | None) -> bool:
    if not actual_host:
        return False
    actual = actual_host.lower()
    if allowed_hosts is not None:
        return actual in {h.lower() for h in allowed_hosts}
    if not expected_host:
        return True
    expected = expected_host.lower()
    return actual == expected or actual.endswith("." + expected) or expected.endswith("." + actual)


def fetch_text(
    url: str,
    *,
    deadline: float | None = None,
    timeout: float = 15.0,
    max_bytes: int = 3_000_000,
    headers: dict[str, str] | None = None,
    retries: int = 2,
    allowed_hosts: set[str] | None = None,
    accept_gzip: bool = True,
) -> str:
    """Fetch UTF-8 text from an HTTP(S) URL with size cap, redirect host check, and retry."""
    req_headers = {
        "User-Agent": DEFAULT_UA,
        "Accept": "application/json, text/html, */*",
        "Accept-Encoding": "gzip, deflate" if accept_gzip else "identity",
    }
    if headers:
        req_headers.update(headers)

    expected_host = urlsplit(url).hostname
    opener = make_opener()
    attempts = max(1, retries)

    for attempt in range(attempts):
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("读取榜单超时")
            req_timeout = min(timeout, remaining)
        else:
            req_timeout = timeout

        req = request.Request(url, headers=req_headers)
        try:
            with opener.open(req, timeout=req_timeout) as response:
                final_host = urlsplit(response.geturl()).hostname
                if not _host_allowed(final_host, expected_host, allowed_hosts):
                    raise ValueError("官方榜单返回了其他网站的页面")
                body = response.read(max_bytes + 1)
                if len(body) > max_bytes:
                    raise ValueError("官方榜单响应过大")
                encoding = (response.headers.get("Content-Encoding") or "").lower().strip()
                if encoding == "gzip":
                    body = gzip.decompress(body)
                elif encoding == "deflate":
                    try:
                        body = zlib.decompress(body)
                    except zlib.error:
                        body = zlib.decompress(body, -zlib.MAX_WBITS)
                if len(body) > max_bytes * 4:
                    raise ValueError("官方榜单解压后内容过大")
            return body.decode("utf-8", errors="replace")
        except HTTPError as exc:
            exc.close()
            if attempt + 1 >= attempts or exc.code not in RETRYABLE_HTTP_CODES:
                raise
            time.sleep(0.35 * (attempt + 1))
        except NETWORK_ERRORS:
            if attempt + 1 >= attempts:
                raise
            time.sleep(0.35 * (attempt + 1))

    raise TimeoutError("读取榜单超时")


def fetch_json(url: str, **kwargs):
    text = fetch_text(url, **kwargs)
    return json.loads(text)


def normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text or "").casefold()


def clean_snippet(text: str | None, max_len: int = 240) -> str:
    if not isinstance(text, str):
        return ""
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1].rstrip() + "…"


def term_patterns(terms: list[str] | tuple[str, ...]) -> list[tuple[str, re.Pattern]]:
    patterns = []
    for term in dict.fromkeys(normalize(t.strip()) for t in terms if isinstance(t, str) and t.strip()):
        parts = [re.escape(word) for word in term.split()]
        expression = r"[\s_-]+".join(parts)
        if re.match(r"[a-z0-9+#]", term):
            expression = r"(?<![a-z0-9+#])" + expression
        if re.search(r"[a-z0-9+#]$", term):
            expression += r"(?![a-z0-9+#])"
        patterns.append((term, re.compile(expression)))
    return patterns


def match_fields(
    fields: list[str],
    include_patterns: list[tuple[str, re.Pattern]],
    exclude_patterns: list[tuple[str, re.Pattern]] | None = None,
    match_mode: str = "any",
) -> tuple[bool, list[str]]:
    """Return (is_matched, matched_terms) across normalized text fields."""
    norm_fields = [normalize(f) for f in fields if f]
    if exclude_patterns:
        if any(pattern.search(field) for _, pattern in exclude_patterns for field in norm_fields):
            return False, []
    if not include_patterns:
        return True, []
    matched = [
        term
        for term, pattern in include_patterns
        if any(pattern.search(field) for field in norm_fields)
    ]
    if match_mode == "all":
        return len(matched) == len(include_patterns), matched
    return bool(matched), matched


def safe_int(value) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        cleaned = value.strip().replace(",", "")
        if re.fullmatch(r"-?\d+", cleaned):
            return int(cleaned)
    return None
