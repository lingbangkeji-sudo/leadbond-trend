"""Fetch public Baidu and Hacker News rankings as UTF-8 JSON. Python 3.9+."""

import argparse
import importlib.util
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
from urllib import request
from urllib.error import HTTPError
from urllib.parse import urlsplit

# Load the bundled helpers by file path, including under Python's -I and -P modes.
_spec = importlib.util.spec_from_file_location("leadbond_trending", Path(__file__).resolve().with_name("trending.py"))
trending = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(trending)


HN_API = "https://hacker-news.firebaseio.com/v0"
BAIDU = "https://top.baidu.com/board?tab=realtime"
SOURCES = {"hackernews": HN_API + "/topstories.json", "baidu": BAIDU}
BOARDS = {"hackernews": "https://news.ycombinator.com/news", "baidu": BAIDU}
NETWORK_ERRORS = (OSError, HTTPException, EOFError)


def fetch_text(url, deadline, max_bytes):
    req = request.Request(url, headers={"User-Agent": "LeadBond-Trend/1.0", "Accept-Encoding": "identity"})
    opener = trending.make_opener()
    for attempt in range(2):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("读取榜单超时")
        try:
            with opener.open(req, timeout=min(8, remaining)) as response:
                if urlsplit(response.geturl()).hostname != urlsplit(url).hostname:
                    raise ValueError("官方榜单返回了其他网站的页面")
                body = response.read(max_bytes + 1)
            if len(body) > max_bytes:
                raise ValueError("官方榜单响应过大")
            return body.decode("utf-8")
        except HTTPError as exc:
            exc.close()
            if attempt or exc.code not in {502, 503, 504}:
                raise
        except NETWORK_ERRORS:
            if attempt:
                raise


def web_url(value):
    if not isinstance(value, str) or re.search(r"[\s\\\x00-\x1f\x7f]", value):
        return None
    try:
        parts = urlsplit(value)
        # Reading .port validates both the digits and the allowed range.
        if parts.port != 0 and parts.scheme in {"https", "http"} and parts.hostname and parts.username is None:
            return value
    except ValueError:
        pass
    return None


def read_hn_item(rank, item_id, deadline):
    item = json.loads(fetch_text(f"{HN_API}/item/{item_id}.json", deadline, 256_000))
    if (not isinstance(item, dict) or item.get("id") != item_id or item.get("deleted")
            or item.get("dead") or not isinstance(item.get("title"), str) or not item["title"].strip()):
        raise ValueError("Hacker News 条目不可读")
    discussion = f"https://news.ycombinator.com/item?id={item_id}"
    return {"rank": rank, "title": item["title"].strip(), "url": web_url(item.get("url")) or discussion,
            "discussion_url": discussion}


def hackernews(deadline, limit, filtered):
    ids = json.loads(fetch_text(SOURCES["hackernews"], deadline, 128_000))
    if not isinstance(ids, list) or not ids:
        raise ValueError("无法识别 Hacker News 官方榜单")
    front_page = ids[:30]
    if any(type(i) is not int or i < 1 for i in front_page) or len(set(front_page)) != len(front_page):
        raise ValueError("Hacker News 官方榜单包含无效或重复的条目编号")
    selected = front_page if filtered else front_page[:limit]
    rows, missing = [], []
    with ThreadPoolExecutor(max_workers=min(5, len(selected))) as pool:
        pending = [pool.submit(read_hn_item, rank, item_id, deadline)
                   for rank, item_id in enumerate(selected, 1)]
        for rank, future in enumerate(pending, 1):
            try:
                rows.append(future.result())
            except NETWORK_ERRORS + (ValueError,):
                missing.append(rank)
    return rows, missing, len(front_page)


