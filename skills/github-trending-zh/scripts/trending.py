"""Read the public GitHub Trending pages and emit UTF-8 JSON. Python 3.9+, standard library."""

import argparse
import gzip
import json
import os
import re
import sys
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html.parser import HTMLParser
from http.client import HTTPException
from urllib import request
from urllib.error import HTTPError


PERIOD_LABEL = {"daily": "today", "weekly": "this week", "monthly": "this month"}
REPO = re.compile(r"/[A-Za-z0-9-]+/[A-Za-z0-9_.-]+")
VOID = set("area base br col embed hr img input link meta param source track wbr".split())


class TrendingParser(HTMLParser):
    """Only collect repository cards, preserving the order displayed by GitHub."""

    def __init__(self, period):
        super().__init__()
        self.gain = re.compile(r"([\d,]+) stars? " + PERIOD_LABEL[period], re.I)
        self.rows = []
        self.stack = []
        self.row = None
        self.seen = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.row is None:
            if tag != "article" or "Box-row" not in (attrs.get("class") or "").split():
                return
            self.row = dict(name="", description="", language=None, stars=None, forks=None, stars_gained=None)
        if tag in VOID:
            return
        field = None
        if tag == "a":
            href = attrs.get("href") or ""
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
        elif attrs.get("itemprop") == "programmingLanguage":
            field = "language"
        elif tag == "span":
            field = "possible_gain"
        self.stack.append((tag, field, []))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_data(self, data):
        for _, field, chunks in self.stack:
            if field:
                chunks.append(data)

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1][0] != tag:
            return
        _, field, chunks = self.stack.pop()
        text = " ".join("".join(chunks).split())
        if field == "possible_gain":
            match = self.gain.fullmatch(text)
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


def board_url(period):
    return "https://github.com/trending?since=" + period


def make_opener():
    proxies = request.getproxies()
    if (os.name == "nt" and set(proxies) == {"no"}
            and not any(k.lower() in {"http_proxy", "https_proxy", "all_proxy"} for k in os.environ)):
        # A bypass list alone should not hide the user's configured Windows web proxy.
        proxies.update(request.getproxies_registry())
    return request.build_opener(request.ProxyHandler(proxies))


def fetch(period):
    req = request.Request(board_url(period), headers={
        "User-Agent": "GitHub-Trending-ZH-Skill/1.0", "Accept-Language": "en-US", "Accept-Encoding": "gzip",
    })
    opener = make_opener()
    for attempt in range(2):
        try:
            with opener.open(req, timeout=18) as response:
                body = response.read()
                if response.headers.get("Content-Encoding", "").lower() == "gzip":
                    body = gzip.decompress(body)
            break
        except HTTPError as exc:
            if attempt or exc.code not in {502, 503, 504}:
                raise
        except (OSError, HTTPException, EOFError):
            if attempt:
                raise
    parser = TrendingParser(period)
    parser.feed(body.decode("utf-8"))
    parser.close()
    if parser.row is not None or not parser.rows or all(row["stars"] is None for row in parser.rows):
        raise ValueError("GitHub 未返回可识别的完整仓库榜单")
    fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return fetched_at, parser.rows


def normalize(text):
    return unicodedata.normalize("NFKC", text).casefold()


def term_patterns(terms):
    patterns = []
    for term in dict.fromkeys(normalize(t.strip()) for t in terms if t.strip()):
        parts = [re.escape(word) for word in term.split()]
        expression = r"[\s_-]+".join(parts)
        if re.match(r"[a-z0-9+#]", term):
            expression = r"(?<![a-z0-9+#])" + expression
        if re.search(r"[a-z0-9+#]$", term):
            expression += r"(?![a-z0-9+#])"
        patterns.append((term, re.compile(expression)))
    return patterns


def filter_repos(repositories, terms, excluded):
    include, exclude = term_patterns(terms), term_patterns(excluded)
    result = []
    for item in repositories:
        fields = [normalize(item[key] or "") for key in ("name", "description", "language")]
        if any(pattern.search(field) for _, pattern in exclude for field in fields):
            continue
        matched = [term for term, pattern in include if any(pattern.search(field) for field in fields)]
        if not include or matched:
            result.append(dict(item, matched_terms=matched) if include else item)
    return result


def collect(periods, terms, excluded):
    sources, repositories = {}, {}
    with ThreadPoolExecutor(max_workers=len(periods)) as pool:
        pending = {period: pool.submit(fetch, period) for period in periods}
        for period, future in pending.items():
            source = sources[period] = {"source_url": board_url(period)}
            try:
                stamp, rows = future.result()
            except HTTPError as exc:
                source["error"] = "GitHub 返回 HTTP {}".format(exc.code)
                continue
            except (OSError, HTTPException, EOFError):
                source["error"] = "暂时无法读取 GitHub 榜单，请检查网络连接"
                continue
            except ValueError as exc:
                source["error"] = str(exc)
                continue
            source.update(fetched_at=stamp, count=len(rows))
            for rank, row in enumerate(rows, 1):
                key = row["name"].casefold()
                if key not in repositories:
                    item = {field: row[field] for field in ("name", "description", "language", "stars", "forks")}
                    item.update(url="https://github.com/" + row["name"], rankings=[])
                    repositories[key] = item
                repositories[key]["rankings"].append(
                    {"period": period, "rank": rank, "stars_gained": row["stars_gained"]})
    failures = sum("error" in source for source in sources.values())
    status = "error" if failures == len(periods) else ("partial" if failures else "ok")
    return {"status": status, "periods": sources, "repositories": filter_repos(repositories.values(), terms, excluded)}


def main():
    cli = argparse.ArgumentParser(description="获取 GitHub 官方日、周、月热榜并在本地筛选，输出 JSON。")
    cli.add_argument("--period", choices=["all", *PERIOD_LABEL], default="all", help="榜单周期，默认 all")
    cli.add_argument("--term", action="append", default=[], help="包含关键词，可重复，匹配任一词即可")
    cli.add_argument("--exclude", action="append", default=[], help="排除关键词，可重复，匹配任一词即排除")
    args = cli.parse_args()
    periods = list(PERIOD_LABEL) if args.period == "all" else [args.period]
    result = collect(periods, args.term, args.exclude)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return int(result["status"] == "error")


if __name__ == "__main__":
    raise SystemExit(main())
