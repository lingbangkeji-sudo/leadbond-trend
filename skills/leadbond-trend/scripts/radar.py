"""LeadBondTrend unified multi-platform trend radar, overlap detector & diff engine.

Python 3.9+, standard library only.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def _load_sibling(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().with_name(filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


common = _load_sibling("leadbond_common", "common.py")
trending = _load_sibling("leadbond_trending", "trending.py")
hotlists = _load_sibling("leadbond_hotlists", "hotlists.py")
localize = _load_sibling("leadbond_localize", "localize.py")

ALL_SOURCES = ("github", *hotlists.SOURCE_META.keys())

RADAR_PRESETS = {
    "default": ["github", "hackernews", "baidu"],
    "all": list(ALL_SOURCES),
    "tech": ["github", "hackernews", "v2ex", "lobsters", "juejin"],
    "ai": ["github", "huggingface", "hackernews", "lobsters", "v2ex"],
    "cn": ["baidu", "toutiao", "v2ex", "juejin"],
}

SOURCE_DISPLAY = {
    "github": {"name": "GitHub 开源热榜", "category": "code", "metric_label": "星标"},
    **{k: {"name": v["name"], "category": v["category"], "metric_label": v["metric_label"]} for k, v in hotlists.SOURCE_META.items()},
}

# Bilingual entity aliases so Chinese hotlists and English tech boards can resonate automatically.
BILINGUAL_ALIASES: dict[str, tuple[str, list[str]]] = {
    "ai": ("AI / 人工智能", ["ai", "人工智能", "aigc"]),
    "llm": ("LLM / 大模型", ["llm", "llms", "大模型", "大语言模型"]),
    "agent": ("Agent / 智能体", ["agent", "agents", "智能体", "ai agent"]),
    "openai": ("OpenAI", ["openai", "chatgpt", "gpt-4", "gpt-5", "gpt4", "gpt5", "sora"]),
    "claude": ("Claude / Anthropic", ["claude", "anthropic"]),
    "gemini": ("Gemini / 谷歌", ["gemini"]),
    "google": ("Google / 谷歌", ["google", "谷歌"]),
    "deepseek": ("DeepSeek", ["deepseek", "深度求索"]),
    "qwen": ("Qwen / 通义千问", ["qwen", "通义千问", "千问"]),
    "llama": ("Llama / Meta", ["llama"]),
    "nvidia": ("NVIDIA / 英伟达", ["nvidia", "英伟达", "cuda"]),
    "apple": ("Apple / 苹果", ["apple", "苹果", "iphone", "macos", "ios"]),
    "microsoft": ("Microsoft / 微软", ["microsoft", "微软", "azure"]),
    "tesla": ("Tesla / 特斯拉", ["tesla", "特斯拉", "马斯克", "musk"]),
    "huawei": ("Huawei / 华为", ["huawei", "华为", "鸿蒙", "harmonyos"]),
    "alibaba": ("Alibaba / 阿里", ["alibaba", "阿里", "阿里云"]),
    "tencent": ("Tencent / 腾讯", ["tencent", "腾讯"]),
    "bytedance": ("ByteDance / 字节", ["bytedance", "字节", "字节跳动", "豆包", "doubao"]),
    "mcp": ("MCP", ["mcp"]),
    "rust": ("Rust", ["rust"]),
    "python": ("Python", ["python"]),
    "linux": ("Linux", ["linux"]),
    "docker": ("Docker", ["docker"]),
    "kubernetes": ("Kubernetes / K8s", ["kubernetes", "k8s"]),
    "cursor": ("Cursor", ["cursor"]),
    "codex": ("Codex", ["codex"]),
    "robot": ("Robotics / 机器人", ["robot", "robotics", "机器人", "人形机器人"]),
    "chip": ("Chip / 芯片", ["芯片", "半导体", "gpu", "npu"]),
    "video": ("AI Video / 视频生成", ["视频生成", "diffusion", "video generation"]),
    "quantum": ("Quantum / 量子计算", ["quantum", "量子", "量子计算"]),
    "crypto": ("Crypto / 比特币", ["bitcoin", "crypto", "比特币", "加密货币"]),
    "game": ("Gaming / 游戏", ["steam", "游戏"]),
}

EN_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "your", "have", "are", "was", "were",
    "not", "but", "you", "all", "can", "had", "her", "one", "our", "out", "day", "get", "has",
    "him", "his", "how", "man", "new", "now", "old", "see", "two", "way", "who", "its", "use",
    "using", "used", "into", "over", "after", "about", "more", "than", "when", "what", "why",
    "where", "which", "will", "just", "make", "made", "most", "some", "very", "also", "back",
    "been", "being", "both", "come", "could", "does", "done", "each", "even", "first", "good",
    "great", "here", "high", "know", "last", "like", "long", "look", "many", "much", "need",
    "next", "only", "other", "part", "real", "same", "should", "still", "such", "take", "them",
    "then", "there", "these", "they", "think", "those", "through", "time", "under", "want",
    "well", "work", "world", "would", "year", "years", "show", "ask", "launch", "open", "source",
    "code", "tool", "tools", "app", "apps", "web", "data", "fast", "simple", "free", "best",
    "build", "building", "built", "based", "via", "per", "pre", "non", "anti", "multi", "auto",
    "full", "self", "local", "cloud", "system", "systems", "model", "models", "framework",
    "library", "server", "client", "engine", "platform", "service", "project", "projects",
    "github", "repo", "release", "update", "version", "guide", "awesome", "list", "paper",
    "papers", "review", "study", "analysis", "report", "news", "post", "blog", "com", "org",
    "net", "http", "https", "www", "html", "json", "api", "cli", "sdk", "ui", "ux", "dev",
    "test", "testing", "support", "modern", "lightweight", "powerful", "easy", "better",
    "large", "scale", "small", "tiny", "mini", "pro", "max", "ultra", "plus", "core", "hub",
    "studio", "lab", "labs", "kit", "box", "flow", "craft", "run", "runner", "manager",
    "written", "powered", "native", "cross", "high-performance", "performance", "production",
}

CJK_STOPWORDS = {
    "什么", "怎么", "为什么", "如何", "哪些", "这个", "那个", "一个", "我们", "你们", "他们",
    "自己", "可以", "可能", "已经", "正在", "即将", "最新", "今日", "今天", "昨天", "今年",
    "回应", "发布", "曝光", "宣布", "正式", "首次", "再次", "持续", "全面", "重大", "重要",
    "热搜", "话题", "事件", "消息", "新闻", "报道", "网友", "大家", "问题", "原因", "情况",
    "方式", "方法", "指南", "教程", "分享", "推荐", "总结", "经验", "实测", "体验", "分析",
    "开源", "项目", "工具", "平台", "系统", "技术", "开发", "使用", "实现", "支持", "提供",
    "中国", "全球", "国内", "世界", "市场", "公司", "企业", "行业", "用户", "工作", "生活",
    "视频", "图片", "文字", "内容", "产品", "服务", "功能", "升级", "更新", "版本", "设计",
}

EN_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9+#])([A-Za-z][A-Za-z0-9+#.-]{1,22})(?![A-Za-z0-9+#])")
CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]{2,}")


def resolve_sources(spec: str) -> list[str]:
    tokens = [part.strip().lower() for part in spec.split(",") if part.strip()]
    if not tokens:
        return list(RADAR_PRESETS["default"])
    resolved: list[str] = []
    for token in tokens:
        if token in RADAR_PRESETS:
            for item in RADAR_PRESETS[token]:
                if item not in resolved:
                    resolved.append(item)
        elif token in ALL_SOURCES:
            if token not in resolved:
                resolved.append(token)
        else:
            valid = ", ".join([*RADAR_PRESETS, *ALL_SOURCES])
            raise ValueError(f"不支持的来源或预设 '{token}'，可选：{valid}")
    return resolved


def _normalize_github_source(raw: dict, periods: list[str], limit: int) -> dict:
    period_meta = raw.get("periods", {})
    primary_period = periods[0] if periods else "daily"
    fetched_times = [p.get("fetched_at") for p in period_meta.values() if p.get("fetched_at")]
    latencies = [p.get("latency_ms") for p in period_meta.values() if isinstance(p.get("latency_ms"), int)]
    board_counts = [p.get("count") for p in period_meta.values() if isinstance(p.get("count"), int)]
    errors = {k: v["error"] for k, v in period_meta.items() if "error" in v}

    entries = []
    for idx, repo in enumerate(raw.get("repositories", [])[:limit], 1):
        rankings = repo.get("rankings") or []
        best_rank_obj = next((r for r in rankings if r.get("period") == primary_period), rankings[0] if rankings else {})
        rank = best_rank_obj.get("rank", idx)
        stars_gained = best_rank_obj.get("stars_gained")
        owner = repo["name"].split("/", 1)[0] if "/" in repo.get("name", "") else None
        metrics = {}
        if repo.get("stars") is not None:
            metrics["stars"] = repo["stars"]
        if repo.get("forks") is not None:
            metrics["forks"] = repo["forks"]
        if stars_gained is not None:
            metrics["stars_gained"] = stars_gained
        entry = {
            "entry_key": f"github:{repo['name'].casefold()}",
            "source_id": "github",
            "rank": rank,
            "title": repo["name"],
            "url": repo["url"],
            "description": repo.get("description") or "",
            "language": repo.get("language"),
            "tags": [repo["language"]] if repo.get("language") else [],
            "author": owner,
            "published_at": None,
            "primary_metric": repo.get("stars"),
            "primary_metric_label": "星标",
            "secondary_metric": stars_gained,
            "secondary_metric_label": f"新增星标/{localize.PERIOD_ZH.get(primary_period, primary_period)}",
            "metrics": metrics,
            "rankings": rankings,
        }
        if "matched_terms" in repo:
            entry["matched_terms"] = repo["matched_terms"]
        entries.append(entry)

    first_url = period_meta.get(primary_period, {}).get("source_url") or trending.board_url(primary_period)
    result = {
        "source_id": "github",
        "source_name": "GitHub 开源热榜",
        "category": "code",
        "metric_label": "星标",
        "source_url": first_url,
        "board_url": first_url,
        "fetched_at": fetched_times[0] if fetched_times else None,
        "latency_ms": max(latencies) if latencies else None,
        "status": raw.get("status", "error"),
        "board_count": sum(board_counts) if board_counts else None,
        "scanned_count": raw.get("total_unique", 0),
        "matched_count": raw.get("matched_count", len(entries)),
        "periods": period_meta,
        "entries": entries,
    }
    if errors:
        result["error"] = "; ".join(f"{k}: {v}" for k, v in errors.items())
    return result


def _entry_key_for_hotlist(source_id: str, row: dict) -> str:
    if row.get("id"):
        return f"{source_id}:{row['id']}"
    return f"{source_id}:{common.normalize(row.get('title', '')).strip()}"


def _primary_metric_for_hotlist(source_id: str, row: dict) -> tuple[int | None, str]:
    mapping = {
        "hackernews": ("score", "得分"),
        "baidu": ("hot_score", "热度"),
        "v2ex": ("replies", "回复"),
        "huggingface": ("upvotes", "赞同"),
        "lobsters": ("score", "得分"),
        "juejin": ("hot_rank", "热度"),
        "toutiao": ("hot_score", "热度"),
    }
    field, label = mapping.get(source_id, ("score", "热度"))
    val = row.get(field)
    if val is None and isinstance(row.get("metrics"), dict):
        val = row["metrics"].get(field)
    return val, label


def _normalize_hotlist_source(source_id: str, raw: dict) -> dict:
    entries = []
    for row in raw.get("entries", []):
        pm_val, pm_label = _primary_metric_for_hotlist(source_id, row)
        entry = {
            "entry_key": _entry_key_for_hotlist(source_id, row),
            "source_id": source_id,
            "rank": row.get("rank"),
            "title": row.get("title", ""),
            "url": row.get("url", ""),
            "discussion_url": row.get("discussion_url"),
            "description": row.get("description", ""),
            "domain": row.get("domain"),
            "tags": row.get("tags") or [],
            "hot_tag": row.get("hot_tag"),
            "hot_change": row.get("hot_change"),
            "author": row.get("author"),
            "published_at": row.get("published_at"),
            "primary_metric": pm_val,
            "primary_metric_label": pm_label,
            "metrics": row.get("metrics") or {},
        }
        for extra in ("arxiv_url", "github_repo", "github_stars", "organization", "node", "story_type", "clean_url"):
            if extra in row and row[extra] is not None:
                entry[extra] = row[extra]
        if "matched_terms" in row:
            entry["matched_terms"] = row["matched_terms"]
        entries.append(entry)

    out = {
        "source_id": source_id,
        "source_name": raw.get("source_name") or SOURCE_DISPLAY[source_id]["name"],
        "category": raw.get("category") or SOURCE_DISPLAY[source_id]["category"],
        "metric_label": raw.get("metric_label") or SOURCE_DISPLAY[source_id]["metric_label"],
        "source_url": raw.get("source_url"),
        "board_url": raw.get("board_url"),
        "fetched_at": raw.get("fetched_at"),
        "latency_ms": raw.get("latency_ms"),
        "status": raw.get("status", "error"),
        "board_count": raw.get("board_count"),
        "scanned_count": raw.get("scanned_count", 0),
        "matched_count": raw.get("matched_count", len(entries)),
        "entries": entries,
    }
    if "unavailable_ranks" in raw:
        out["unavailable_ranks"] = raw["unavailable_ranks"]
    if "error" in raw:
        out["error"] = raw["error"]
    return out


def _extract_entry_signals(entry: dict) -> dict[str, str]:
    """Return {canonical_key: display_label} signals extracted from an entry."""
    title = entry.get("title") or ""
    desc = entry.get("description") or ""
    tags = " ".join(entry.get("tags") or [])
    combined = f"{title} {tags} {desc[:120]}"
    norm = common.normalize(combined)
    signals: dict[str, str] = {}

    # 1. Bilingual curated aliases (strongest cross-language bridge)
    for key, (label, variants) in BILINGUAL_ALIASES.items():
        for variant in variants:
            v = common.normalize(variant)
            if re.match(r"^[a-z0-9+#.-]+$", v):
                pat = rf"(?<![a-z0-9+#]){re.escape(v)}(?![a-z0-9+#])"
                if re.search(pat, norm):
                    signals[f"alias:{key}"] = label
                    break
            else:
                if v in norm:
                    signals[f"alias:{key}"] = label
                    break

    # 2. English distinctive tokens (from title + tags only to stay high-precision)
    title_tags = f"{title} {tags}"
    for m in EN_TOKEN_RE.finditer(title_tags):
        raw_tok = m.group(1).strip(".-")
        low = raw_tok.casefold()
        if len(low) < 3 or low in EN_STOPWORDS or low.isdigit():
            continue
        # Skip if already represented by an alias variant
        if any(low in variants for _, variants in BILINGUAL_ALIASES.values()):
            continue
        signals[f"en:{low}"] = raw_tok

    # 3. CJK meaningful 2-4 char chunks (from title only for precision)
    for run in CJK_RUN_RE.findall(title):
        if len(run) <= 4:
            if run not in CJK_STOPWORDS:
                signals[f"zh:{run}"] = run
        else:
            for size in (3, 2):
                for i in range(0, len(run) - size + 1):
                    chunk = run[i : i + size]
                    if chunk not in CJK_STOPWORDS:
                        signals[f"zh:{chunk}"] = chunk

    return signals


def detect_overlaps(sources: dict[str, dict], max_topics: int = 12) -> list[dict]:
    """Detect candidate topics resonating across at least two distinct platforms."""
    token_buckets: dict[str, list[tuple[str, str, dict]]] = defaultdict(list)
    token_labels: dict[str, Counter] = defaultdict(Counter)

    for source_id, src in sources.items():
        if src.get("status") == "error":
            continue
        src_name = src.get("source_name") or source_id
        for entry in src.get("entries", []):
            signals = _extract_entry_signals(entry)
            for key, label in signals.items():
                token_buckets[key].append((source_id, src_name, entry))
                token_labels[key][label] += 1

    candidates = []
    for key, hits in token_buckets.items():
        platforms = sorted({sid for sid, _, _ in hits})
        if len(platforms) < 2:
            continue
        # Deduplicate entries by entry_key
        unique_hits = []
        seen_keys = set()
        for sid, sname, entry in hits:
            ek = entry.get("entry_key") or f"{sid}:{entry.get('title')}"
            if ek not in seen_keys:
                seen_keys.add(ek)
                unique_hits.append((sid, sname, entry))
        # Avoid overly generic 2-char CJK tokens that fire on 15+ unrelated headlines
        if key.startswith("zh:") and len(key) <= 5 and len(unique_hits) > 12:
            continue
        label = token_labels[key].most_common(1)[0][0]
        specificity = 1.35 if key.startswith("alias:") else (1.15 if key.startswith("en:") else 1.0)
        raw_score = (len(platforms) * 24 + min(len(unique_hits), 10) * 4) * specificity
        resonance_score = min(100, int(round(raw_score)))
        candidates.append(
            {
                "key": key,
                "topic": label,
                "platform_count": len(platforms),
                "platforms": platforms,
                "entry_count": len(unique_hits),
                "resonance_score": resonance_score,
                "entry_key_set": frozenset(seen_keys),
                "items": [
                    {
                        "source_id": sid,
                        "source_name": sname,
                        "rank": entry.get("rank"),
                        "title": entry.get("title"),
                        "url": entry.get("url"),
                        "primary_metric": entry.get("primary_metric"),
                        "primary_metric_label": entry.get("primary_metric_label"),
                    }
                    for sid, sname, entry in unique_hits[:12]
                ],
            }
        )

    # Sort by platform coverage, resonance score, then specificity
    candidates.sort(key=lambda c: (-c["platform_count"], -c["resonance_score"], -c["entry_count"], c["topic"]))

    # Prune redundant sub-topics whose hit entries are already a subset of a stronger topic
    selected = []
    for cand in candidates:
        if any(cand["entry_key_set"].issubset(kept["entry_key_set"]) for kept in selected):
            continue
        selected.append(cand)
        if len(selected) >= max_topics:
            break

    for item in selected:
        item.pop("entry_key_set", None)
    return selected


def compute_diff(current: dict, previous: dict) -> dict:
    """Compare current radar snapshot against a previous snapshot."""
    curr_sources = current.get("sources", {})
    prev_sources = previous.get("sources", {})
    by_source: dict[str, dict] = {}
    all_movers: list[dict] = []
    totals = Counter()

    for source_id, curr_src in curr_sources.items():
        if source_id not in prev_sources:
            continue
        prev_src = prev_sources[source_id]
        if curr_src.get("status") == "error" or prev_src.get("status") == "error":
            continue

        prev_map = {e["entry_key"]: e for e in prev_src.get("entries", []) if e.get("entry_key")}
        curr_map = {e["entry_key"]: e for e in curr_src.get("entries", []) if e.get("entry_key")}

        items = []
        counts = Counter()
        for entry in curr_src.get("entries", []):
            ek = entry.get("entry_key")
            curr_rank = entry.get("rank")
            curr_metric = entry.get("primary_metric")
            prev_entry = prev_map.get(ek)
            if prev_entry is None:
                state = "new"
                prev_rank = None
                rank_delta = None
                prev_metric = None
                metric_delta = None
            else:
                prev_rank = prev_entry.get("rank")
                prev_metric = prev_entry.get("primary_metric")
                if isinstance(prev_rank, int) and isinstance(curr_rank, int):
                    rank_delta = prev_rank - curr_rank
                else:
                    rank_delta = 0
                if rank_delta > 0:
                    state = "rising"
                elif rank_delta < 0:
                    state = "falling"
                else:
                    state = "steady"
                if isinstance(curr_metric, (int, float)) and isinstance(prev_metric, (int, float)):
                    metric_delta = curr_metric - prev_metric
                else:
                    metric_delta = None

            counts[state] += 1
            totals[state] += 1
            rec = {
                "entry_key": ek,
                "source_id": source_id,
                "source_name": curr_src.get("source_name") or source_id,
                "title": entry.get("title"),
                "url": entry.get("url"),
                "state": state,
                "prev_rank": prev_rank,
                "curr_rank": curr_rank,
                "rank_delta": rank_delta,
                "prev_metric": prev_metric,
                "curr_metric": curr_metric,
                "metric_delta": metric_delta,
                "metric_label": entry.get("primary_metric_label"),
            }
            items.append(rec)
            if state in {"rising", "falling", "new"}:
                all_movers.append(rec)

        dropped = []
        for ek, prev_entry in prev_map.items():
            if ek not in curr_map:
                counts["dropped"] += 1
                totals["dropped"] += 1
                rec = {
                    "entry_key": ek,
                    "source_id": source_id,
                    "source_name": curr_src.get("source_name") or source_id,
                    "title": prev_entry.get("title"),
                    "url": prev_entry.get("url"),
                    "state": "dropped",
                    "prev_rank": prev_entry.get("rank"),
                    "curr_rank": None,
                    "rank_delta": None,
                    "prev_metric": prev_entry.get("primary_metric"),
                    "curr_metric": None,
                    "metric_delta": None,
                    "metric_label": prev_entry.get("primary_metric_label"),
                }
                dropped.append(rec)

        by_source[source_id] = {
            "source_name": curr_src.get("source_name") or source_id,
            "summary": dict(counts),
            "items": items,
            "dropped": sorted(dropped, key=lambda r: r.get("prev_rank") or 999),
        }

    # Rank top movers: rising/falling by |rank_delta|, followed by top NEW entries
    rising = sorted(
        [m for m in all_movers if m["state"] == "rising"],
        key=lambda m: (-(m["rank_delta"] or 0), m["curr_rank"] or 999),
    )
    falling = sorted(
        [m for m in all_movers if m["state"] == "falling"],
        key=lambda m: ((m["rank_delta"] or 0), m["curr_rank"] or 999),
    )
    new_entries = sorted(
        [m for m in all_movers if m["state"] == "new"],
        key=lambda m: m["curr_rank"] or 999,
    )

    return {
        "baseline_at": previous.get("generated_at"),
        "current_at": current.get("generated_at"),
        "compared_sources": list(by_source.keys()),
        "summary": {
            "new": totals["new"],
            "rising": totals["rising"],
            "falling": totals["falling"],
            "steady": totals["steady"],
            "dropped": totals["dropped"],
        },
        "top_rising": rising[:12],
        "top_falling": falling[:12],
        "top_new": new_entries[:12],
        "by_source": by_source,
    }


def compute_analytics(sources: dict[str, dict]) -> dict:
    """Compute telemetry statistics, GitHub language breakdown, and multi-period trajectories."""
    lang_counter = Counter()
    github_multi_period = []
    source_telemetry = []

    for source_id, src in sources.items():
        entries = src.get("entries", [])
        metrics = [e.get("primary_metric") for e in entries if isinstance(e.get("primary_metric"), (int, float))]
        max_m = max(metrics) if metrics else 0
        source_telemetry.append(
            {
                "source_id": source_id,
                "source_name": src.get("source_name") or source_id,
                "category": src.get("category") or "general",
                "status": src.get("status", "error"),
                "latency_ms": src.get("latency_ms") or 0,
                "scanned_count": src.get("scanned_count") or 0,
                "matched_count": src.get("matched_count") or 0,
                "returned_count": len(entries),
                "max_metric": max_m,
                "metric_label": src.get("metric_label") or "",
            }
        )
        if source_id == "github":
            for entry in entries:
                lang = entry.get("language") or "Other"
                lang_counter[lang] += 1
                rankings = entry.get("rankings") or []
                if len(rankings) >= 2:
                    period_ranks = {r["period"]: r["rank"] for r in rankings if r.get("period")}
                    period_gains = {r["period"]: r.get("stars_gained") for r in rankings if r.get("period")}
                    github_multi_period.append(
                        {
                            "title": entry["title"],
                            "url": entry["url"],
                            "language": entry.get("language"),
                            "stars": entry.get("primary_metric"),
                            "period_ranks": period_ranks,
                            "period_gains": period_gains,
                        }
                    )

    language_breakdown = [{"language": lang, "count": cnt} for lang, cnt in lang_counter.most_common(10)]
    return {
        "source_telemetry": source_telemetry,
        "language_breakdown": language_breakdown,
        "github_multi_period": github_multi_period[:12],
    }


def collect_radar(
    sources: list[str],
    *,
    periods: list[str] | None = None,
    limit: int = 15,
    terms: list[str] | None = None,
    excluded: list[str] | None = None,
    match_mode: str = "any",
    language: str | None = None,
    spoken_language: str | None = None,
    min_stars: int | None = None,
    hn_feed: str = "top",
    previous_snapshot: dict | None = None,
) -> dict:
    terms = terms or []
    excluded = excluded or []
    periods = periods or ["daily"]
    include_github = "github" in sources
    other_sources = [s for s in sources if s != "github"]

    normalized_sources: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=max(1, len(sources))) as pool:
        gh_future = None
        if include_github:
            gh_future = pool.submit(
                trending.collect,
                periods,
                terms,
                excluded,
                language=language,
                spoken_language=spoken_language,
                match_mode=match_mode,
                min_stars=min_stars,
                limit=limit,
            )
        include_patterns = common.term_patterns(terms)
        exclude_patterns = common.term_patterns(excluded)
        other_futures = {
            sid: pool.submit(
                hotlists.source_result,
                sid,
                limit,
                include_patterns,
                exclude_patterns,
                match_mode=match_mode,
                hn_feed=hn_feed,
            )
            for sid in other_sources
        }

        for sid in sources:
            if sid == "github" and gh_future is not None:
                normalized_sources["github"] = _normalize_github_source(gh_future.result(), periods, limit)
            elif sid in other_futures:
                normalized_sources[sid] = _normalize_hotlist_source(sid, other_futures[sid].result())

    statuses = {v["status"] for v in normalized_sources.values()}
    overall = next(iter(statuses)) if len(statuses) == 1 else "partial"

    payload: dict = {
        "schema_version": "2.0",
        "generated_at": common.utc_now_iso(),
        "status": overall,
        "query": {
            "sources": sources,
            "periods": periods if include_github else [],
            "limit": limit,
            "terms": terms,
            "exclude": excluded,
            "match_mode": match_mode,
            "language": language,
            "spoken_language": spoken_language,
            "min_stars": min_stars,
            "hn_feed": hn_feed if "hackernews" in sources else None,
        },
        "sources": normalized_sources,
        "overlaps": detect_overlaps(normalized_sources),
        "analytics": compute_analytics(normalized_sources),
    }

    if previous_snapshot is not None:
        payload["diff"] = compute_diff(payload, previous_snapshot)

    return payload


def main() -> int:
    cli = argparse.ArgumentParser(
        description="LeadBondTrend｜领邦观潮统一雷达：并行采集多平台热榜、探测跨平台重合话题、对比历史快照并生成科技感可视化图表。"
    )
    cli.add_argument(
        "--source",
        default="default",
        help=(
            "来源或预设（逗号分隔）。预设：default(github,hackernews,baidu)、all(全部8源)、tech、ai、cn；"
            "单源：github, hackernews, baidu, v2ex, huggingface, lobsters, juejin, toutiao"
        ),
    )
    cli.add_argument("--period", choices=["all", *trending.PERIOD_LABEL], default="daily", help="GitHub 榜单周期，默认 daily")
    cli.add_argument("--language", default=None, help="GitHub 编程语言筛选")
    cli.add_argument("--spoken-language", default=None, help="GitHub 自然语言筛选（如 zh、en）")
    cli.add_argument("--min-stars", type=int, default=None, help="GitHub 最低总星数")
    cli.add_argument("--hn-feed", choices=list(hotlists.HN_FEEDS), default="top", help="Hacker News 板块，默认 top")
    cli.add_argument("--limit", type=int, default=15, help="每平台最多返回条数（1-50），默认 15")
    cli.add_argument("--term", action="append", default=[], help="包含关键词，可重复")
    cli.add_argument("--exclude", action="append", default=[], help="排除关键词，可重复，排除优先")
    cli.add_argument("--match-mode", choices=["any", "all"], default="any", help="多关键词匹配模式：any 或 all")
    cli.add_argument("--save", default=None, help="保存当前快照 JSON 到指定路径")
    cli.add_argument("--diff", default=None, help="与指定历史快照 JSON 对比排名与热度变化")
    cli.add_argument("--from-file", default=None, help="离线加载已有快照 JSON（跳过网络请求，配合 --diff/--html/--format 使用）")
    cli.add_argument("--format", choices=["json", "markdown"], default="json", help="标准输出格式：json 或 markdown")
    cli.add_argument("--html", default=None, help="生成零依赖科技感交互式 HTML 态势大屏到指定路径")
    cli.add_argument("--auto-zh", action="store_true", help="自动联网翻译外文标题与简介为简体中文（离线自动降级为中文速览，不阻塞）")
    cli.add_argument("--annotations", default=None, help="可选：注入外部/AI 编写的中文释义与导读 JSON 文件")
    args = cli.parse_args()

    if not 1 <= args.limit <= 50:
        cli.error("--limit 须为 1 至 50 之间的整数")
    try:
        sources = resolve_sources(args.source)
    except ValueError as exc:
        cli.error(str(exc))

    previous_snapshot = None
    if args.diff:
        prev_path = Path(args.diff)
        if not prev_path.is_file():
            cli.error(f"找不到历史快照文件：{args.diff}")
        previous_snapshot = json.loads(prev_path.read_text(encoding="utf-8"))

    if args.from_file:
        curr_path = Path(args.from_file)
        if not curr_path.is_file():
            cli.error(f"找不到快照文件：{args.from_file}")
        result = json.loads(curr_path.read_text(encoding="utf-8"))
        if previous_snapshot is not None:
            result["diff"] = compute_diff(result, previous_snapshot)
        if "overlaps" not in result:
            result["overlaps"] = detect_overlaps(result.get("sources", {}))
        if "analytics" not in result:
            result["analytics"] = compute_analytics(result.get("sources", {}))
    else:
        periods = list(trending.PERIOD_LABEL) if args.period == "all" else [args.period]
        result = collect_radar(
            sources,
            periods=periods,
            limit=args.limit,
            terms=args.term,
            excluded=args.exclude,
            match_mode=args.match_mode,
            language=args.language,
            spoken_language=args.spoken_language,
            min_stars=args.min_stars,
            hn_feed=args.hn_feed,
            previous_snapshot=previous_snapshot,
        )

    annotations = None
    if args.annotations:
        ann_path = Path(args.annotations)
        if not ann_path.is_file():
            cli.error(f"找不到中文注释文件：{args.annotations}")
        annotations = json.loads(ann_path.read_text(encoding="utf-8"))

    localize.localize_payload(result, auto_translate=args.auto_zh, annotations=annotations)

    if args.save:
        save_path = Path(args.save)
        save_path.parent.mkdir(parents=True, exist_ok=True)
        save_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    visualize = None
    if args.html or args.format == "markdown":
        visualize = _load_sibling("leadbond_visualize", "visualize.py")

    if args.html and visualize is not None:
        html_path = Path(args.html)
        html_path.parent.mkdir(parents=True, exist_ok=True)
        html_path.write_text(visualize.render_html(result), encoding="utf-8")

    sys.stdout.reconfigure(encoding="utf-8")
    if args.format == "markdown" and visualize is not None:
        print(visualize.render_markdown(result))
    else:
        print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))

    return int(result.get("status") == "error")


if __name__ == "__main__":
    raise SystemExit(main())
