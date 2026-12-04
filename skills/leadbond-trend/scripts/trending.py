"""Read the public GitHub Trending pages and emit UTF-8 JSON. Python 3.9+, standard library."""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode


def _load_common():
    spec = importlib.util.spec_from_file_location("leadbond_common", Path(__file__).resolve().with_name("common.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


common = _load_common()

# Re-export helpers for backward compatibility with older callers.
make_opener = common.make_opener
normalize = common.normalize
term_patterns = common.term_patterns

PERIOD_LABEL = {"daily": "today", "weekly": "this week", "monthly": "this month"}
REPO = re.compile(r"/[A-Za-z0-9-]+/[A-Za-z0-9_.-]+")
VOID = set("area base br col embed hr img input link meta param source track wbr".split())


class TrendingParser(HTMLParser):
    """Collect GitHub Trending repository cards, preserving official display order."""

    def __init__(self, period: str):
        super().__init__()
        self.gain = re.compile(r"([\d,]+)\s+stars?\s+" + PERIOD_LABEL[period], re.I)
        self.rows: list[dict] = []
        self.stack: list[tuple[str, str | None, list[str]]] = []
        self.row: dict | None = None
        self.seen: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        attr_map = dict(attrs)
        if self.row is None:
            if tag != "article" or "Box-row" not in (attr_map.get("class") or "").split():
                return
            self.row = dict(name="", description="", language=None, stars=None, forks=None, stars_gained=None)
        if tag in VOID:
            return
        field = None
        if tag == "a":
            href = attr_map.get("href") or ""
            if any(ancestor == "h2" for ancestor, _, _ in self.stack) and REPO.fullmatch(href):
                if href.rsplit("/", 1)[-1] not in {".", ".."}:
                    self.row["name"] = href[1:]
            elif self.row["name"]:
                base = "/" + self.row["name"]
                if href == base + "/stargazers":
                    field = "stars"
                elif href == base + "/forks":
                    field = "forks"
        elif tag == "p":
            field = "description"
        elif attr_map.get("itemprop") == "programmingLanguage":
            field = "language"
        elif tag == "span":
            field = "possible_gain"
        self.stack.append((tag, field, []))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_data(self, data: str):
        for _, field, chunks in self.stack:
            if field:
                chunks.append(data)

    def _finalize_frame(self, tag: str, field: str | None, chunks: list[str]):
        if self.row is None:
            return
        text = " ".join("".join(chunks).split())
        if field == "possible_gain":
            match = self.gain.search(text)
            if match:
                self.row["stars_gained"] = int(match[1].replace(",", ""))
        elif field in ("stars", "forks"):
            if re.fullmatch(r"[\d,]+", text):
                self.row[field] = int(text.replace(",", ""))
        elif field and text:
            self.row[field] = text
        if tag == "article":
            key = self.row["name"].casefold()
            if not key or key in self.seen:
                raise ValueError("榜单卡片缺少仓库名，或同一榜内出现重复仓库")
            self.seen.add(key)
            self.rows.append(self.row)
            self.row = None

    def handle_endtag(self, tag: str):
        if not self.stack:
            return
        # Tolerate unclosed optional HTML elements by unwinding to the nearest matching tag.
        match_idx = None
        for idx in range(len(self.stack) - 1, -1, -1):
            if self.stack[idx][0] == tag:
                match_idx = idx
                break
        if match_idx is None:
            return
        while len(self.stack) > match_idx:
            frame_tag, field, chunks = self.stack.pop()
            self._finalize_frame(frame_tag, field, chunks)


def board_url(period: str, language: str | None = None, spoken_language: str | None = None) -> str:
    base = "https://github.com/trending"
    if language and language.strip():
        base += "/" + quote(language.strip().lower(), safe="")
    params = {"since": period}
    if spoken_language and spoken_language.strip():
        params["spoken_language_code"] = spoken_language.strip().lower()
    return base + "?" + urlencode(params)


def fetch(period: str, language: str | None = None, spoken_language: str | None = None, timeout: float = 18.0):
    t0 = time.monotonic()
    url = board_url(period, language=language, spoken_language=spoken_language)
    body = common.fetch_text(
        url,
        timeout=timeout,
        max_bytes=4_000_000,
        headers={"Accept-Language": "en-US"},
        allowed_hosts={"github.com"},
    )
    parser = TrendingParser(period)
    parser.feed(body)
    parser.close()
    if parser.row is not None or not parser.rows or all(row["stars"] is None for row in parser.rows):
        raise ValueError("GitHub 未返回可识别的完整仓库榜单")
    fetched_at = common.utc_now_iso()
    latency_ms = int((time.monotonic() - t0) * 1000)
    return fetched_at, parser.rows, latency_ms


def filter_repos(
    repositories,
    terms: list[str],
    excluded: list[str],
    *,
    match_mode: str = "any",
    min_stars: int | None = None,
    limit: int | None = None,
) -> list[dict]:
    include, exclude = common.term_patterns(terms), common.term_patterns(excluded)
    result = []
    for item in repositories:
        if min_stars is not None:
            stars = item.get("stars")
            if stars is None or stars < min_stars:
                continue
        fields = [item.get(key) or "" for key in ("name", "description", "language")]
        ok, matched = common.match_fields(fields, include, exclude, match_mode=match_mode)
        if not ok:
            continue
        entry = dict(item, matched_terms=matched) if include else dict(item)
        result.append(entry)
    if limit is not None and limit > 0:
        return result[:limit]
    return result


def collect(
    periods: list[str],
    terms: list[str],
    excluded: list[str],
    *,
    language: str | None = None,
    spoken_language: str | None = None,
    match_mode: str = "any",
    min_stars: int | None = None,
    limit: int | None = None,
) -> dict:
    sources: dict[str, dict] = {}
    repositories: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=max(1, len(periods))) as pool:
        pending = {
            period: pool.submit(fetch, period, language=language, spoken_language=spoken_language)
            for period in periods
        }
        for period, future in pending.items():
            source = sources[period] = {"source_url": board_url(period, language=language, spoken_language=spoken_language)}
            try:
                stamp, rows, latency_ms = future.result()
            except HTTPError as exc:
                source["error"] = f"GitHub 返回 HTTP {exc.code}"
                continue
            except common.NETWORK_ERRORS:
                source["error"] = "暂时无法读取 GitHub 榜单，请检查网络连接"
                continue
            except ValueError as exc:
                source["error"] = str(exc)
                continue
            source.update(fetched_at=stamp, count=len(rows), latency_ms=latency_ms)
            for rank, row in enumerate(rows, 1):
                key = row["name"].casefold()
                if key not in repositories:
                    item = {field: row[field] for field in ("name", "description", "language", "stars", "forks")}
                    item.update(url="https://github.com/" + row["name"], rankings=[])
                    repositories[key] = item
                repositories[key]["rankings"].append(
                    {"period": period, "rank": rank, "stars_gained": row["stars_gained"]}
                )
    failures = sum("error" in source for source in sources.values())
    status = "error" if failures == len(periods) else ("partial" if failures else "ok")
    filtered = filter_repos(
        repositories.values(),
        terms,
        excluded,
        match_mode=match_mode,
        min_stars=min_stars,
        limit=limit,
    )
    payload = {
        "status": status,
        "periods": sources,
        "total_unique": len(repositories),
        "matched_count": len(filtered),
        "repositories": filtered,
    }
    if language:
        payload["language"] = language
    if spoken_language:
        payload["spoken_language"] = spoken_language
    return payload


def main() -> int:
    cli = argparse.ArgumentParser(description="获取 GitHub 官方日、周、月热榜并在本地筛选，输出 JSON。")
    cli.add_argument("--period", choices=["all", *PERIOD_LABEL], default="all", help="榜单周期，默认 all")
    cli.add_argument("--language", default=None, help="编程语言筛选（如 python、rust、typescript、go）")
    cli.add_argument("--spoken-language", default=None, help="自然语言代码筛选（如 zh、en、ja）")
    cli.add_argument("--min-stars", type=int, default=None, help="最低总星数阈值")
    cli.add_argument("--limit", type=int, default=None, help="最多返回的仓库条数")
    cli.add_argument("--term", action="append", default=[], help="包含关键词，可重复")
    cli.add_argument("--exclude", action="append", default=[], help="排除关键词，可重复，排除优先")
    cli.add_argument("--match-mode", choices=["any", "all"], default="any", help="多关键词匹配模式：any(任一) 或 all(全部)")
    args = cli.parse_args()
    if args.limit is not None and args.limit < 1:
        cli.error("--limit 须为正整数")
    if args.min_stars is not None and args.min_stars < 0:
        cli.error("--min-stars 须为非负整数")
    periods = list(PERIOD_LABEL) if args.period == "all" else [args.period]
    result = collect(
        periods,
        args.term,
        args.exclude,
        language=args.language,
        spoken_language=args.spoken_language,
        match_mode=args.match_mode,
        min_stars=args.min_stars,
        limit=args.limit,
    )
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return int(result["status"] == "error")


if __name__ == "__main__":
    raise SystemExit(main())
