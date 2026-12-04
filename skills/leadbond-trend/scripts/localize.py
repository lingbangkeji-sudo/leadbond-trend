"""Chinese localization, bilingual glossing, optional auto-translation & briefing generator.

Python 3.9+, standard library only. Never fails when offline: gracefully falls back to
structured Chinese domain explanations.
"""

from __future__ import annotations

import importlib.util
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote


def _load_common():
    spec = importlib.util.spec_from_file_location("leadbond_common", Path(__file__).resolve().with_name("common.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


common = _load_common()

CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")

# Curated technical / domain vocabulary for instant offline Chinese context explanations.
DOMAIN_HINTS: list[tuple[str, str]] = [
    (r"\b(claude|anthropic)\b", "Claude / Anthropic 生态"),
    (r"\b(openai|chatgpt|gpt[- ]?[45]|codex)\b", "OpenAI / GPT 生态"),
    (r"\b(gemini|google)\b", "Google / Gemini 生态"),
    (r"\b(deepseek)\b", "DeepSeek 大模型"),
    (r"\b(qwen)\b", "通义千问（Qwen）"),
    (r"\b(mcp)\b", "MCP（模型上下文协议）"),
    (r"\b(agent|agents|agentic|multi-agent)\b", "AI 智能体（Agent）"),
    (r"\b(llm|llms|language model|transformer)\b", "大语言模型（LLM）"),
    (r"\b(rag|retrieval|embedding|vector)\b", "检索增强（RAG）与向量检索"),
    (r"\b(diffusion|video|image generation|3d|multimodal|vision|vlm)\b", "多模态 / 视觉与视频生成"),
    (r"\b(distillation|quantization|inference|vllm|cuda|gpu|kernel)\b", "模型推理加速与底层算子优化"),
    (r"\b(benchmark|eval|evaluation|reasoning|rl|reinforcement)\b", "模型评测、强化学习与推理"),
    (r"\b(security|bug|bughunter|vulnerability|https|tls|crypto|quantum|encryption|auth)\b", "安全审计、加密协议与漏洞防护"),
    (r"\b(browser|chrome|firefox|webkit|css|html|react|nextjs|vue|frontend)\b", "浏览器与前端工程"),
    (r"\b(database|sql|postgres|sqlite|redis|storage)\b", "数据库与存储引擎"),
    (r"\b(kubernetes|k8s|docker|container|cloud|serverless|devops)\b", "云原生与容器运维"),
    (r"\b(compiler|runtime|os|kernel|linux|rust|zig|wasm|webassembly)\b", "系统底层、编译器与运行时"),
    (r"\b(cli|terminal|tui|shell|editor|ide|vim|neovim)\b", "命令行与开发者效率工具"),
    (r"\b(voice|speech|tts|asr|audio)\b", "语音合成与音频处理"),
    (r"\b(robot|robotics|embodied)\b", "具身智能与机器人"),
    (r"\b(skill|skills|workflow|automation)\b", "工作流自动化与 Agent 技能"),
]

SOURCE_ZH_LABELS = {
    "github": ("GitHub 开源热榜", "星标"),
    "hackernews": ("Hacker News 极客榜", "得分"),
    "baidu": ("百度实时热搜", "热度"),
    "v2ex": ("V2EX 热门讨论", "回复"),
    "huggingface": ("Hugging Face AI论文", "赞同"),
    "lobsters": ("Lobsters 极客社区", "得分"),
    "juejin": ("掘金技术热榜", "热度"),
    "toutiao": ("今日头条热榜", "热度"),
}

PERIOD_ZH = {"daily": "日榜", "weekly": "周榜", "monthly": "月榜"}


def is_mostly_chinese(text: str | None) -> bool:
    if not text or not text.strip():
        return True
    stripped = re.sub(r"\s+", "", text)
    if not stripped:
        return True
    cjk_count = len(CJK_CHAR_RE.findall(stripped))
    return (cjk_count / len(stripped)) >= 0.18


def _fmt_metric_zh(val, label: str = "") -> str:
    if val is None or isinstance(val, bool):
        return ""
    if isinstance(val, (int, float)):
        n = float(val)
        if abs(n) >= 10_000_000:
            num = f"{n / 10_000:.0f}万"
        elif abs(n) >= 1_000_000:
            num = f"{n / 1_000_000:.2f}M"
        elif abs(n) >= 10_000:
            num = f"{n / 1_000:.1f}k"
        else:
            num = f"{int(round(n)):,}"
        return f"{num} {label}".strip()
    return f"{val} {label}".strip()


def infer_domain_tags_zh(text: str) -> list[str]:
    low = (text or "").casefold()
    found: list[str] = []
    for pattern, label in DOMAIN_HINTS:
        if re.search(pattern, low, re.I) and label not in found:
            found.append(label)
        if len(found) >= 2:
            break
    return found


def build_fallback_summary_zh(source_id: str, entry: dict) -> str:
    """Generate a concise, informative Chinese explanation for a foreign entry offline."""
    title = entry.get("title") or ""
    desc = entry.get("description") or ""
    tags = entry.get("tags") or []
    combined = f"{title} {desc} {' '.join(tags)}"
    domains = infer_domain_tags_zh(combined)
    domain_str = f"涉及{'、'.join(domains)}" if domains else ""

    pm = entry.get("primary_metric")
    pm_label = entry.get("primary_metric_label") or SOURCE_ZH_LABELS.get(source_id, ("", ""))[1]
    metric_str = _fmt_metric_zh(pm, pm_label)

    if source_id == "github":
        lang = entry.get("language")
        head = f"【GitHub 开源项目 · {lang}】" if lang else "【GitHub 开源项目】"
        parts = []
        if metric_str:
            parts.append(f"累计 {metric_str}")
        rankings = entry.get("rankings") or []
        if rankings:
            r0 = rankings[0]
            p_zh = PERIOD_ZH.get(r0.get("period", ""), r0.get("period", ""))
            gain = r0.get("stars_gained")
            gain_s = f"（本期新增 +{gain:,} 星）" if isinstance(gain, int) else ""
            parts.append(f"{p_zh}第 {r0.get('rank')} 名{gain_s}")
        if domain_str:
            parts.append(domain_str)
        return head + "，".join(parts) + ("。" if parts else "热门开源代码仓库。")

    if source_id == "huggingface":
        head = "【AI 前沿论文 · Hugging Face】"
        parts = []
        if entry.get("organization"):
            parts.append(f"机构：{entry['organization']}")
        if metric_str:
            parts.append(f"获 {metric_str}")
        if domain_str:
            parts.append(domain_str)
        if entry.get("github_repo"):
            parts.append("附开源代码仓库")
        elif entry.get("arxiv_url"):
            parts.append("附 arXiv 原文")
        return head + "，".join(parts) + "。"

    if source_id == "hackernews":
        stype = entry.get("story_type")
        type_map = {"show": "Show HN 作品发布", "ask": "Ask HN 社区提问", "launch": "Launch HN 产品发布"}
        head = f"【{type_map.get(stype, 'Hacker News 科技热议')}】"
        parts = []
        if metric_str:
            parts.append(metric_str)
        comments = (entry.get("metrics") or {}).get("comments")
        if isinstance(comments, int):
            parts.append(f"{comments} 条社区讨论")
        if entry.get("domain"):
            parts.append(f"来源 {entry['domain']}")
        if domain_str:
            parts.append(domain_str)
        return head + "，".join(parts) + "。"

    if source_id == "lobsters":
        head = "【Lobsters 开发者热议】"
        parts = []
        if metric_str:
            parts.append(metric_str)
        comments = (entry.get("metrics") or {}).get("comments")
        if isinstance(comments, int):
            parts.append(f"{comments} 条评论")
        if tags:
            parts.append(f"标签：{' / '.join(tags[:3])}")
        if domain_str:
            parts.append(domain_str)
        return head + "，".join(parts) + "。"

    # Chinese platforms with empty description
    if source_id in {"baidu", "toutiao"}:
        hot_tag = entry.get("hot_tag")
        tag_s = f"「{hot_tag}」" if hot_tag else ""
        return f"【{SOURCE_ZH_LABELS[source_id][0]}{tag_s}】位列第 {entry.get('rank')} 名" + (f"，当前 {metric_str}。" if metric_str else "。")

    if source_id == "v2ex":
        node = entry.get("node")
        node_s = f" · {node}节点" if node else ""
        return f"【V2EX 热门讨论{node_s}】已有 {metric_str or '多条回复'}。"

    if source_id == "juejin":
        return f"【掘金技术热榜】位列第 {entry.get('rank')} 名" + (f"，{metric_str}。" if metric_str else "。")

    return ""


def _translate_batch_gtx(texts: list[str], timeout: float = 6.0) -> list[str | None]:
    """Translate a small batch of English strings into Simplified Chinese via public gtx endpoint."""
    if not texts:
        return []
    sep = "\n§§§\n"
    joined = sep.join(t.replace("\n", " ").strip() for t in texts)
    url = (
        "https://translate.googleapis.com/translate_a/single"
        "?client=gtx&sl=auto&tl=zh-CN&dt=t&q=" + quote(joined, safe="")
    )
    try:
        data = common.fetch_json(
            url,
            timeout=timeout,
            max_bytes=256_000,
            retries=1,
            allowed_hosts={"translate.googleapis.com"},
        )
        translated = "".join(seg[0] for seg in data[0] if isinstance(seg, list) and seg and seg[0])
        parts = [p.strip() for p in re.split(r"\s*§§§\s*", translated)]
        if len(parts) == len(texts):
            return parts
    except (HTTPError, ValueError, KeyError, TypeError, IndexError, json.JSONDecodeError, *common.NETWORK_ERRORS):
        pass

    # Fallback: try one-by-one only if batch split mismatched and batch is tiny
    if len(texts) <= 3:
        out: list[str | None] = []
        for t in texts:
            try:
                u = (
                    "https://translate.googleapis.com/translate_a/single"
                    "?client=gtx&sl=auto&tl=zh-CN&dt=t&q=" + quote(t.replace("\n", " ").strip(), safe="")
                )
                d = common.fetch_json(u, timeout=4.0, max_bytes=64_000, retries=1, allowed_hosts={"translate.googleapis.com"})
                out.append("".join(seg[0] for seg in d[0] if isinstance(seg, list) and seg and seg[0]).strip())
            except Exception:
                out.append(None)
        return out
    return [None] * len(texts)


def _auto_translate_entries(payload: dict) -> int:
    """Concurrently translate non-Chinese titles and descriptions in-place. Returns count translated."""
    targets: list[tuple[dict, str, str]] = []  # (entry_dict, dst_field, src_text)
    for sid, src in (payload.get("sources") or {}).items():
        if src.get("status") == "error":
            continue
        for entry in src.get("entries", []):
            title = entry.get("title") or ""
            desc = entry.get("description") or ""
            # For GitHub repos, keep repo slug as title and translate description; for news/papers translate title + desc
            if sid != "github" and not entry.get("title_zh") and title and not is_mostly_chinese(title):
                targets.append((entry, "title_zh", title[:220]))
            if not entry.get("summary_zh") and desc and not is_mostly_chinese(desc):
                targets.append((entry, "summary_zh", desc[:260]))

    if not targets:
        return 0

    # Group into small batches (~900 chars each) for fast parallel translation
    batches: list[list[tuple[dict, str, str]]] = []
    cur: list[tuple[dict, str, str]] = []
    cur_len = 0
    for item in targets:
        tlen = len(item[2])
        if cur and (cur_len + tlen > 900 or len(cur) >= 8):
            batches.append(cur)
            cur = []
            cur_len = 0
        cur.append(item)
        cur_len += tlen
    if cur:
        batches.append(cur)

    translated_count = 0
    with ThreadPoolExecutor(max_workers=min(5, len(batches))) as pool:
        futures = [pool.submit(_translate_batch_gtx, [x[2] for x in batch]) for batch in batches]
        for batch, future in zip(batches, futures):
            try:
                results = future.result()
            except Exception:
                continue
            for (entry, dst_field, _), zh_text in zip(batch, results):
                if zh_text and zh_text.strip():
                    entry[dst_field] = zh_text.strip()
                    translated_count += 1
    return translated_count


def apply_annotations(payload: dict, annotations: dict) -> None:
    """Merge user/AI-supplied Chinese annotations into payload in-place.

    Supported keys in annotations JSON:
      - briefing_zh: overall Chinese summary
      - entries: {entry_key: {"title_zh": "...", "summary_zh": "..."}}
      - overlaps: {topic_name: "中文对比解读..."}
    """
    if not isinstance(annotations, dict):
        return
    if isinstance(annotations.get("briefing_zh"), str) and annotations["briefing_zh"].strip():
        payload["briefing_zh"] = annotations["briefing_zh"].strip()

    entry_notes = annotations.get("entries")
    if isinstance(entry_notes, dict):
        for src in (payload.get("sources") or {}).values():
            for entry in src.get("entries", []):
                ek = entry.get("entry_key")
                note = entry_notes.get(ek) or entry_notes.get(entry.get("title"))
                if isinstance(note, dict):
                    if isinstance(note.get("title_zh"), str) and note["title_zh"].strip():
                        entry["title_zh"] = note["title_zh"].strip()
                    if isinstance(note.get("summary_zh"), str) and note["summary_zh"].strip():
                        entry["summary_zh"] = note["summary_zh"].strip()
                elif isinstance(note, str) and note.strip():
                    entry["summary_zh"] = note.strip()

    overlap_notes = annotations.get("overlaps")
    if isinstance(overlap_notes, dict):
        for ov in payload.get("overlaps") or []:
            note = overlap_notes.get(ov.get("topic")) or overlap_notes.get(ov.get("key"))
            if isinstance(note, str) and note.strip():
                ov["summary_zh"] = note.strip()


def build_briefing_zh(payload: dict) -> str:
    """Build a crisp Chinese executive summary of the current radar snapshot."""
    sources = payload.get("sources") or {}
    online = [s for s in sources.values() if s.get("status") != "error"]
    total_entries = sum(len(s.get("entries") or []) for s in online)
    overlaps = payload.get("overlaps") or []
    diff = payload.get("diff")

    parts = [f"本期共扫描 {len(sources)} 个公开平台（{len(online)} 个在线），精选展示 {total_entries} 条高热动态。"]

    if overlaps:
        top_ov = "、".join(f"「{o['topic']}」（跨 {o['platform_count']} 榜）" for o in overlaps[:3])
        parts.append(f"共探测到 {len(overlaps)} 组跨平台共振话题，核心聚焦 {top_ov}。")
    else:
        parts.append("本期各平台热点各自独立，暂未出现明显跨平台重合话题。")

    if diff:
        sm = diff.get("summary") or {}
        parts.append(
            f"对比上期快照：新上榜 {sm.get('new', 0)} 条、排名上升 {sm.get('rising', 0)} 条、"
            f"排名回落 {sm.get('falling', 0)} 条、已下榜 {sm.get('dropped', 0)} 条。"
        )
        top_up = (diff.get("top_rising") or [])[:1]
        if top_up:
            m = top_up[0]
            label = m.get("title_zh") or m.get("title")
            parts.append(f"最大升幅来自 {m.get('source_name')} 的「{label}」（跃升 +{m.get('rank_delta')} 名至第 {m.get('curr_rank')} 名）。")

    return "".join(parts)


def localize_payload(
    payload: dict,
    *,
    auto_translate: bool = False,
    annotations: dict | None = None,
) -> dict:
    """Ensure every source, entry, overlap, and executive briefing has clear Chinese context."""
    # 1. Normalize source display names & metric labels to clear Chinese
    for sid, src in (payload.get("sources") or {}).items():
        if sid in SOURCE_ZH_LABELS:
            zh_name, zh_metric = SOURCE_ZH_LABELS[sid]
            if not src.get("source_name") or not is_mostly_chinese(src.get("source_name")):
                src["source_name"] = zh_name
            src["metric_label"] = zh_metric
            for entry in src.get("entries", []):
                entry["primary_metric_label"] = zh_metric

    # 2. Apply explicit AI/user annotations first (highest quality)
    if annotations:
        apply_annotations(payload, annotations)

    # 3. Optional online batch translation for remaining foreign titles/descriptions
    if auto_translate:
        translated = _auto_translate_entries(payload)
        payload["auto_translated_fields"] = translated

    # 4. Fill guaranteed offline Chinese context explanations for any remaining foreign or bare entries
    for sid, src in (payload.get("sources") or {}).items():
        for entry in src.get("entries", []):
            if not entry.get("summary_zh"):
                desc = entry.get("description") or ""
                if desc and is_mostly_chinese(desc):
                    entry["summary_zh"] = desc
                else:
                    entry["summary_zh"] = build_fallback_summary_zh(sid, entry)

    # 5. Propagate localized source names & title_zh into overlaps and diff records
    entry_zh_map: dict[str, str] = {}
    src_name_map: dict[str, str] = {}
    for sid, src in (payload.get("sources") or {}).items():
        src_name_map[sid] = src.get("source_name") or sid
        for entry in src.get("entries", []):
            if entry.get("title_zh"):
                entry_zh_map[entry.get("entry_key") or ""] = entry["title_zh"]
                entry_zh_map[entry.get("title") or ""] = entry["title_zh"]

    for ov in payload.get("overlaps") or []:
        for it in ov.get("items", []):
            sid = it.get("source_id")
            if sid in src_name_map:
                it["source_name"] = src_name_map[sid]
            tzh = entry_zh_map.get(it.get("title") or "")
            if tzh:
                it["title_zh"] = tzh
        if not ov.get("summary_zh"):
            p_names = "、".join(src_name_map.get(p, p) for p in ov.get("platforms", []))
            ov["summary_zh"] = (
                f"该话题同时出现在 {p_names} 等 {ov.get('platform_count', 0)} 个平台（共命中 {ov.get('entry_count', 0)} 条热点），"
                f"共振指数 {ov.get('resonance_score', 0)}/100。"
            )

    diff = payload.get("diff")
    if isinstance(diff, dict):
        for bucket in ("top_rising", "top_falling", "top_new"):
            for m in diff.get(bucket) or []:
                sid = m.get("source_id")
                if sid in src_name_map:
                    m["source_name"] = src_name_map[sid]
                tzh = entry_zh_map.get(m.get("entry_key") or "") or entry_zh_map.get(m.get("title") or "")
                if tzh:
                    m["title_zh"] = tzh
        for sid, sdata in (diff.get("by_source") or {}).items():
            if sid in src_name_map:
                sdata["source_name"] = src_name_map[sid]
            for it in sdata.get("items", []):
                if sid in src_name_map:
                    it["source_name"] = src_name_map[sid]
                tzh = entry_zh_map.get(it.get("entry_key") or "") or entry_zh_map.get(it.get("title") or "")
                if tzh:
                    it["title_zh"] = tzh

    for t in (payload.get("analytics") or {}).get("source_telemetry") or []:
        sid = t.get("source_id")
        if sid in src_name_map:
            t["source_name"] = src_name_map[sid]

    if not payload.get("briefing_zh"):
        payload["briefing_zh"] = build_briefing_zh(payload)

    return payload
