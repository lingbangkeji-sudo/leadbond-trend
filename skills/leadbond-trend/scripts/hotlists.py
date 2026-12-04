"""Fetch public multi-platform hotlists as UTF-8 JSON. Python 3.9+, standard library."""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError


def _load_common():
    spec = importlib.util.spec_from_file_location("leadbond_common", Path(__file__).resolve().with_name("common.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


common = _load_common()

HN_API = "https://hacker-news.firebaseio.com/v0"
HN_FEEDS = {
    "top": ("topstories.json", "https://news.ycombinator.com/news", "Hacker News 极客榜"),
    "best": ("beststories.json", "https://news.ycombinator.com/best", "Hacker News 精选榜"),
    "new": ("newstories.json", "https://news.ycombinator.com/newest", "Hacker News 最新榜"),
    "show": ("showstories.json", "https://news.ycombinator.com/show", "Hacker News 作品秀"),
    "ask": ("askstories.json", "https://news.ycombinator.com/ask", "Hacker News 问答榜"),
}

BAIDU_URL = "https://top.baidu.com/board?tab=realtime"
V2EX_URL = "https://www.v2ex.com/api/topics/hot.json"
HF_URL = "https://huggingface.co/api/daily_papers"
LOBSTERS_URL = "https://lobste.rs/hottest.json"
JUEJIN_URL = "https://api.juejin.cn/content_api/v1/content/article_rank?category_id=1&type=hot"
TOUTIAO_URL = "https://www.toutiao.com/hot-event/hot-board/?origin=toutiao_pc"

BAIDU_TAG_MAP = {"1": "新", "2": "热", "3": "热", "4": "沸", "5": "爆"}

SOURCE_META = {
    "hackernews": {
        "name": "Hacker News 极客榜",
        "category": "tech",
        "source_url": HN_API + "/topstories.json",
        "board_url": "https://news.ycombinator.com/news",
        "metric_label": "得分",
    },
    "baidu": {
        "name": "百度实时热搜",
        "category": "cn",
        "source_url": BAIDU_URL,
        "board_url": BAIDU_URL,
        "metric_label": "热度",
    },
    "v2ex": {
        "name": "V2EX 热门讨论",
        "category": "tech",
        "source_url": V2EX_URL,
        "board_url": "https://www.v2ex.com/?tab=hot",
        "metric_label": "回复",
    },
    "huggingface": {
        "name": "Hugging Face AI论文",
        "category": "ai",
        "source_url": HF_URL,
        "board_url": "https://huggingface.co/papers",
        "metric_label": "赞同",
    },
    "lobsters": {
        "name": "Lobsters 极客社区",
        "category": "tech",
        "source_url": LOBSTERS_URL,
        "board_url": "https://lobste.rs/",
        "metric_label": "得分",
    },
    "juejin": {
        "name": "掘金技术热榜",
        "category": "tech",
        "source_url": JUEJIN_URL,
        "board_url": "https://juejin.cn/hot/articles",
        "metric_label": "热度",
    },
    "toutiao": {
        "name": "今日头条热榜",
        "category": "cn",
        "source_url": TOUTIAO_URL,
        "board_url": "https://www.toutiao.com/",
        "metric_label": "热度",
    },
}

SOURCES = {key: meta["source_url"] for key, meta in SOURCE_META.items()}
BOARDS = {key: meta["board_url"] for key, meta in SOURCE_META.items()}

PRESETS = {
    "default": ["hackernews", "baidu"],
    "all": list(SOURCE_META),
    "tech": ["hackernews", "v2ex", "lobsters", "juejin"],
    "ai": ["hackernews", "huggingface", "lobsters", "v2ex"],
    "cn": ["baidu", "toutiao", "v2ex", "juejin"],
}


def _hn_story_type(title: str) -> str:
    lower = title.casefold()
    if lower.startswith("show hn:"):
        return "show"
    if lower.startswith("ask hn:"):
        return "ask"
    if lower.startswith("launch hn:"):
        return "launch"
    return "story"


def read_hn_item(rank: int, item_id: int, deadline: float) -> dict:
    item = common.fetch_json(
        f"{HN_API}/item/{item_id}.json",
        deadline=deadline,
        timeout=8.0,
        max_bytes=256_000,
        allowed_hosts={"hacker-news.firebaseio.com"},
    )
    if (
        not isinstance(item, dict)
        or item.get("id") != item_id
        or item.get("deleted")
        or item.get("dead")
        or not isinstance(item.get("title"), str)
        or not item["title"].strip()
    ):
        raise ValueError("Hacker News 条目不可读")
    title = item["title"].strip()
    discussion = f"https://news.ycombinator.com/item?id={item_id}"
    url = common.web_url(item.get("url")) or discussion
    score = common.safe_int(item.get("score"))
    comments = common.safe_int(item.get("descendants"))
    row = {
        "rank": rank,
        "id": str(item_id),
        "title": title,
        "url": url,
        "discussion_url": discussion,
        "domain": common.extract_domain(url),
        "story_type": _hn_story_type(title),
        "metrics": {},
    }
    if score is not None:
        row["score"] = score
        row["metrics"]["score"] = score
    if comments is not None:
        row["comments"] = comments
        row["metrics"]["comments"] = comments
    if isinstance(item.get("by"), str) and item["by"].strip():
        row["author"] = item["by"].strip()
    published = common.unix_to_iso(item.get("time"))
    if published:
        row["published_at"] = published
    return row


def fetch_hackernews(deadline: float, limit: int, filtered: bool, feed: str = "top"):
    endpoint, _, _ = HN_FEEDS[feed]
    ids = common.fetch_json(
        f"{HN_API}/{endpoint}",
        deadline=deadline,
        timeout=10.0,
        max_bytes=256_000,
        allowed_hosts={"hacker-news.firebaseio.com"},
    )
    if not isinstance(ids, list) or not ids:
        raise ValueError("无法识别 Hacker News 官方榜单")
    cap = 50 if filtered else max(limit, 30)
    front_page = ids[: min(cap, len(ids))]
    if any(type(i) is not int or i < 1 for i in front_page) or len(set(front_page)) != len(front_page):
        raise ValueError("Hacker News 官方榜单包含无效或重复的条目编号")
    selected = front_page if filtered else front_page[:limit]
    rows, missing = [], []
    with ThreadPoolExecutor(max_workers=min(10, max(1, len(selected)))) as pool:
        pending = [
            pool.submit(read_hn_item, rank, item_id, deadline)
            for rank, item_id in enumerate(selected, 1)
        ]
        for rank, future in enumerate(pending, 1):
            try:
                rows.append(future.result())
            except common.NETWORK_ERRORS + (ValueError, json.JSONDecodeError):
                missing.append(rank)
    return rows, missing, len(front_page)


def parse_baidu_html(page: str):
    marker = re.search(r"<!--\s*s-data:(.*?)-->", page, re.S)
    if marker is None:
        raise ValueError("百度热搜页面未返回榜单数据")
    state = json.loads(marker[1])
    try:
        if state["tab"] != "realtime":
            raise ValueError("百度返回的页面不是实时热搜榜")
        cards = [
            c
            for c in state["data"]["cards"]
            if c.get("component") == "rankList" and c.get("typeName") == "realtime"
        ]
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
            continue
        index = item.get("index")
        if type(index) is not int or index < 0 or index + 1 in ranks:
            raise ValueError("百度热搜榜包含无效或重复的名次")
        rank = index + 1
        ranks.add(rank)
        title = item.get("word")
        url = common.web_url(item.get("url"))
        if not isinstance(title, str) or not title.strip() or not url:
            missing.append(rank)
            continue
        row: dict = {"rank": rank, "title": title.strip(), "url": url, "metrics": {}}
        if isinstance(item.get("desc"), str) and item["desc"].strip():
            row["description"] = common.clean_snippet(item["desc"], 240)
        hot_score = common.safe_int(item.get("hotScore"))
        if hot_score is not None:
            row["hot_score"] = hot_score
            row["metrics"]["hot_score"] = hot_score
        raw_tag = str(item.get("hotTag") or "").strip()
        if raw_tag in BAIDU_TAG_MAP:
            row["hot_tag"] = BAIDU_TAG_MAP[raw_tag]
            row["tags"] = [BAIDU_TAG_MAP[raw_tag]]
        hot_change = item.get("hotChange")
        if isinstance(hot_change, str) and hot_change in {"up", "down", "same"}:
            row["hot_change"] = hot_change
        rows.append(row)
    if not ranks:
        raise ValueError("百度未返回有名次的实时热搜条目")
    return sorted(rows, key=lambda r: r["rank"]), missing, len(ranks)


def fetch_baidu(deadline: float):
    page = common.fetch_text(
        BAIDU_URL,
        deadline=deadline,
        timeout=12.0,
        max_bytes=2_500_000,
        allowed_hosts={"top.baidu.com"},
    )
    return parse_baidu_html(page)


def parse_v2ex_payload(data) -> tuple[list[dict], list[int], int]:
    if not isinstance(data, list) or not data:
        raise ValueError("无法识别 V2EX 热门榜单")
    rows, missing = [], []
    for rank, item in enumerate(data, 1):
        if not isinstance(item, dict):
            missing.append(rank)
            continue
        title = item.get("title")
        url = common.web_url(item.get("url"))
        if not isinstance(title, str) or not title.strip() or not url:
            missing.append(rank)
            continue
        row: dict = {"rank": rank, "title": title.strip(), "url": url, "metrics": {}}
        if item.get("id") is not None:
            row["id"] = str(item["id"])
        replies = common.safe_int(item.get("replies"))
        if replies is not None:
            row["replies"] = replies
            row["metrics"]["replies"] = replies
        node = item.get("node") if isinstance(item.get("node"), dict) else {}
        node_title = node.get("title") if isinstance(node.get("title"), str) else None
        node_name = node.get("name") if isinstance(node.get("name"), str) else None
        if node_title:
            row["node"] = node_title
            row["tags"] = [t for t in (node_title, node_name) if t]
        member = item.get("member") if isinstance(item.get("member"), dict) else {}
        if isinstance(member.get("username"), str) and member["username"].strip():
            row["author"] = member["username"].strip()
        published = common.unix_to_iso(item.get("created"))
        if published:
            row["published_at"] = published
        snippet = common.clean_snippet(item.get("content"), 220)
        if snippet:
            row["description"] = snippet
        rows.append(row)
    return rows, missing, len(data)


def fetch_v2ex(deadline: float):
    data = common.fetch_json(
        V2EX_URL,
        deadline=deadline,
        timeout=12.0,
        max_bytes=1_500_000,
        allowed_hosts={"www.v2ex.com", "v2ex.com"},
    )
    return parse_v2ex_payload(data)


def parse_huggingface_payload(data) -> tuple[list[dict], list[int], int]:
    if not isinstance(data, list) or not data:
        raise ValueError("无法识别 Hugging Face Daily Papers 榜单")
    rows, missing = [], []
    for rank, item in enumerate(data, 1):
        if not isinstance(item, dict):
            missing.append(rank)
            continue
        paper = item.get("paper") if isinstance(item.get("paper"), dict) else {}
        title = item.get("title") or paper.get("title")
        paper_id = paper.get("id")
        if not isinstance(title, str) or not title.strip() or not isinstance(paper_id, str) or not paper_id.strip():
            missing.append(rank)
            continue
        paper_id = paper_id.strip()
        hf_url = f"https://huggingface.co/papers/{paper_id}"
        row: dict = {
            "rank": rank,
            "id": paper_id,
            "title": " ".join(title.split()),
            "url": hf_url,
            "arxiv_url": f"https://arxiv.org/abs/{paper_id}",
            "metrics": {},
        }
        desc = common.clean_snippet(paper.get("ai_summary") or item.get("summary") or paper.get("summary"), 260)
        if desc:
            row["description"] = desc
        upvotes = common.safe_int(paper.get("upvotes"))
        if upvotes is not None:
            row["upvotes"] = upvotes
            row["metrics"]["upvotes"] = upvotes
        comments = common.safe_int(item.get("numComments"))
        if comments is not None:
            row["comments"] = comments
            row["metrics"]["comments"] = comments
        gh_repo = common.web_url(paper.get("githubRepo"))
        if gh_repo:
            row["github_repo"] = gh_repo
        gh_stars = common.safe_int(paper.get("githubStars"))
        if gh_stars is not None:
            row["github_stars"] = gh_stars
            row["metrics"]["github_stars"] = gh_stars
        org = item.get("organization") or paper.get("organization")
        if isinstance(org, dict):
            org_name = org.get("fullname") or org.get("name")
            if isinstance(org_name, str) and org_name.strip():
                row["organization"] = org_name.strip()
        published = item.get("publishedAt") or paper.get("publishedAt")
        if isinstance(published, str) and published.strip():
            row["published_at"] = published.strip()
        keywords = paper.get("ai_keywords")
        if isinstance(keywords, list):
            tags = [str(k).strip() for k in keywords if isinstance(k, str) and k.strip()][:6]
            if tags:
                row["tags"] = tags
        rows.append(row)
    return rows, missing, len(data)


def fetch_huggingface(deadline: float):
    data = common.fetch_json(
        HF_URL,
        deadline=deadline,
        timeout=20.0,
        max_bytes=4_000_000,
        allowed_hosts={"huggingface.co"},
    )
    return parse_huggingface_payload(data)


def parse_lobsters_payload(data) -> tuple[list[dict], list[int], int]:
    if not isinstance(data, list) or not data:
        raise ValueError("无法识别 Lobsters 热门榜单")
    rows, missing = [], []
    for rank, item in enumerate(data, 1):
        if not isinstance(item, dict):
            missing.append(rank)
            continue
        title = item.get("title")
        discussion = common.web_url(item.get("comments_url") or item.get("short_id_url"))
        url = common.web_url(item.get("url")) or discussion
        if not isinstance(title, str) or not title.strip() or not url:
            missing.append(rank)
            continue
        row: dict = {
            "rank": rank,
            "title": title.strip(),
            "url": url,
            "domain": common.extract_domain(url),
            "metrics": {},
        }
        if item.get("short_id"):
            row["id"] = str(item["short_id"])
        if discussion:
            row["discussion_url"] = discussion
        score = common.safe_int(item.get("score"))
        if score is not None:
            row["score"] = score
            row["metrics"]["score"] = score
        comments = common.safe_int(item.get("comment_count"))
        if comments is not None:
            row["comments"] = comments
            row["metrics"]["comments"] = comments
        if isinstance(item.get("submitter_user"), str) and item["submitter_user"].strip():
            row["author"] = item["submitter_user"].strip()
        if isinstance(item.get("created_at"), str) and item["created_at"].strip():
            row["published_at"] = item["created_at"].strip()
        tags = item.get("tags")
        if isinstance(tags, list):
            clean_tags = [str(t).strip() for t in tags if isinstance(t, str) and t.strip()]
            if clean_tags:
                row["tags"] = clean_tags
        desc = common.clean_snippet(item.get("description_plain"), 220)
        if desc:
            row["description"] = desc
        rows.append(row)
    return rows, missing, len(data)


def fetch_lobsters(deadline: float):
    data = common.fetch_json(
        LOBSTERS_URL,
        deadline=deadline,
        timeout=15.0,
        max_bytes=1_500_000,
        allowed_hosts={"lobste.rs"},
    )
    return parse_lobsters_payload(data)


def parse_juejin_payload(data) -> tuple[list[dict], list[int], int]:
    if not isinstance(data, dict) or data.get("err_no") != 0 or not isinstance(data.get("data"), list):
        raise ValueError("无法识别掘金热榜数据")
    items = data["data"]
    if not items:
        raise ValueError("掘金热榜返回空列表")
    rows, missing = [], []
    for rank, item in enumerate(items, 1):
        if not isinstance(item, dict):
            missing.append(rank)
            continue
        content = item.get("content") if isinstance(item.get("content"), dict) else {}
        counter = item.get("content_counter") if isinstance(item.get("content_counter"), dict) else {}
        author = item.get("author") if isinstance(item.get("author"), dict) else {}
        title = content.get("title")
        cid = content.get("content_id")
        if not isinstance(title, str) or not title.strip() or not cid:
            missing.append(rank)
            continue
        row: dict = {
            "rank": rank,
            "id": str(cid),
            "title": title.strip(),
            "url": f"https://juejin.cn/post/{cid}",
            "metrics": {},
        }
        brief = common.clean_snippet(content.get("brief"), 220)
        if brief:
            row["description"] = brief
        for src_key, dst_key in (
            ("hot_rank", "hot_rank"),
            ("view", "views"),
            ("like", "likes"),
            ("collect", "collects"),
            ("comment_count", "comments"),
        ):
            val = common.safe_int(counter.get(src_key))
            if val is not None:
                row[dst_key] = val
                row["metrics"][dst_key] = val
        author_name = author.get("name") or author.get("user_name")
        if isinstance(author_name, str) and author_name.strip():
            row["author"] = author_name.strip()
        ctime = common.safe_int(content.get("ctime"))
        if ctime and ctime > 0:
            published = common.unix_to_iso(ctime)
            if published:
                row["published_at"] = published
        rows.append(row)
    return rows, missing, len(items)


def fetch_juejin(deadline: float):
    data = common.fetch_json(
        JUEJIN_URL,
        deadline=deadline,
        timeout=12.0,
        max_bytes=2_000_000,
        allowed_hosts={"api.juejin.cn"},
    )
    return parse_juejin_payload(data)


def parse_toutiao_payload(data) -> tuple[list[dict], list[int], int]:
    if not isinstance(data, dict) or not isinstance(data.get("data"), list) or not data["data"]:
        raise ValueError("无法识别今日头条热榜数据")
    items = data["data"]
    rows, missing = [], []
    for rank, item in enumerate(items, 1):
        if not isinstance(item, dict):
            missing.append(rank)
            continue
        title = item.get("Title")
        url = common.web_url(item.get("Url"))
        if not isinstance(title, str) or not title.strip() or not url:
            missing.append(rank)
            continue
        cid = item.get("ClusterIdStr") or item.get("ClusterId")
        row: dict = {"rank": rank, "title": title.strip(), "url": url, "metrics": {}}
        if cid:
            row["id"] = str(cid)
            row["clean_url"] = f"https://www.toutiao.com/trending/{cid}/"
        hot_val = common.safe_int(item.get("HotValue"))
        if hot_val is not None:
            row["hot_score"] = hot_val
            row["metrics"]["hot_score"] = hot_val
        label = item.get("LabelDesc") or item.get("Label")
        if isinstance(label, str) and label.strip():
            row["hot_tag"] = label.strip()
            row["tags"] = [label.strip()]
        rows.append(row)
    return rows, missing, len(items)


def fetch_toutiao(deadline: float):
    data = common.fetch_json(
        TOUTIAO_URL,
        deadline=deadline,
        timeout=12.0,
        max_bytes=2_000_000,
        allowed_hosts={"www.toutiao.com", "toutiao.com"},
    )
    return parse_toutiao_payload(data)


def source_result(
    source: str,
    limit: int,
    include_patterns,
    exclude_patterns=None,
    *,
    match_mode: str = "any",
    hn_feed: str = "top",
    timeout: float = 28.0,
) -> dict:
    meta = SOURCE_META[source]
    source_url = meta["source_url"]
    board_url = meta["board_url"]
    source_name = meta["name"]
    if source == "hackernews":
        endpoint, board_url, source_name = HN_FEEDS[hn_feed]
        source_url = f"{HN_API}/{endpoint}"

    result: dict = {
        "source_name": source_name,
        "category": meta["category"],
        "metric_label": meta["metric_label"],
        "source_url": source_url,
        "board_url": board_url,
        "fetched_at": None,
        "latency_ms": None,
        "status": "error",
        "board_count": None,
        "scanned_count": 0,
        "matched_count": 0,
        "entries": [],
    }
    t0 = time.monotonic()
    deadline = t0 + timeout
    filtered = bool(include_patterns or exclude_patterns)
    try:
        if source == "hackernews":
            rows, missing, count = fetch_hackernews(deadline, limit, filtered, feed=hn_feed)
        elif source == "baidu":
            rows, missing, count = fetch_baidu(deadline)
        elif source == "v2ex":
            rows, missing, count = fetch_v2ex(deadline)
        elif source == "huggingface":
            rows, missing, count = fetch_huggingface(deadline)
        elif source == "lobsters":
            rows, missing, count = fetch_lobsters(deadline)
        elif source == "juejin":
            rows, missing, count = fetch_juejin(deadline)
        elif source == "toutiao":
            rows, missing, count = fetch_toutiao(deadline)
        else:
            raise ValueError(f"未知来源：{source}")
    except HTTPError as exc:
        result["latency_ms"] = int((time.monotonic() - t0) * 1000)
        result["error"] = f"官方来源返回 HTTP {exc.code}"
        return result
    except common.NETWORK_ERRORS:
        result["latency_ms"] = int((time.monotonic() - t0) * 1000)
        result["error"] = "暂时无法连接官方来源"
        return result
    except (UnicodeError, json.JSONDecodeError):
        result["latency_ms"] = int((time.monotonic() - t0) * 1000)
        result["error"] = "官方来源返回了无法识别的内容"
        return result
    except ValueError as exc:
        result["latency_ms"] = int((time.monotonic() - t0) * 1000)
        result["error"] = str(exc)
        return result

    result["latency_ms"] = int((time.monotonic() - t0) * 1000)
    result.update(board_count=count, scanned_count=len(rows) + len(missing))
    if missing:
        result.update(
            unavailable_ranks=missing,
            error="部分名次暂时无法读取" if rows else "这些名次均无法读取",
        )
    if not rows:
        return result

    found = []
    for row in rows:
        fields = [
            row.get("title", ""),
            row.get("description", ""),
            " ".join(row.get("tags", [])) if isinstance(row.get("tags"), list) else "",
            row.get("node", ""),
            row.get("organization", ""),
        ]
        ok, matched = common.match_fields(fields, include_patterns, exclude_patterns, match_mode=match_mode)
        if ok:
            out_row = dict(row, matched_terms=matched) if include_patterns else dict(row)
            found.append(out_row)

    result.update(
        status="partial" if missing else "ok",
        matched_count=len(found),
        entries=found[:limit],
        fetched_at=common.utc_now_iso(),
    )
    return result


def resolve_sources(spec: str) -> list[str]:
    tokens = [part.strip().lower() for part in spec.split(",") if part.strip()]
    if not tokens:
        return list(PRESETS["default"])
    resolved: list[str] = []
    for token in tokens:
        if token in PRESETS:
            for item in PRESETS[token]:
                if item not in resolved:
                    resolved.append(item)
        elif token in SOURCE_META:
            if token not in resolved:
                resolved.append(token)
        else:
            valid = ", ".join([*PRESETS, *SOURCE_META])
            raise ValueError(f"不支持的来源或预设 '{token}'，可选：{valid}")
    return resolved


def collect(
    sources: list[str],
    limit: int,
    terms: list[str],
    excluded: list[str] | None = None,
    *,
    match_mode: str = "any",
    hn_feed: str = "top",
) -> dict:
    include_patterns = common.term_patterns(terms)
    exclude_patterns = common.term_patterns(excluded or [])
    with ThreadPoolExecutor(max_workers=max(1, len(sources))) as pool:
        pending = {
            s: pool.submit(
                source_result,
                s,
                limit,
                include_patterns,
                exclude_patterns,
                match_mode=match_mode,
                hn_feed=hn_feed,
            )
            for s in sources
        }
        results = {s: f.result() for s, f in pending.items()}
    statuses = {v["status"] for v in results.values()}
    overall = next(iter(statuses)) if len(statuses) == 1 else "partial"
    return {"status": overall, "sources": results}


def main() -> int:
    cli = argparse.ArgumentParser(
        description="读取多平台公开热榜（Hacker News/百度/V2EX/Hugging Face/Lobsters/掘金/今日头条），输出 JSON。"
    )
    cli.add_argument(
        "--source",
        default="default",
        help=(
            "来源或预设，支持逗号分隔。预设：default(HN+百度)、all(全部7源)、tech、ai、cn；"
            "单源：hackernews, baidu, v2ex, huggingface, lobsters, juejin, toutiao"
        ),
    )
    cli.add_argument("--hn-feed", choices=list(HN_FEEDS), default="top", help="Hacker News 板块，默认 top")
    cli.add_argument("--limit", type=int, default=10, help="每个来源最多显示 1 至 50 条，默认 10")
    cli.add_argument("--term", action="append", default=[], help="包含关键词，可重复")
    cli.add_argument("--exclude", action="append", default=[], help="排除关键词，可重复，排除优先")
    cli.add_argument("--match-mode", choices=["any", "all"], default="any", help="多关键词匹配模式：any(任一) 或 all(全部)")
    args = cli.parse_args()
    if not 1 <= args.limit <= 50:
        cli.error("--limit 须为 1 至 50 之间的整数")
    try:
        sources = resolve_sources(args.source)
    except ValueError as exc:
        cli.error(str(exc))
    result = collect(
        sources,
        args.limit,
        args.term,
        args.exclude,
        match_mode=args.match_mode,
        hn_feed=args.hn_feed,
    )
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return int(result["status"] == "error")


if __name__ == "__main__":
    raise SystemExit(main())