def baidu(deadline):
    page = fetch_text(BAIDU, deadline, 2_000_000)
    marker = re.search(r"<!--\s*s-data:(.*?)-->", page, re.S)
    if marker is None:
        raise ValueError("百度热搜页面未返回榜单数据")
    state = json.loads(marker[1])
    try:
        if state["tab"] != "realtime":
            raise ValueError("百度返回的页面不是实时热搜榜")
        cards = [c for c in state["data"]["cards"] if c.get("component") == "rankList"
                 and c.get("typeName") == "realtime"]
        if len(cards) != 1 or not isinstance(cards[0]["content"], list):
            raise ValueError("无法识别百度实时热搜列表")
        items = cards[0]["content"]
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("无法识别百度实时热搜页面结构") from exc

    rows, missing, ranks = [], [], set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("无法识别百度热搜条目")
        if item.get("isTop"):
            continue  # The pinned headline has no number on the public board.
        index = item.get("index")
        if type(index) is not int or index < 0 or index + 1 in ranks:
            raise ValueError("百度热搜榜包含无效或重复的名次")
        rank = index + 1
        ranks.add(rank)
        title, url = item.get("word"), web_url(item.get("url"))
        if not isinstance(title, str) or not title.strip() or not url:
            missing.append(rank)
            continue
        row = {"rank": rank, "title": title.strip(), "url": url}
        if isinstance(item.get("desc"), str) and item["desc"].strip():
            row["description"] = item["desc"].strip()
        rows.append(row)
    if not ranks:
        raise ValueError("百度未返回有名次的实时热搜条目")
    return sorted(rows, key=lambda row: row["rank"]), missing, len(ranks)


def source_result(source, limit, patterns):
    result = {"source_url": SOURCES[source], "board_url": BOARDS[source], "fetched_at": None,
              "status": "error", "board_count": None, "scanned_count": 0, "matched_count": 0, "entries": []}
    deadline = time.monotonic() + 25
    try:
        if source == "hackernews":
            rows, missing, count = hackernews(deadline, limit, bool(patterns))
        else:
            rows, missing, count = baidu(deadline)
    except HTTPError as exc:
        result["error"] = f"官方来源返回 HTTP {exc.code}"
        return result
    except NETWORK_ERRORS:
        result["error"] = "暂时无法连接官方来源"
        return result
    except (UnicodeError, json.JSONDecodeError):
        result["error"] = "官方来源返回了无法识别的内容"
        return result
    except ValueError as exc:
        result["error"] = str(exc)
        return result
    result.update(board_count=count, scanned_count=len(rows) + len(missing))
    if missing:
        result.update(unavailable_ranks=missing, error="部分名次暂时无法读取" if rows else "这些名次均无法读取")
    if not rows:
        return result
    found = []
    for row in rows:
        fields = [trending.normalize(row.get(key, "")) for key in ("title", "description")]
        if not patterns or any(pattern.search(field) for _, pattern in patterns for field in fields):
            found.append(row)
    result.update(status="partial" if missing else "ok", matched_count=len(found), entries=found[:limit],
                  fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    return result


def collect(sources, limit, terms):
    patterns = trending.term_patterns(terms)
    with ThreadPoolExecutor(max_workers=len(sources)) as pool:
        pending = {s: pool.submit(source_result, s, limit, patterns) for s in sources}
        results = {s: f.result() for s, f in pending.items()}
    statuses = {v["status"] for v in results.values()}
    overall = next(iter(statuses)) if len(statuses) == 1 else "partial"
    return {"status": overall, "sources": results}


def main():
    cli = argparse.ArgumentParser(description="读取 Hacker News 官方 Top Stories 和百度实时热搜，输出 JSON。")
    cli.add_argument("--source", choices=["all", *SOURCES], default="all", help="默认读取两个来源")
    cli.add_argument("--limit", type=int, default=10, help="每个来源最多显示 1 至 30 条，默认 10")
    cli.add_argument("--term", action="append", default=[], help="标题或简介关键词，可重复，匹配任一词即可。"
                     "Hacker News 最多查前 30 名，百度查实时榜内有名次的条目。")
    args = cli.parse_args()
    if not 1 <= args.limit <= 30:
        cli.error("--limit 须为 1 至 30 之间的整数")
    sources = list(SOURCES) if args.source == "all" else [args.source]
    result = collect(sources, args.limit, args.term)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return int(result["status"] == "error")


if __name__ == "__main__":
    raise SystemExit(main())
