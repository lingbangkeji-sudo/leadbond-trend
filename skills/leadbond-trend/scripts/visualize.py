"""LeadBondTrend visual telemetry renderer: Chinese-first Markdown charts & Sci-Fi HTML Dashboard.

Python 3.9+, standard library only. Zero external CDN dependencies.
"""

from __future__ import annotations

import argparse
import html
import importlib.util
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


def _load_sibling(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().with_name(filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


localize = _load_sibling("leadbond_localize", "localize.py")

SOURCE_COLORS = {
    "github": "#38bdf8",      # 电光天青
    "hackernews": "#fb923c",  # 信号琥珀橙
    "baidu": "#60a5fa",       # 蔚蓝遥测
    "v2ex": "#a78bfa",        # 离子紫
    "huggingface": "#facc15", # 耀金黄
    "lobsters": "#fb7185",    # 脉冲玫红
    "juejin": "#2dd4bf",      # 赛博碧青
    "toutiao": "#f97316",     # 炽焰橙
}

LANG_COLORS = [
    "#22d3ee", "#38bdf8", "#818cf8", "#2dd4bf", "#f59e0b",
    "#fb7185", "#a78bfa", "#34d399", "#f97316", "#94a3b8",
]

PERIOD_ZH = {"daily": "日榜", "weekly": "周榜", "monthly": "月榜"}


def _fmt_num(val) -> str:
    if val is None or isinstance(val, bool):
        return "—"
    if isinstance(val, (int, float)):
        n = float(val)
        if abs(n) >= 10_000_000:
            return f"{n / 10_000:.0f}万"
        if abs(n) >= 1_000_000:
            return f"{n / 1_000_000:.2f}M"
        if abs(n) >= 10_000:
            return f"{n / 1_000:.1f}k"
        return f"{int(round(n)):,}"
    return str(val)


def _fmt_cst(iso_str: str | None) -> str:
    if not iso_str:
        return "—"
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        cst = dt.astimezone(timezone(timedelta(hours=8)))
        return cst.strftime("%Y-%m-%d %H:%M:%S (北京时间)")
    except ValueError:
        return iso_str


def _bar(ratio: float, width: int = 10, fill: str = "█", empty: str = "░") -> str:
    clamped = max(0.0, min(1.0, ratio))
    filled = int(round(clamped * width))
    return fill * filled + empty * (width - filled)


def _short(text: str, max_len: int = 24) -> str:
    text = " ".join((text or "").split())
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def _safe_mermaid_label(text: str, max_len: int = 20) -> str:
    cleaned = _short(text, max_len)
    return cleaned.replace('"', "'").replace("[", "(").replace("]", ")").replace("`", "")


def _display_title(item: dict) -> str:
    return item.get("title_zh") or item.get("title") or ""


def render_markdown(payload: dict) -> str:
    """Render a Chinese-first structured Markdown report with Unicode bars and Mermaid charts."""
    localize.localize_payload(payload, auto_translate=False)
    lines: list[str] = []
    gen_at = payload.get("generated_at")
    sources = payload.get("sources", {})
    overlaps = payload.get("overlaps", [])
    diff = payload.get("diff")
    analytics = payload.get("analytics", {})
    briefing = payload.get("briefing_zh") or ""

    status_map = {"ok": "全部正常", "partial": "部分成功", "error": "采集失败"}

    lines.append("# LeadBondTrend｜领邦观潮 · 多平台热点态势报告")
    lines.append("")
    lines.append(f"- **抓取时间**：`{_fmt_cst(gen_at)}`（UTC：`{gen_at or '—'}`）")
    lines.append(
        f"- **整体状态**：`{status_map.get(payload.get('status', ''), payload.get('status', '未知'))}` | "
        f"**覆盖平台**：`{len(sources)}` 个"
    )
    query = payload.get("query") or {}
    if query.get("terms"):
        mode_zh = "全部命中" if query.get("match_mode") == "all" else "任一命中"
        lines.append(
            f"- **检索条件**：包含 `{'、'.join(query['terms'])}`（{mode_zh}）"
            + (f"；排除 `{'、'.join(query['exclude'])}`" if query.get("exclude") else "")
        )
    if briefing:
        lines.append("")
        lines.append(f"> **本期观潮导读**：{briefing}")
    lines.append("")

    # 1. 信源概览
    lines.append("## 1. 信源覆盖与响应概览")
    lines.append("")
    lines.append("| 平台 | 状态 | 扫描 / 展示 | 响应耗时 | 原榜入口 |")
    lines.append("| --- | :---: | :---: | :---: | --- |")
    for sid, src in sources.items():
        st = src.get("status", "error")
        badge = "🟢 正常" if st == "ok" else ("🟡 部分缺失" if st == "partial" else "🔴 失败")
        scanned = src.get("scanned_count", 0)
        returned = len(src.get("entries", []))
        lat = f"{src['latency_ms']}ms" if isinstance(src.get("latency_ms"), int) else "—"
        url = src.get("board_url") or src.get("source_url") or ""
        link = f"[查看原榜]({url})" if url else "—"
        err = f"（{src['error']}）" if src.get("error") else ""
        lines.append(f"| **{src.get('source_name', sid)}** | {badge}{err} | {scanned} / {returned} | `{lat}` | {link} |")
    lines.append("")

    # 2. 历史快照变化对比
    if diff:
        summary = diff.get("summary") or {}
        lines.append("## 2. 历史快照变化对比")
        lines.append("")
        lines.append(f"- **对比区间**：`{_fmt_cst(diff.get('baseline_at'))}` → `{_fmt_cst(diff.get('current_at'))}`")
        lines.append(
            f"- **变化统计**：★ 新上榜 `{summary.get('new', 0)}` | ▲ 排名上升 `{summary.get('rising', 0)}` | "
            f"▬ 排名持平 `{summary.get('steady', 0)}` | ▼ 排名下降 `{summary.get('falling', 0)}` | ✕ 已下榜 `{summary.get('dropped', 0)}`"
        )
        lines.append("- **图表说明**：正值表示排名上升（数字越大飙升越快），负值表示名次回落。")
        lines.append("")

        movers = (diff.get("top_rising") or [])[:6] + (diff.get("top_falling") or [])[:6]
        if movers:
            x_labels = ", ".join(f'"{_safe_mermaid_label(_display_title(m), 12)}"' for m in movers)
            y_vals = ", ".join(str(m.get("rank_delta") or 0) for m in movers)
            max_abs = max(abs(m.get("rank_delta") or 0) for m in movers) + 2
            lines.append("```mermaid")
            lines.append("xychart-beta")
            lines.append('    title "本期排名涨跌幅排行（+上升 / -下降）"')
            lines.append(f"    x-axis [{x_labels}]")
            lines.append(f'    y-axis "名次变化" {-max_abs} --> {max_abs}')
            lines.append(f"    bar [{y_vals}]")
            lines.append("```")
            lines.append("")

            lines.append("| 变化趋势 | 来源平台 | 名次轨迹 | 热度增量 | 热点条目 |")
            lines.append("| :---: | --- | :---: | :---: | --- |")
            scale = max(1, max(abs(m.get("rank_delta") or 0) for m in movers))
            for m in movers:
                delta = m.get("rank_delta") or 0
                bar = _bar(abs(delta) / scale, width=8)
                tag = f"▲ +{delta} `{bar}`" if delta > 0 else f"▼ {delta} `{bar}`"
                traj = f"第 {m.get('prev_rank')} → 第 {m.get('curr_rank')} 名"
                md = m.get("metric_delta")
                md_str = (f"+{_fmt_num(md)}" if md > 0 else _fmt_num(md)) if isinstance(md, (int, float)) else "—"
                label = _short(_display_title(m), 42)
                lines.append(f"| {tag} | {m.get('source_name')} | `{traj}` | `{md_str}` | [{label}]({m['url']}) |")
            lines.append("")

        top_new = (diff.get("top_new") or [])[:8]
        if top_new:
            lines.append("### 新上榜焦点")
            lines.append("")
            for item in top_new:
                label = _display_title(item)
                raw_t = item.get("title") or ""
                extra_raw = f"（原文：{raw_t}）" if item.get("title_zh") and raw_t != label else ""
                lines.append(
                    f"- `★ 新上榜` **[{item['source_name']} 第 {item['curr_rank']} 名]** "
                    f"[{label}]({item['url']}){extra_raw}（{_fmt_num(item.get('curr_metric'))} {item.get('metric_label') or ''}）"
                )
            lines.append("")

    # 3. GitHub 多周期排名轨迹
    gh_multi = analytics.get("github_multi_period") or []
    if gh_multi:
        lines.append("## GitHub 多周期排名轨迹对照")
        lines.append("")
        lines.append("> 说明：同一仓库同时登上日榜、周榜、月榜时，可直观看出是“短期爆发”还是“长期常青”（各周期新增星标各自独立，不累加）。")
        lines.append("")
        lines.append("| 仓库名称 | 编程语言 | 累计星标 | 日榜 | 周榜 | 月榜 |")
        lines.append("| --- | :---: | :---: | :---: | :---: | :---: |")
        for item in gh_multi[:10]:
            pr = item.get("period_ranks") or {}
            pg = item.get("period_gains") or {}

            def _cell(p):
                if p not in pr:
                    return "—"
                g = f" (+{_fmt_num(pg[p])})" if pg.get(p) is not None else ""
                return f"第 {pr[p]} 名{g}"

            lines.append(
                f"| [{item['title']}]({item['url']}) | `{item.get('language') or '其他'}` | "
                f"`{_fmt_num(item.get('stars'))}` | {_cell('daily')} | {_cell('weekly')} | {_cell('monthly')} |"
            )
        lines.append("")

    # 4. 跨平台共振话题
    if overlaps:
        lines.append("## 跨平台共振话题（多榜重合）")
        lines.append("")
        lines.append("> 说明：共振指数（满分 100）综合衡量同一话题同时出现在多少个平台以及命中的热点密度。")
        lines.append("")
        lines.append("```mermaid")
        lines.append("flowchart LR")
        for idx, ov in enumerate(overlaps[:6], 1):
            tid = f"T{idx}"
            tlabel = _safe_mermaid_label(f"{ov['topic']} ({ov['platform_count']}榜)", 24)
            lines.append(f'    {tid}(["{tlabel}"])')
            for pid in ov.get("platforms", []):
                pname = _safe_mermaid_label((sources.get(pid) or {}).get("source_name", pid), 16)
                lines.append(f'    P_{pid}["{pname}"] --> {tid}')
        lines.append("```")
        lines.append("")
        for ov in overlaps[:8]:
            score_bar = _bar(ov.get("resonance_score", 0) / 100.0, width=10)
            p_names = " / ".join((sources.get(p) or {}).get("source_name", p) for p in ov.get("platforms", []))
            lines.append(
                f"### 共振话题：{ov['topic']} — 共振指数 `{ov['resonance_score']}/100` `{score_bar}`（{p_names}）"
            )
            if ov.get("summary_zh"):
                lines.append(f"- {ov['summary_zh']}")
            for it in ov.get("items", [])[:6]:
                t_show = it.get("title_zh") or it.get("title")
                raw_s = f" *({it['title']})*" if it.get("title_zh") and it.get("title") != it["title_zh"] else ""
                lines.append(f"- **[{it['source_name']} 第 {it['rank']} 名]** [{t_show}]({it['url']}){raw_s}")
            lines.append("")

    # 5. GitHub 语言分布
    langs = analytics.get("language_breakdown") or []
    if langs:
        lines.append("## GitHub 上榜编程语言分布")
        lines.append("")
        max_cnt = max(x["count"] for x in langs) or 1
        for x in langs:
            lines.append(f"- `{x['language']:14s}` `{_bar(x['count'] / max_cnt, width=14)}` **{x['count']} 个项目**")
        lines.append("")

    # 6. 各平台明细
    lines.append("## 各平台热榜明细与中文解读")
    lines.append("")
    for sid, src in sources.items():
        lines.append(f"### {src.get('source_name', sid)}")
        if src.get("status") == "error":
            lines.append(f"> 读取失败：{src.get('error', '未知错误')}")
            lines.append("")
            continue
        entries = src.get("entries", [])
        if not entries:
            lines.append("> 当前筛选条件下无匹配条目。")
            lines.append("")
            continue
        max_m = max((e.get("primary_metric") or 0 for e in entries), default=0) or 1
        lines.append("| 名次 | 热点标题与中文解读 | 热度指标 | 标签 / 语言 |")
        lines.append("| :---: | --- | --- | --- |")
        for e in entries:
            pm = e.get("primary_metric")
            pm_label = e.get("primary_metric_label") or ""
            bar = _bar((pm or 0) / max_m, width=6) if isinstance(pm, (int, float)) and pm > 0 else ""
            metric_str = f"`{_fmt_num(pm)}` {pm_label} `{bar}`" if pm is not None else "—"
            tags = "、".join(e.get("tags") or []) or (e.get("language") or "—")
            t_zh = e.get("title_zh")
            t_raw = e.get("title") or ""
            if t_zh and t_zh != t_raw:
                title_cell = f"**[{t_zh}]({e['url']})**（原文：{t_raw}）"
            else:
                title_cell = f"**[{t_raw}]({e['url']})**"
            if e.get("discussion_url") and e["discussion_url"] != e["url"]:
                title_cell += f" · [社区讨论]({e['discussion_url']})"
            if e.get("summary_zh"):
                title_cell += f"<br><sub>中文解读：{e['summary_zh']}</sub>"
            lines.append(f"| 第 {e.get('rank')} 名 | {title_cell} | {metric_str} | {tags} |")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _build_slopegraph_svg(payload: dict) -> str:
    """Build Chinese-labeled inline SVG slopegraph: Diff rank trajectory OR GitHub multi-period OR heat curves."""
    diff = payload.get("diff")
    analytics = payload.get("analytics") or {}

    if diff:
        movers = []
        for sdata in (diff.get("by_source") or {}).values():
            for it in sdata.get("items", []):
                if it["state"] in {"rising", "falling", "new"} and (it.get("curr_rank") or 99) <= 20:
                    movers.append(it)
            for it in sdata.get("dropped", [])[:4]:
                if (it.get("prev_rank") or 99) <= 20:
                    movers.append(it)

        def _priority(m):
            if m["state"] in {"rising", "falling"}:
                return (0, -abs(m.get("rank_delta") or 0), m.get("curr_rank") or 99)
            if m["state"] == "new":
                return (1, m.get("curr_rank") or 99, 0)
            return (2, m.get("prev_rank") or 99, 0)

        movers.sort(key=_priority)
        movers = movers[:14]
        if movers:
            w, h = 780, 440
            x_left, x_right = 215, 515
            y_top, y_bot = 66, 396
            max_rank = max(
                [m.get("prev_rank") or 1 for m in movers] + [m.get("curr_rank") or 1 for m in movers] + [10]
            )

            def ry(r):
                return y_top + (r - 1) / max(1, max_rank - 1) * (y_bot - y_top)

            parts = [
                f'<svg viewBox="0 0 {w} {h}" class="telemetry-svg" role="img" aria-label="排名变化斜率跃迁图">',
                '<defs>'
                '<linearGradient id="gRise" x1="0%" y1="0%" x2="100%" y2="0%">'
                '<stop offset="0%" stop-color="#06b6d4" stop-opacity="0.75"/>'
                '<stop offset="100%" stop-color="#10b981" stop-opacity="1"/>'
                '</linearGradient>'
                '<linearGradient id="gFall" x1="0%" y1="0%" x2="100%" y2="0%">'
                '<stop offset="0%" stop-color="#f59e0b" stop-opacity="0.8"/>'
                '<stop offset="100%" stop-color="#fb7185" stop-opacity="1"/>'
                '</linearGradient>'
                '<filter id="glowSoft"><feGaussianBlur stdDeviation="2.2" result="b"/>'
                '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
                '</defs>',
                # Legend bar at top
                '<rect x="20" y="8" width="12" height="3" fill="#10b981"/><text x="37" y="13" class="svg-tick" fill="#cbd5e1">排名上升</text>',
                '<rect x="108" y="8" width="12" height="3" fill="#fb7185"/><text x="125" y="13" class="svg-tick" fill="#cbd5e1">排名回落</text>',
                '<polygon points="200,5 204.5,9.5 200,14 195.5,9.5" fill="#22d3ee"/><text x="210" y="13" class="svg-tick" fill="#cbd5e1">本期新上榜</text>',
                '<circle cx="294" cy="9.5" r="3.5" fill="#64748b"/><text x="303" y="13" class="svg-tick" fill="#cbd5e1">已下榜</text>',
            ]

            parts.append(f'<line x1="{x_left}" y1="{y_top - 10}" x2="{x_left}" y2="{y_bot + 10}" stroke="rgba(148,163,184,0.28)" stroke-width="1"/>')
            parts.append(f'<line x1="{x_right}" y1="{y_top - 10}" x2="{x_right}" y2="{y_bot + 10}" stroke="rgba(34,211,238,0.42)" stroke-width="1.2"/>')
            parts.append(f'<text x="{x_left}" y="42" text-anchor="middle" class="svg-axis-title">上期基准名次</text>')
            parts.append(f'<text x="{x_right}" y="42" text-anchor="middle" class="svg-axis-title svg-cyan">本期当前名次</text>')

            for tick in (1, max(2, max_rank // 2), max_rank):
                ty = ry(tick)
                parts.append(f'<line x1="{x_left}" y1="{ty:.1f}" x2="{x_right}" y2="{ty:.1f}" stroke="rgba(148,163,184,0.08)" stroke-dasharray="3 4"/>')
                parts.append(f'<text x="{x_left - 8}" y="{ty + 3:.1f}" text-anchor="end" class="svg-tick">第{tick}名</text>')
                parts.append(f'<text x="{x_right + 8}" y="{ty + 3:.1f}" text-anchor="start" class="svg-tick">第{tick}名</text>')

            right_used: list[float] = []
            left_used: list[float] = []

            def relax(target_y: float, used: list[float], min_gap: float = 21.0) -> float:
                y = target_y
                for prev in sorted(used):
                    if abs(y - prev) < min_gap:
                        y = prev + min_gap
                y = min(y_bot + 10, max(y_top - 4, y))
                used.append(y)
                return y

            short_src_map = {
                "github": "GitHub", "hackernews": "HN", "baidu": "百度", "v2ex": "V2EX",
                "huggingface": "HF论文", "lobsters": "Lobsters", "juejin": "掘金", "toutiao": "头条",
            }

            for idx, m in enumerate(movers):
                st = m["state"]
                title = html.escape(_short(_display_title(m), 17))
                src_tag = html.escape(short_src_map.get(m.get("source_id") or "", m.get("source_name") or ""))
                url = html.escape(m.get("url") or "#")
                if st in {"rising", "falling"}:
                    y1 = ry(m["prev_rank"])
                    y2 = ry(m["curr_rank"])
                    delta = m["rank_delta"]
                    stroke = "url(#gRise)" if st == "rising" else "url(#gFall)"
                    color = "#10b981" if st == "rising" else "#fb7185"
                    cx1 = x_left + (x_right - x_left) * 0.42
                    cx2 = x_left + (x_right - x_left) * 0.58
                    d_lbl = f"升{delta}" if delta > 0 else f"降{abs(delta)}"
                    ly = relax(y2, right_used)
                    parts.append(f'<g class="slope-item" data-idx="{idx}">')
                    parts.append(
                        f'<path d="M {x_left} {y1:.1f} C {cx1:.1f} {y1:.1f}, {cx2:.1f} {y2:.1f}, {x_right} {y2:.1f}" '
                        f'fill="none" stroke="{stroke}" stroke-width="2.3" filter="url(#glowSoft)" class="slope-line"/>'
                    )
                    parts.append(f'<circle cx="{x_left}" cy="{y1:.1f}" r="3.5" fill="#0b1220" stroke="{color}" stroke-width="1.8"/>')
                    parts.append(f'<circle cx="{x_right}" cy="{y2:.1f}" r="4.5" fill="{color}"/>')
                    parts.append(
                        f'<a href="{url}" target="_blank" rel="noopener">'
                        f'<text x="{x_right + 44}" y="{ly + 4:.1f}" class="svg-label" fill="#e2e8f0">'
                        f'<tspan fill="{color}" font-weight="700">{d_lbl}</tspan> '
                        f'<tspan fill="#64748b">[{src_tag}]</tspan> {title}</text></a>'
                    )
                    parts.append("</g>")
                elif st == "new":
                    y2 = ry(m["curr_rank"])
                    ly = relax(y2, right_used)
                    parts.append(f'<g class="slope-item" data-idx="{idx}">')
                    parts.append(
                        f'<line x1="{x_right - 46}" y1="{y2:.1f}" x2="{x_right}" y2="{y2:.1f}" '
                        f'stroke="#22d3ee" stroke-width="1.8" stroke-dasharray="4 3"/>'
                    )
                    parts.append(
                        f'<polygon points="{x_right},{y2-5.5:.1f} {x_right+5.5},{y2:.1f} {x_right},{y2+5.5:.1f} {x_right-5.5},{y2:.1f}" '
                        f'fill="#22d3ee" filter="url(#glowSoft)"/>'
                    )
                    parts.append(
                        f'<a href="{url}" target="_blank" rel="noopener">'
                        f'<text x="{x_right + 44}" y="{ly + 4:.1f}" class="svg-label" fill="#e2e8f0">'
                        f'<tspan fill="#22d3ee" font-weight="700">新榜</tspan> '
                        f'<tspan fill="#64748b">[{src_tag}]</tspan> {title}</text></a>'
                    )
                    parts.append("</g>")
                elif st == "dropped":
                    y1 = ry(m["prev_rank"])
                    ly = relax(y1, left_used)
                    parts.append(f'<g class="slope-item" data-idx="{idx}">')
                    parts.append(
                        f'<line x1="{x_left}" y1="{y1:.1f}" x2="{x_left + 36}" y2="{y1:.1f}" '
                        f'stroke="#64748b" stroke-width="1.4" stroke-dasharray="3 3"/>'
                    )
                    parts.append(f'<circle cx="{x_left}" cy="{y1:.1f}" r="3.5" fill="#475569"/>')
                    parts.append(
                        f'<text x="{x_left - 42}" y="{ly + 4:.1f}" text-anchor="end" class="svg-label" fill="#94a3b8">'
                        f'{title} <tspan fill="#64748b">已下榜</tspan></text>'
                    )
                    parts.append("</g>")
            parts.append("</svg>")
            return "\n".join(parts)

    # Mode 2: GitHub 多周期排名轨迹
    gh_multi = analytics.get("github_multi_period") or []
    if gh_multi:
        w, h = 780, 390
        xs = {"daily": 150, "weekly": 360, "monthly": 560}
        y_top, y_bot = 54, 355
        max_r = max([max(it["period_ranks"].values()) for it in gh_multi] + [12])

        def ry(r):
            return y_top + (r - 1) / max(1, max_r - 1) * (y_bot - y_top)

        parts = [f'<svg viewBox="0 0 {w} {h}" class="telemetry-svg" role="img" aria-label="GitHub 多周期排名轨迹图">']
        for p, x in xs.items():
            parts.append(f'<line x1="{x}" y1="{y_top-8}" x2="{x}" y2="{y_bot+8}" stroke="rgba(56,189,248,0.28)" stroke-width="1.2"/>')
            parts.append(f'<text x="{x}" y="28" text-anchor="middle" class="svg-axis-title svg-cyan">{PERIOD_ZH[p]}</text>')
        for idx, item in enumerate(gh_multi[:10]):
            color = LANG_COLORS[idx % len(LANG_COLORS)]
            pts = [(xs[p], ry(item["period_ranks"][p])) for p in ("daily", "weekly", "monthly") if p in item["period_ranks"]]
            if len(pts) >= 2:
                d_str = f"M {pts[0][0]} {pts[0][1]:.1f}"
                for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                    mx = (x1 + x2) / 2
                    d_str += f" C {mx:.1f} {y1:.1f}, {mx:.1f} {y2:.1f}, {x2} {y2:.1f}"
                parts.append(f'<path d="{d_str}" fill="none" stroke="{color}" stroke-width="2.2" opacity="0.88"/>')
                for x, y in pts:
                    parts.append(f'<circle cx="{x}" cy="{y:.1f}" r="4" fill="{color}"/>')
                lx, ly = pts[-1]
                label = html.escape(_short(item["title"], 22))
                url = html.escape(item.get("url") or "#")
                parts.append(
                    f'<a href="{url}" target="_blank" rel="noopener">'
                    f'<text x="{lx + 10}" y="{ly + 4:.1f}" class="svg-label" fill="#e2e8f0">{label}</text></a>'
                )
        parts.append("</svg>")
        return "\n".join(parts)

    # Mode 3: 多平台头部热度集中度衰减曲线
    sources = payload.get("sources") or {}
    active = [(sid, src) for sid, src in sources.items() if src.get("status") != "error" and src.get("entries")]
    w, h = 780, 370
    x0, x1, y0, y1 = 62, 740, 44, 305
    parts = [f'<svg viewBox="0 0 {w} {h}" class="telemetry-svg" role="img" aria-label="多平台头部热度集中度对比曲线">']
    parts.append('<text x="62" y="24" class="svg-axis-title svg-cyan">多平台前 10 名归一化热度衰减曲线（各平台榜首 = 100%）</text>')
    for pct in (0, 25, 50, 75, 100):
        yy = y1 - pct / 100.0 * (y1 - y0)
        parts.append(f'<line x1="{x0}" y1="{yy:.1f}" x2="{x1}" y2="{yy:.1f}" stroke="rgba(148,163,184,0.12)" stroke-dasharray="3 4"/>')
        parts.append(f'<text x="{x0 - 8}" y="{yy + 3:.1f}" text-anchor="end" class="svg-tick">{pct}%</text>')
    for rank in range(1, 11):
        xx = x0 + (rank - 1) / 9.0 * (x1 - x0)
        parts.append(f'<text x="{xx:.1f}" y="{y1 + 20}" text-anchor="middle" class="svg-tick">第{rank}名</text>')

    legend_x, legend_y = x0, 340
    for sid, src in active:
        entries = [e for e in src.get("entries", [])[:10] if isinstance(e.get("primary_metric"), (int, float))]
        if len(entries) < 2:
            continue
        max_v = max(e["primary_metric"] for e in entries) or 1
        color = SOURCE_COLORS.get(sid, "#38bdf8")
        pts = []
        for idx, e in enumerate(entries):
            xx = x0 + idx / 9.0 * (x1 - x0)
            yy = y1 - (e["primary_metric"] / max_v) * (y1 - y0)
            pts.append((xx, yy))
        poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        parts.append(f'<polyline points="{poly}" fill="none" stroke="{color}" stroke-width="2.2" opacity="0.88"/>')
        for x, y in pts:
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{color}"/>')
        sname = html.escape(src.get("source_name", sid))
        if legend_x > w - 130:
            legend_x = x0
            legend_y += 18
        parts.append(f'<rect x="{legend_x}" y="{legend_y - 5}" width="10" height="4" rx="1" fill="{color}"/>')
        parts.append(f'<text x="{legend_x + 14}" y="{legend_y}" class="svg-tick" fill="#cbd5e1">{sname}</text>')
        legend_x += max(112, len(sname) * 10 + 26)
    parts.append("</svg>")
    return "\n".join(parts)


def _build_delta_bars_svg(payload: dict) -> str:
    """Build Chinese-labeled diverging horizontal bar chart for rank deltas or source latency."""
    diff = payload.get("diff")
    if diff:
        movers = (diff.get("top_rising") or [])[:6] + (diff.get("top_falling") or [])[:6]
        if movers:
            w = 560
            row_h = 29
            h = max(190, 50 + len(movers) * row_h)
            mid_x = 290
            max_bar = 175
            max_abs = max(abs(m.get("rank_delta") or 0) for m in movers) or 1
            parts = [f'<svg viewBox="0 0 {w} {h}" class="telemetry-svg" role="img" aria-label="双向排名涨跌幅柱图">']
            parts.append(f'<line x1="{mid_x}" y1="30" x2="{mid_x}" y2="{h - 14}" stroke="rgba(148,163,184,0.35)" stroke-width="1"/>')
            parts.append(f'<text x="{mid_x}" y="18" text-anchor="middle" class="svg-axis-title">排名涨跌幅对比（左：名次回落 / 右：名次飙升）</text>')
            for idx, m in enumerate(movers):
                y = 40 + idx * row_h
                delta = m.get("rank_delta") or 0
                bw = max(8, abs(delta) / max_abs * max_bar)
                label = html.escape(_short(_display_title(m), 14))
                if delta > 0:
                    parts.append(f'<rect x="{mid_x + 2}" y="{y}" width="{bw:.1f}" height="16" rx="2" fill="#10b981" opacity="0.88"/>')
                    parts.append(f'<text x="{mid_x + bw + 8:.1f}" y="{y + 12}" class="svg-tick" fill="#34d399">+{delta}名</text>')
                    parts.append(f'<text x="{mid_x - 8}" y="{y + 12}" text-anchor="end" class="svg-label" fill="#cbd5e1">{label}</text>')
                else:
                    parts.append(f'<rect x="{mid_x - 2 - bw:.1f}" y="{y}" width="{bw:.1f}" height="16" rx="2" fill="#fb7185" opacity="0.88"/>')
                    parts.append(f'<text x="{mid_x - bw - 8:.1f}" y="{y + 12}" text-anchor="end" class="svg-tick" fill="#fda4af">{delta}名</text>')
                    parts.append(f'<text x="{mid_x + 8}" y="{y + 12}" text-anchor="start" class="svg-label" fill="#cbd5e1">{label}</text>')
            parts.append("</svg>")
            return "\n".join(parts)

    telemetry = (payload.get("analytics") or {}).get("source_telemetry") or []
    w = 560
    row_h = 34
    h = max(190, 48 + len(telemetry) * row_h)
    max_lat = max((t.get("latency_ms") or 0 for t in telemetry), default=1) or 1
    parts = [f'<svg viewBox="0 0 {w} {h}" class="telemetry-svg" role="img" aria-label="各平台响应耗时与采集条数对比">']
    parts.append('<text x="14" y="18" class="svg-axis-title svg-cyan">各平台接口响应耗时（毫秒）与精选 / 扫描条数</text>')
    for idx, t in enumerate(telemetry):
        y = 36 + idx * row_h
        sid = t["source_id"]
        color = SOURCE_COLORS.get(sid, "#38bdf8")
        lat = t.get("latency_ms") or 0
        bw = max(4, lat / max_lat * 250)
        sname = html.escape(t.get("source_name", sid))
        parts.append(f'<text x="14" y="{y + 13}" class="svg-label" fill="#e2e8f0">{sname}</text>')
        parts.append(f'<rect x="175" y="{y + 2}" width="250" height="14" rx="2" fill="rgba(148,163,184,0.08)"/>')
        parts.append(f'<rect x="175" y="{y + 2}" width="{bw:.1f}" height="14" rx="2" fill="{color}" opacity="0.85"/>')
        parts.append(f'<text x="434" y="{y + 13}" class="svg-tick" fill="#94a3b8">{lat}ms · {t.get("returned_count", 0)}/{t.get("scanned_count", 0)}条</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def _build_turnover_svg(payload: dict) -> str:
    """Build Chinese-labeled per-platform turnover stacked bar chart."""
    diff = payload.get("diff")
    if diff and diff.get("by_source"):
        rows = list(diff["by_source"].items())
        w = 480
        row_h = 36
        h = max(190, 58 + len(rows) * row_h)
        bar_x, bar_w = 155, 295
        parts = [f'<svg viewBox="0 0 {w} {h}" class="telemetry-svg" role="img" aria-label="各平台榜单换血构成图">']
        parts.append('<text x="12" y="18" class="svg-axis-title">各平台本期榜单变化构成（条数占比）</text>')
        colors = [("new", "#22d3ee", "新上榜"), ("rising", "#10b981", "上升"), ("steady", "#475569", "持平"), ("falling", "#fb7185", "下降")]
        lx = 12
        for _, c, lbl in colors:
            parts.append(f'<rect x="{lx}" y="28" width="10" height="6" rx="1" fill="{c}"/>')
            parts.append(f'<text x="{lx + 14}" y="35" class="svg-tick" fill="#cbd5e1">{lbl}</text>')
            lx += 74
        for idx, (sid, sdata) in enumerate(rows):
            y = 52 + idx * row_h
            sm = sdata.get("summary") or {}
            total = sum(sm.get(k, 0) for k, _, _ in colors) or 1
            parts.append(f'<text x="12" y="{y + 14}" class="svg-label" fill="#e2e8f0">{html.escape(sdata.get("source_name", sid))}</text>')
            cx = bar_x
            for k, c, _ in colors:
                val = sm.get(k, 0)
                if val <= 0:
                    continue
                seg = val / total * bar_w
                parts.append(f'<rect x="{cx:.1f}" y="{y + 2}" width="{seg:.1f}" height="16" fill="{c}" opacity="0.88"/>')
                if seg >= 22:
                    parts.append(f'<text x="{cx + seg / 2:.1f}" y="{y + 13}" text-anchor="middle" class="svg-mini">{val}</text>')
                cx += seg
        parts.append("</svg>")
        return "\n".join(parts)
    return ""


def _build_resonance_svg(payload: dict) -> str:
    """Build Chinese-labeled bipartite resonance network connecting platforms to overlapping topics."""
    overlaps = (payload.get("overlaps") or [])[:8]
    sources = payload.get("sources") or {}
    if not overlaps:
        return (
            '<div class="empty-telemetry">'
            '<div class="empty-code">暂未探测到跨平台重合话题</div>'
            '<p>当前抓取窗口内各平台热点各自独立，未发现同时出现在两个及以上平台的重合话题。</p>'
            '</div>'
        )

    active_pids = [sid for sid in sources if any(sid in ov.get("platforms", []) for ov in overlaps)]
    w = 780
    h = max(320, 68 + max(len(active_pids), len(overlaps)) * 42)
    left_x, right_x = 195, 510

    parts = [
        f'<svg viewBox="0 0 {w} {h}" class="telemetry-svg" role="img" aria-label="跨平台话题共振网络图">',
        '<text x="20" y="24" class="svg-axis-title">热榜信源平台</text>',
        f'<text x="{right_x}" y="24" class="svg-axis-title svg-cyan">跨平台共振话题（节点越大共振越强）</text>',
    ]

    p_pos: dict[str, float] = {}
    p_step = (h - 80) / max(1, len(active_pids) - 1) if len(active_pids) > 1 else 0
    for idx, pid in enumerate(active_pids):
        p_pos[pid] = (h / 2) if len(active_pids) == 1 else (58 + idx * p_step)

    t_pos: list[float] = []
    t_step = (h - 80) / max(1, len(overlaps) - 1) if len(overlaps) > 1 else 0
    for idx in range(len(overlaps)):
        t_pos.append((h / 2) if len(overlaps) == 1 else (58 + idx * t_step))

    for tidx, ov in enumerate(overlaps):
        ty = t_pos[tidx]
        for pid in ov.get("platforms", []):
            if pid not in p_pos:
                continue
            py = p_pos[pid]
            color = SOURCE_COLORS.get(pid, "#38bdf8")
            mx1 = left_x + 110
            mx2 = right_x - 110
            parts.append(
                f'<path d="M {left_x} {py:.1f} C {mx1} {py:.1f}, {mx2} {ty:.1f}, {right_x} {ty:.1f}" '
                f'fill="none" stroke="{color}" stroke-width="2" opacity="0.54" '
                f'class="res-link" data-topic="{tidx}" data-source="{html.escape(pid)}"/>'
            )

    for pid, py in p_pos.items():
        color = SOURCE_COLORS.get(pid, "#38bdf8")
        sname = html.escape((sources.get(pid) or {}).get("source_name", pid))
        parts.append(f'<g class="res-platform" data-source="{html.escape(pid)}">')
        parts.append(f'<rect x="18" y="{py - 14:.1f}" width="172" height="28" rx="3" fill="#0b1324" stroke="{color}" stroke-opacity="0.65"/>')
        parts.append(f'<circle cx="{left_x}" cy="{py:.1f}" r="4.5" fill="{color}"/>')
        parts.append(f'<text x="30" y="{py + 4:.1f}" class="svg-label" fill="#e2e8f0">{sname}</text>')
        parts.append("</g>")

    for tidx, ov in enumerate(overlaps):
        ty = t_pos[tidx]
        score = ov.get("resonance_score", 50)
        r = 5 + (score / 100.0) * 5
        tlabel = html.escape(_short(ov.get("topic", ""), 18))
        parts.append(f'<g class="res-topic" data-topic="{tidx}">')
        parts.append(f'<circle cx="{right_x}" cy="{ty:.1f}" r="{r + 4:.1f}" fill="rgba(34,211,238,0.12)"/>')
        parts.append(f'<circle cx="{right_x}" cy="{ty:.1f}" r="{r:.1f}" fill="#22d3ee"/>')
        parts.append(
            f'<text x="{right_x + 16}" y="{ty + 4:.1f}" class="svg-label" fill="#f8fafc" font-weight="600">'
            f'{tlabel} <tspan fill="#22d3ee" font-weight="400">({ov["platform_count"]}榜 · 指数{score})</tspan></text>'
        )
        parts.append("</g>")

    parts.append("</svg>")
    return "\n".join(parts)


def render_html(payload: dict) -> str:
    """Render a 100% Chinese, zero-dependency Obsidian Sci-Fi Telemetry Command Deck HTML dashboard."""
    localize.localize_payload(payload, auto_translate=False)
    sources = payload.get("sources") or {}
    overlaps = payload.get("overlaps") or []
    diff = payload.get("diff")
    analytics = payload.get("analytics") or {}
    gen_at = payload.get("generated_at") or ""
    briefing_zh = payload.get("briefing_zh") or ""

    online_cnt = sum(1 for s in sources.values() if s.get("status") != "error")
    total_scanned = sum(s.get("scanned_count") or 0 for s in sources.values())
    total_returned = sum(len(s.get("entries") or []) for s in sources.values())

    slope_svg = _build_slopegraph_svg(payload)
    delta_svg = _build_delta_bars_svg(payload)
    turnover_svg = _build_turnover_svg(payload)
    resonance_svg = _build_resonance_svg(payload)

    # GitHub 编程语言频谱条
    langs = analytics.get("language_breakdown") or []
    total_lang = sum(x["count"] for x in langs) or 1
    lang_segs = []
    lang_legend = []
    for idx, x in enumerate(langs):
        pct = x["count"] / total_lang * 100
        color = LANG_COLORS[idx % len(LANG_COLORS)]
        lname = html.escape(x["language"])
        lang_segs.append(
            f'<div class="lang-seg" style="width:{pct:.2f}%;background:{color}" title="{lname}：{x["count"]} 个项目（占比 {pct:.1f}%）"></div>'
        )
        lang_legend.append(
            f'<span class="lang-chip"><i style="background:{color}"></i>{lname} <b>{x["count"]}</b></span>'
        )

    # 信源健康遥测列表
    health_rows = []
    max_lat = max((s.get("latency_ms") or 0 for s in sources.values()), default=1) or 1
    for sid, src in sources.items():
        st = src.get("status", "error")
        color = SOURCE_COLORS.get(sid, "#38bdf8")
        lat = src.get("latency_ms") or 0
        lat_pct = min(100, lat / max_lat * 100) if lat else 4
        st_cls = "led-ok" if st == "ok" else ("led-warn" if st == "partial" else "led-err")
        st_tip = "正常在线" if st == "ok" else ("部分名次缺失" if st == "partial" else f"读取失败：{src.get('error', '')}")
        health_rows.append(
            f'<button class="health-row" data-jump-source="{html.escape(sid)}" type="button" title="点击筛选该平台条目（状态：{html.escape(st_tip)}）">'
            f'<span class="led {st_cls}"></span>'
            f'<span class="h-name">{html.escape(src.get("source_name", sid))}</span>'
            f'<span class="h-bar"><em style="width:{lat_pct:.0f}%;background:{color}"></em></span>'
            f'<span class="h-stat">{len(src.get("entries") or [])}条 · {lat}ms</span>'
            f'</button>'
        )

    safe_json = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    safe_colors = json.dumps(SOURCE_COLORS)

    diff_summary = (diff or {}).get("summary") or {}
    diff_kpi_html = ""
    if diff:
        diff_kpi_html = (
            f'<div class="kpi-pill kpi-cyan" title="相比上期基准首次进入榜单的条目数"><span>★ 新上榜</span><b>{diff_summary.get("new", 0)}</b></div>'
            f'<div class="kpi-pill kpi-green" title="相比上期名次提升的条目数"><span>▲ 上升</span><b>{diff_summary.get("rising", 0)}</b></div>'
            f'<div class="kpi-pill kpi-rose" title="相比上期名次回落的条目数"><span>▼ 下降</span><b>{diff_summary.get("falling", 0)}</b></div>'
        )

    if diff:
        hero_title = "排名跃迁斜率轨迹图"
        hero_guide = "读图指引：左侧为上期名次、右侧为本期名次；绿线向上代表排名飙升，红线向下代表名次回落，青色菱形为本期新上榜，左侧虚线为已下榜。点击条目可直接打开原文。"
    elif analytics.get("github_multi_period"):
        hero_title = "GitHub 多周期排名轨迹图"
        hero_guide = "读图指引：横向对比同一开源项目在「日榜 → 周榜 → 月榜」的排名走势，快速区分短期爆发黑马与长期常青项目。"
    else:
        hero_title = "多平台头部热度集中度对比曲线"
        hero_guide = "读图指引：将各平台第 1 名热度归一为 100% 展示前 10 名衰减曲线；曲线越陡峭说明头部爆款效应越强，越平缓说明热点分布越均匀。"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>领邦观潮｜多平台热点态势雷达大屏</title>
<style>
:root {{
  --bg-void: #040811;
  --bg-hull: #091120;
  --bg-panel: #0d172a;
  --bg-elev: #122038;
  --line-dim: rgba(148, 163, 184, 0.14);
  --line-cyan: rgba(34, 211, 238, 0.36);
  --txt-hi: #f1f5f9;
  --txt-mid: #94a3b8;
  --txt-lo: #64748b;
  --cyan: #22d3ee;
  --sky: #38bdf8;
  --emerald: #10b981;
  --amber: #f59e0b;
  --rose: #fb7185;
  --mono: "JetBrains Mono", "Cascadia Code", "Fira Code", Consolas, ui-monospace, monospace;
  --sans: "PingFang SC", "Microsoft YaHei", "Inter", system-ui, -apple-system, sans-serif;
}}
* {{ box-sizing: border-box; }}
html, body {{
  margin: 0; padding: 0; min-height: 100vh;
  background: var(--bg-void);
  color: var(--txt-hi);
  font-family: var(--sans);
  font-size: 14px;
  line-height: 1.55;
  -webkit-font-smoothing: antialiased;
}}
body {{
  background-image:
    radial-gradient(circle at 14% 8%, rgba(34, 211, 238, 0.09), transparent 36%),
    radial-gradient(circle at 86% 18%, rgba(16, 185, 129, 0.06), transparent 34%),
    linear-gradient(rgba(56, 189, 248, 0.03) 1px, transparent 1px),
    linear-gradient(90deg, rgba(56, 189, 248, 0.03) 1px, transparent 1px);
  background-size: 100% 100%, 100% 100%, 36px 36px, 36px 36px;
}}
a {{ color: inherit; text-decoration: none; }}
.shell {{ display: grid; grid-template-columns: 78px minmax(0, 1fr); min-height: 100vh; }}

/* 左侧战术遥测导航脊 */
.spine {{
  position: sticky; top: 0; height: 100vh;
  background: rgba(7, 13, 25, 0.94);
  border-right: 1px solid var(--line-dim);
  display: flex; flex-direction: column; align-items: center;
  padding: 16px 0; gap: 14px; z-index: 30;
  backdrop-filter: blur(10px);
}}
.radar-emblem {{ width: 42px; height: 42px; display: grid; place-items: center; }}
.radar-emblem svg {{ width: 42px; height: 42px; }}
.radar-sweep {{ transform-origin: 21px 21px; animation: sweep 5.5s linear infinite; }}
@keyframes sweep {{ from {{ transform: rotate(0deg); }} to {{ transform: rotate(360deg); }} }}
@media (prefers-reduced-motion: reduce) {{ .radar-sweep {{ animation: none; }} }}
.nav-group {{ display: flex; flex-direction: column; gap: 8px; width: 100%; align-items: center; margin-top: 6px; }}
.nav-btn {{
  width: 58px; height: 52px; border: 1px solid transparent; background: transparent;
  color: var(--txt-mid); cursor: pointer; border-radius: 4px;
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px;
  font-size: 11px; transition: all 0.16s ease; position: relative;
}}
.nav-btn b {{ font-family: var(--mono); font-size: 11px; letter-spacing: 0.04em; color: var(--txt-hi); }}
.nav-btn:hover {{ background: rgba(34, 211, 238, 0.08); color: var(--cyan); }}
.nav-btn.active {{
  background: rgba(34, 211, 238, 0.13);
  border-color: var(--line-cyan);
  color: var(--cyan);
}}
.nav-btn.active::before {{
  content: ""; position: absolute; left: -10px; top: 10px; bottom: 10px;
  width: 3px; background: var(--cyan); box-shadow: 0 0 10px var(--cyan);
}}
.spine-foot {{ margin-top: auto; display: flex; flex-direction: column; gap: 8px; align-items: center; }}
.util-btn {{
  width: 56px; height: 32px; border: 1px solid var(--line-dim); background: var(--bg-panel);
  color: var(--txt-mid); font-size: 11px; border-radius: 3px;
  cursor: pointer; transition: all 0.15s;
}}
.util-btn:hover {{ border-color: var(--cyan); color: var(--cyan); }}

/* 主控制区 */
.deck {{ display: flex; flex-direction: column; min-width: 0; }}
.topbar {{
  position: sticky; top: 0; z-index: 20;
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 14px;
  padding: 12px 24px;
  background: rgba(6, 11, 22, 0.9);
  border-bottom: 1px solid var(--line-dim);
  backdrop-filter: blur(12px);
}}
.brand-block {{ display: flex; flex-direction: column; gap: 2px; }}
.brand-title {{ font-weight: 700; font-size: 16px; letter-spacing: 0.04em; display: flex; align-items: center; gap: 10px; }}
.brand-tag {{
  font-size: 11px; padding: 2px 9px; font-weight: 600;
  background: rgba(34, 211, 238, 0.13); border: 1px solid var(--line-cyan); color: var(--cyan);
  clip-path: polygon(6px 0, 100% 0, 100% calc(100% - 6px), calc(100% - 6px) 100%, 0 100%, 0 6px);
}}
.clock-line {{ font-family: var(--mono); font-size: 11.5px; color: var(--txt-mid); font-variant-numeric: tabular-nums; }}
.kpi-strip {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
.kpi-pill {{
  display: flex; align-items: baseline; gap: 6px; padding: 5px 11px;
  background: var(--bg-panel); border: 1px solid var(--line-dim);
  font-variant-numeric: tabular-nums;
  clip-path: polygon(0 0, calc(100% - 7px) 0, 100% 7px, 100% 100%, 7px 100%, 0 calc(100% - 7px));
}}
.kpi-pill span {{ font-size: 11px; color: var(--txt-mid); }}
.kpi-pill b {{ font-family: var(--mono); font-size: 13.5px; color: var(--txt-hi); }}
.kpi-cyan b {{ color: var(--cyan); }}
.kpi-green b {{ color: var(--emerald); }}
.kpi-rose b {{ color: var(--rose); }}

/* 本期观潮中文导读简报条 */
.briefing-bar {{
  margin: 16px 24px 0;
  padding: 12px 16px;
  background: linear-gradient(90deg, rgba(34, 211, 238, 0.11), rgba(16, 185, 129, 0.05) 65%, rgba(13, 23, 42, 0.85));
  border: 1px solid rgba(34, 211, 238, 0.3);
  border-left: 3.5px solid var(--cyan);
  display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap;
}}
.briefing-label {{
  font-size: 12px; font-weight: 700; color: var(--cyan); white-space: nowrap;
  padding: 1px 8px; background: rgba(34, 211, 238, 0.15); border-radius: 2px;
}}
.briefing-text {{ font-size: 13.5px; color: #e2e8f0; flex: 1; min-width: 240px; }}

/* 切角战术面板 */
.workspace {{ padding: 18px 24px 44px; max-width: 1560px; width: 100%; margin: 0 auto; }}
.sector {{ display: none; animation: fadeIn 0.2s ease; }}
.sector.active {{ display: block; }}
@keyframes fadeIn {{ from {{ opacity: 0; transform: translateY(4px); }} to {{ opacity: 1; transform: none; }} }}

.hud-panel {{
  position: relative;
  background: linear-gradient(165deg, rgba(14, 24, 44, 0.92), rgba(9, 16, 30, 0.96));
  border: 1px solid var(--line-dim);
  padding: 16px 18px;
}}
.hud-panel::before, .hud-panel::after {{
  content: ""; position: absolute; width: 10px; height: 10px; pointer-events: none;
  border-color: var(--cyan); border-style: solid; opacity: 0.72;
}}
.hud-panel::before {{ top: -1px; left: -1px; border-width: 1.5px 0 0 1.5px; }}
.hud-panel::after {{ bottom: -1px; right: -1px; border-width: 0 1.5px 1.5px 0; }}
.panel-head {{
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px;
  padding-bottom: 10px; margin-bottom: 10px;
  border-bottom: 1px solid rgba(148, 163, 184, 0.1);
}}
.panel-kicker {{ font-size: 14px; font-weight: 700; color: var(--cyan); letter-spacing: 0.03em; }}
.panel-sub {{ font-size: 12px; color: var(--txt-mid); margin-top: 2px; }}

/* 读图指引胶囊 */
.guide-note {{
  margin: 0 0 12px; padding: 7px 11px;
  background: rgba(15, 23, 42, 0.78); border: 1px dashed rgba(56, 189, 248, 0.25);
  font-size: 12px; color: #cbd5e1; border-radius: 3px;
}}

/* 非对称布局 */
.bento-overview {{ display: grid; grid-template-columns: minmax(0, 1.75fr) minmax(320px, 1fr); gap: 18px; align-items: start; }}
.stack-col {{ display: flex; flex-direction: column; gap: 18px; min-width: 0; }}
.split-2 {{ display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr); gap: 18px; margin-top: 18px; }}

/* SVG 样式 */
.telemetry-svg {{ width: 100%; height: auto; display: block; overflow: visible; }}
.svg-axis-title {{ font-family: var(--sans); font-size: 11.5px; font-weight: 600; fill: #94a3b8; }}
.svg-cyan {{ fill: #22d3ee; }}
.svg-tick {{ font-family: var(--mono); font-size: 10.5px; fill: #94a3b8; font-variant-numeric: tabular-nums; }}
.svg-label {{ font-family: var(--sans); font-size: 11.5px; }}
.svg-mini {{ font-family: var(--mono); font-size: 10px; fill: #040811; font-weight: 700; }}
.slope-item {{ transition: opacity 0.15s; cursor: pointer; }}
.res-link {{ transition: opacity 0.18s, stroke-width 0.18s; }}
.res-topic, .res-platform {{ cursor: pointer; }}

/* 视图切换标签 */
.stage-tabs {{ display: flex; gap: 6px; flex-wrap: wrap; }}
.stage-tab {{
  font-size: 12px; padding: 4px 11px;
  background: transparent; border: 1px solid var(--line-dim); color: var(--txt-mid);
  cursor: pointer; border-radius: 2px;
}}
.stage-tab.active {{ border-color: var(--cyan); color: var(--cyan); background: rgba(34, 211, 238, 0.11); font-weight: 600; }}
.stage-pane {{ display: none; }}
.stage-pane.active {{ display: block; }}

/* 编程语言频谱条 */
.lang-ribbon {{ display: flex; height: 11px; width: 100%; gap: 2px; margin: 10px 0; overflow: hidden; }}
.lang-seg {{ height: 100%; transition: opacity 0.15s; }}
.lang-seg:hover {{ opacity: 0.78; }}
.lang-legend {{ display: flex; flex-wrap: wrap; gap: 10px; font-size: 12px; color: var(--txt-mid); }}
.lang-chip {{ display: inline-flex; align-items: center; gap: 5px; }}
.lang-chip i {{ width: 8px; height: 8px; border-radius: 1px; display: inline-block; }}
.lang-chip b {{ font-family: var(--mono); color: var(--txt-hi); }}

/* 信源在线状态条 */
.health-list {{ display: flex; flex-direction: column; gap: 7px; }}
.health-row {{
  width: 100%; display: grid; grid-template-columns: 10px 142px 1fr auto; align-items: center; gap: 10px;
  padding: 7px 10px; background: rgba(15, 25, 45, 0.65); border: 1px solid rgba(148, 163, 184, 0.1);
  color: var(--txt-hi); cursor: pointer; text-align: left; transition: border-color 0.15s;
}}
.health-row:hover {{ border-color: var(--cyan); }}
.led {{ width: 7px; height: 7px; border-radius: 50%; }}
.led-ok {{ background: var(--emerald); box-shadow: 0 0 8px var(--emerald); }}
.led-warn {{ background: var(--amber); box-shadow: 0 0 8px var(--amber); }}
.led-err {{ background: var(--rose); box-shadow: 0 0 8px var(--rose); }}
.h-name {{ font-size: 12.5px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.h-bar {{ height: 5px; background: rgba(148, 163, 184, 0.12); overflow: hidden; display: block; }}
.h-bar em {{ display: block; height: 100%; }}
.h-stat {{ font-family: var(--mono); font-size: 11px; color: var(--txt-mid); font-variant-numeric: tabular-nums; }}

/* 动态卡片与双语排版 */
.feed-list {{ display: flex; flex-direction: column; gap: 9px; max-height: 440px; overflow-y: auto; padding-right: 4px; }}
.feed-card {{
  padding: 10px 12px; background: rgba(10, 18, 34, 0.74);
  border-left: 2.5px solid var(--sky); border-top: 1px solid rgba(148, 163, 184, 0.08);
  display: flex; flex-direction: column; gap: 4px;
}}
.feed-card:hover {{ background: rgba(18, 32, 56, 0.88); }}
.feed-meta {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 11.5px; color: var(--txt-mid); }}
.feed-title {{ font-size: 13.5px; font-weight: 600; color: var(--txt-hi); }}
.feed-title:hover {{ color: var(--cyan); }}
.orig-sub {{ font-size: 11.5px; color: var(--txt-lo); word-break: break-word; }}
.zh-explain {{
  margin-top: 4px; font-size: 12.5px; color: #cbd5e1;
  display: flex; gap: 6px; align-items: baseline; flex-wrap: wrap;
}}
.zh-pill {{
  font-size: 10.5px; padding: 0 5px; border-radius: 2px;
  background: rgba(34, 211, 238, 0.14); color: var(--cyan); border: 1px solid rgba(34, 211, 238, 0.3);
  flex-shrink: 0;
}}

/* 徽章 */
.badge {{
  display: inline-flex; align-items: center; padding: 1px 6px;
  font-size: 11px; border-radius: 2px; font-variant-numeric: tabular-nums; white-space: nowrap;
}}
.b-new {{ background: rgba(34, 211, 238, 0.16); color: var(--cyan); border: 1px solid rgba(34, 211, 238, 0.35); }}
.b-up {{ background: rgba(16, 185, 129, 0.16); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.35); }}
.b-dn {{ background: rgba(251, 113, 133, 0.16); color: #fda4af; border: 1px solid rgba(251, 113, 133, 0.35); }}
.b-eq {{ background: rgba(148, 163, 184, 0.12); color: var(--txt-mid); }}
.b-tag {{ background: rgba(56, 189, 248, 0.1); color: #7dd3fc; border: 1px solid rgba(56, 189, 248, 0.22); }}

/* 共振对比卡片 */
.res-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(360px, 1fr)); gap: 14px; margin-top: 16px; }}
.res-card {{
  padding: 14px 16px; background: rgba(11, 19, 36, 0.86); border: 1px solid var(--line-dim);
  display: flex; flex-direction: column; gap: 9px; transition: border-color 0.15s;
}}
.res-card.highlight {{ border-color: var(--cyan); box-shadow: 0 0 18px rgba(34, 211, 238, 0.14); }}
.res-card-head {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; }}
.res-topic-name {{ font-weight: 700; font-size: 15px; color: var(--cyan); }}
.res-summary {{ font-size: 12px; color: var(--txt-mid); }}
.res-item-row {{ font-size: 12.5px; display: flex; gap: 8px; align-items: baseline; }}
.res-src-pill {{ font-size: 10.5px; padding: 1px 6px; border-radius: 2px; flex-shrink: 0; color: #040811; font-weight: 700; }}

/* 全量检索矩阵 */
.toolbar {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 14px; }}
.search-box {{
  flex: 1; min-width: 240px; padding: 8px 12px;
  background: var(--bg-hull); border: 1px solid var(--line-dim); color: var(--txt-hi);
  font-family: var(--sans); font-size: 13px; outline: none;
}}
.search-box:focus {{ border-color: var(--cyan); }}
.chip-bar {{ display: flex; flex-wrap: wrap; gap: 6px; }}
.filter-chip {{
  padding: 5px 10px; font-size: 12px; cursor: pointer;
  background: var(--bg-hull); border: 1px solid var(--line-dim); color: var(--txt-mid);
}}
.filter-chip.active {{ border-color: var(--cyan); color: var(--cyan); background: rgba(34, 211, 238, 0.12); font-weight: 600; }}
.sort-select {{
  padding: 7px 10px; background: var(--bg-hull); border: 1px solid var(--line-dim);
  color: var(--txt-hi); font-size: 12px;
}}
.matrix-wrap {{ overflow-x: auto; }}
.matrix-table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
.matrix-table th {{
  text-align: left; padding: 9px 10px; font-size: 12px; font-weight: 600;
  color: var(--txt-mid); border-bottom: 1px solid var(--line-cyan); white-space: nowrap;
}}
.matrix-table td {{ padding: 11px 10px; border-bottom: 1px solid rgba(148, 163, 184, 0.08); vertical-align: top; }}
.matrix-table tr:hover td {{ background: rgba(34, 211, 238, 0.04); }}
.rank-num {{ font-family: var(--mono); font-weight: 700; color: var(--cyan); font-variant-numeric: tabular-nums; white-space: nowrap; }}
.desc-sub {{ font-size: 12px; color: var(--txt-lo); margin-top: 4px; max-width: 640px; }}
.metric-bar-wrap {{ display: flex; flex-direction: column; gap: 4px; min-width: 115px; font-family: var(--mono); font-size: 12px; font-variant-numeric: tabular-nums; }}
.metric-track {{ height: 4px; background: rgba(148, 163, 184, 0.12); width: 100%; }}
.metric-track i {{ display: block; height: 100%; }}

.tip-banner {{
  margin-top: 14px; padding: 10px 14px;
  background: rgba(34, 211, 238, 0.07); border-left: 3px solid var(--cyan);
  font-size: 12.5px; color: #cbd5e1;
}}
.empty-telemetry {{ padding: 28px; text-align: center; color: var(--txt-mid); border: 1px dashed var(--line-dim); }}
.empty-code {{ font-size: 13px; font-weight: 600; color: var(--cyan); margin-bottom: 6px; }}

@media (max-width: 980px) {{
  .shell {{ grid-template-columns: 1fr; }}
  .spine {{
    position: sticky; top: 0; height: auto; flex-direction: row;
    padding: 8px 14px; border-right: none; border-bottom: 1px solid var(--line-dim);
  }}
  .nav-group {{ flex-direction: row; margin-top: 0; width: auto; }}
  .nav-btn.active::before {{ left: 8px; right: 8px; top: auto; bottom: -9px; width: auto; height: 2px; }}
  .spine-foot {{ margin-top: 0; margin-left: auto; flex-direction: row; }}
  .bento-overview, .split-2 {{ grid-template-columns: 1fr; }}
  .briefing-bar {{ margin: 12px 16px 0; }}
  .workspace {{ padding: 14px 16px 36px; }}
}}
</style>
</head>
<body>
<div class="shell">
  <aside class="spine" aria-label="视图切换导航">
    <div class="radar-emblem" title="LeadBondTrend｜领邦观潮">
      <svg viewBox="0 0 42 42">
        <circle cx="21" cy="21" r="18" fill="none" stroke="rgba(34,211,238,0.28)" stroke-width="1"/>
        <circle cx="21" cy="21" r="11" fill="none" stroke="rgba(34,211,238,0.2)" stroke-width="1" stroke-dasharray="2 2"/>
        <line x1="21" y1="3" x2="21" y2="39" stroke="rgba(34,211,238,0.16)" stroke-width="1"/>
        <line x1="3" y1="21" x2="39" y2="21" stroke="rgba(34,211,238,0.16)" stroke-width="1"/>
        <path class="radar-sweep" d="M21,21 L21,3 A18,18 0 0,1 36,12 Z" fill="rgba(34,211,238,0.28)"/>
        <circle cx="21" cy="21" r="2.6" fill="#22d3ee"/>
      </svg>
    </div>
    <nav class="nav-group">
      <button class="nav-btn active" data-sector="overview" type="button"><b>01</b><span>态势总览</span></button>
      <button class="nav-btn" data-sector="diff" type="button"><b>02</b><span>跃迁对比</span></button>
      <button class="nav-btn" data-sector="resonance" type="button"><b>03</b><span>跨源共振</span></button>
      <button class="nav-btn" data-sector="matrix" type="button"><b>04</b><span>全量矩阵</span></button>
    </nav>
    <div class="spine-foot">
      <button class="util-btn" id="btnExportJson" type="button" title="导出完整 JSON 数据快照">导JSON</button>
      <button class="util-btn" id="btnExportMd" type="button" title="导出当前筛选结果为 Markdown 表格">导文档</button>
    </div>
  </aside>

  <div class="deck">
    <header class="topbar">
      <div class="brand-block">
        <div class="brand-title">
          <span>领邦观潮 · 多平台热点态势雷达</span>
          <span class="brand-tag">LeadBondTrend V2</span>
        </div>
        <div class="clock-line">抓取时间：{html.escape(_fmt_cst(gen_at))}</div>
      </div>
      <div class="kpi-strip">
        <div class="kpi-pill" title="成功连通并返回榜单的平台数 / 请求总数"><span>在线平台</span><b>{online_cnt}/{len(sources)}</b></div>
        <div class="kpi-pill" title="各平台原始热榜参与扫描的条目总数"><span>扫描总数</span><b>{total_scanned}</b></div>
        <div class="kpi-pill" title="经过条数与条件筛选后呈现的热点总数"><span>展示热点</span><b>{total_returned}</b></div>
        <div class="kpi-pill kpi-cyan" title="同时出现在 2 个及以上平台的重合话题数"><span>跨源共振</span><b>{len(overlaps)}</b></div>
        {diff_kpi_html}
      </div>
    </header>

    {f'<div class="briefing-bar"><span class="briefing-label">本期观潮导读</span><div class="briefing-text">{html.escape(briefing_zh)}</div></div>' if briefing_zh else ''}

    <main class="workspace">
      <!-- 01 态势总览 -->
      <section class="sector active" id="sector-overview">
        <div class="bento-overview">
          <div class="stack-col">
            <div class="hud-panel">
              <div class="panel-head">
                <div>
                  <div class="panel-kicker">{hero_title}</div>
                  <div class="panel-sub">切换右上角标签可在「跃迁对比」「跨源共振」「涨跌/延迟柱图」之间实时切换</div>
                </div>
                <div class="stage-tabs">
                  <button class="stage-tab active" data-stage="slope" type="button">跃迁/对比图</button>
                  <button class="stage-tab" data-stage="res" type="button">跨源共振图</button>
                  <button class="stage-tab" data-stage="delta" type="button">涨跌/耗时柱图</button>
                </div>
              </div>
              <div class="stage-pane active" id="stage-slope">
                <div class="guide-note">{hero_guide}</div>
                {slope_svg}
              </div>
              <div class="stage-pane" id="stage-res">
                <div class="guide-note">读图指引：左侧为各热榜平台，右侧为跨平台重合话题；连线表示该话题在哪些平台同时上榜，共振指数（满分 100）越高说明全网关注度越一致。</div>
                {resonance_svg}
              </div>
              <div class="stage-pane" id="stage-delta">
                <div class="guide-note">{"读图指引：中轴为 0，右侧绿色柱代表名次上升幅度，左侧红色柱代表名次回落幅度，用于一眼识别飙升最快与降温最快的热点。" if diff else "读图指引：横向对比各平台本次实时抓取的接口响应耗时（毫秒）与精选/扫描条数。"}</div>
                {delta_svg}
              </div>
            </div>

            {f'''<div class="hud-panel">
              <div class="panel-head">
                <div>
                  <div class="panel-kicker">GitHub 上榜编程语言频谱</div>
                  <div class="panel-sub">统计本期 GitHub 开源热榜共 {total_lang} 个仓库的主开发语言占比（悬停色块查看精确比例）</div>
                </div>
              </div>
              <div class="lang-ribbon">{"".join(lang_segs)}</div>
              <div class="lang-legend">{"".join(lang_legend)}</div>
            </div>''' if langs else ''}
          </div>

          <div class="stack-col">
            <div class="hud-panel">
              <div class="panel-head">
                <div>
                  <div class="panel-kicker">信源在线遥测</div>
                  <div class="panel-sub">绿灯表示正常连通，点击任一平台直接跳转到该平台的中文解读明细</div>
                </div>
              </div>
              <div class="health-list">{"".join(health_rows)}</div>
            </div>

            <div class="hud-panel">
              <div class="panel-head">
                <div>
                  <div class="panel-kicker">本期重点动态速览</div>
                  <div class="panel-sub">优先聚合排名飙升最快、新上榜及各平台榜首热点（附中文解读）</div>
                </div>
              </div>
              <div class="feed-list" id="overviewFeed"></div>
            </div>
          </div>
        </div>
      </section>

      <!-- 02 跃迁与对比 -->
      <section class="sector" id="sector-diff">
        <div class="hud-panel">
          <div class="panel-head">
            <div>
              <div class="panel-kicker">{hero_title}</div>
              <div class="panel-sub">{"对比基准：" + html.escape(_fmt_cst(diff.get("baseline_at"))) + " → 当前：" + html.escape(_fmt_cst(diff.get("current_at"))) if diff else "当前为单期快照，自动展示多周期 / 多平台热度分布对比"}</div>
            </div>
          </div>
          <div class="guide-note">{hero_guide}</div>
          {slope_svg}
          {"" if diff else '<div class="tip-banner">提示：运行 <code>python3 scripts/radar.py --source all --save snap1.json</code> 保存基线快照，稍后再用 <code>--diff snap1.json --auto-zh --html diff.html</code> 即可解锁完整的历史排名跃迁、新上榜与飙升对比图表。</div>'}
        </div>

        <div class="split-2">
          <div class="hud-panel">
            <div class="panel-head">
              <div class="panel-kicker">{"双向排名涨跌幅对比" if diff else "各平台采集耗时与覆盖对比"}</div>
            </div>
            <div class="guide-note">{"读图指引：绿色向右越长表示排名跃升越多，红色向左越长表示名次回落越多。" if diff else "读图指引：直观对比各公开榜单接口响应速度与扫描覆盖量。"}</div>
            {delta_svg}
          </div>
          <div class="hud-panel">
            <div class="panel-head">
              <div class="panel-kicker">{"各平台榜单换血构成" if turnover_svg else "各平台榜首热点横向对照"}</div>
            </div>
            <div class="guide-note">{"读图指引：青色（新上榜）占比越高，说明该平台热点迭代越剧烈；灰色（持平）越多说明榜单越稳定。" if turnover_svg else "读图指引：并列呈现当前各平台排名第 1 的头号热点及其中文解读。"}</div>
            {turnover_svg if turnover_svg else '<div class="feed-list" id="leadersCompare"></div>'}
          </div>
        </div>
      </section>

      <!-- 03 跨源共振 -->
      <section class="sector" id="sector-resonance">
        <div class="hud-panel">
          <div class="panel-head">
            <div>
              <div class="panel-kicker">跨平台话题共振星图</div>
              <div class="panel-sub">自动打通中英文同义实体（如 NVIDIA/英伟达、AI/人工智能、Agent/智能体）；悬停节点可高亮跨源连线与下方解读卡片</div>
            </div>
          </div>
          <div class="guide-note">读图指引：右侧节点越大表示该话题在越多平台同时上榜；鼠标移到任意平台或话题上，即可隔离查看该主题在不同平台的关注切入点。</div>
          {resonance_svg}
        </div>
        <div class="res-grid" id="resonanceCards"></div>
      </section>

      <!-- 04 全量检索矩阵 -->
      <section class="sector" id="sector-matrix">
        <div class="hud-panel">
          <div class="panel-head">
            <div>
              <div class="panel-kicker">全量热点双语检索矩阵</div>
              <div class="panel-sub" id="matrixCount"></div>
            </div>
          </div>
          <div class="toolbar">
            <input class="search-box" id="matrixSearch" type="search" placeholder="输入中英文关键词实时搜索标题、中文解读、标签、作者或编程语言...">
            <select class="sort-select" id="matrixSort">
              <option value="rank">按原榜名次排序</option>
              <option value="metric">按热度指标降序</option>
              <option value="delta">按排名升幅优先</option>
            </select>
          </div>
          <div class="toolbar">
            <div class="chip-bar" id="sourceChips"></div>
            <div class="chip-bar" id="diffChips"></div>
          </div>
          <div class="matrix-wrap">
            <table class="matrix-table">
              <thead>
                <tr>
                  <th>名次</th>
                  <th>来源平台</th>
                  <th>变化状态</th>
                  <th>热点标题与中文解读（附原文溯源）</th>
                  <th>平台热度指标</th>
                  <th>标签 / 发布时间</th>
                </tr>
              </thead>
              <tbody id="matrixBody"></tbody>
            </table>
          </div>
        </div>
      </section>
    </main>
  </div>
</div>

<script>
const DATA = {safe_json};
const COLORS = {safe_colors};

function esc(s) {{
  return String(s ?? "").replace(/[&<>"']/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[c]));
}}
function fmtNum(n) {{
  if (n === null || n === undefined || typeof n === "boolean") return "—";
  if (typeof n !== "number") return String(n);
  if (Math.abs(n) >= 10000000) return Math.round(n / 10000) + "万";
  if (Math.abs(n) >= 1000000) return (n / 1000000).toFixed(2) + "M";
  if (Math.abs(n) >= 10000) return (n / 1000).toFixed(1) + "k";
  return n.toLocaleString();
}}
function fmtCstShort(iso) {{
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso).slice(0, 16);
  const cst = new Date(d.getTime() + 8 * 3600 * 1000);
  const p = n => String(n).padStart(2, "0");
  return `${{cst.getUTCMonth() + 1}}-${{p(cst.getUTCDate())}} ${{p(cst.getUTCHours())}}:${{p(cst.getUTCMinutes())}} 北京时间`;
}}

const diffMap = new Map();
if (DATA.diff && DATA.diff.by_source) {{
  Object.values(DATA.diff.by_source).forEach(s => {{
    (s.items || []).forEach(it => diffMap.set(it.entry_key, it));
    (s.dropped || []).forEach(it => diffMap.set(it.entry_key, it));
  }});
}}

const entryByKey = new Map();
const allEntries = [];
const maxBySource = {{}};
Object.entries(DATA.sources || {{}}).forEach(([sid, src]) => {{
  const list = src.entries || [];
  let maxM = 1;
  list.forEach(e => {{ if (typeof e.primary_metric === "number" && e.primary_metric > maxM) maxM = e.primary_metric; }});
  maxBySource[sid] = maxM;
  list.forEach(e => {{
    const d = diffMap.get(e.entry_key);
    const enriched = {{
      ...e,
      source_id: sid,
      source_name: src.source_name || sid,
      diff_state: d ? d.state : "none",
      rank_delta: d ? d.rank_delta : null,
      metric_delta: d ? d.metric_delta : null,
    }};
    allEntries.push(enriched);
    if (e.entry_key) entryByKey.set(e.entry_key, enriched);
  }});
}});

function diffBadge(state, delta) {{
  if (state === "new") return '<span class="badge b-new">★ 新上榜</span>';
  if (state === "rising") return `<span class="badge b-up">▲ 上升 +${{delta}}</span>`;
  if (state === "falling") return `<span class="badge b-dn">▼ 下降 ${{delta}}</span>`;
  if (state === "steady") return '<span class="badge b-eq">▬ 持平</span>';
  return '<span class="badge b-eq">● 实时</span>';
}}

function switchSector(name) {{
  document.querySelectorAll(".nav-btn").forEach(b => b.classList.toggle("active", b.dataset.sector === name));
  document.querySelectorAll(".sector").forEach(s => s.classList.toggle("active", s.id === "sector-" + name));
}}
document.querySelectorAll(".nav-btn").forEach(b => b.addEventListener("click", () => switchSector(b.dataset.sector)));

document.querySelectorAll(".stage-tab").forEach(btn => {{
  btn.addEventListener("click", () => {{
    const key = btn.dataset.stage;
    document.querySelectorAll(".stage-tab").forEach(x => x.classList.toggle("active", x === btn));
    document.querySelectorAll(".stage-pane").forEach(p => p.classList.toggle("active", p.id === "stage-" + key));
  }});
}});

// 重点动态速览
const feedEl = document.getElementById("overviewFeed");
const highlightItems = DATA.diff
  ? [...(DATA.diff.top_rising || []).slice(0, 5), ...(DATA.diff.top_new || []).slice(0, 5)]
  : allEntries.filter(e => e.rank <= 2).slice(0, 10);

feedEl.innerHTML = highlightItems.map(it => {{
  const full = entryByKey.get(it.entry_key) || it;
  const sid = it.source_id;
  const color = COLORS[sid] || "#38bdf8";
  const rank = it.curr_rank ?? it.rank;
  const metric = it.curr_metric ?? it.primary_metric;
  const mLabel = it.metric_label ?? it.primary_metric_label ?? "";
  const state = it.state ?? it.diff_state ?? "none";
  const mainTitle = full.title_zh || it.title_zh || it.title;
  const rawTitle = (full.title_zh || it.title_zh) && it.title !== mainTitle ? `<div class="orig-sub">原文：${{esc(it.title)}}</div>` : "";
  const sumZh = full.summary_zh ? `<div class="zh-explain"><span class="zh-pill">解读</span><span>${{esc(full.summary_zh)}}</span></div>` : "";
  return `<div class="feed-card" style="border-left-color:${{color}}">
    <div class="feed-meta">
      <span>${{esc(it.source_name)}} · 第 ${{rank}} 名</span>
      ${{diffBadge(state, it.rank_delta)}}
    </div>
    <a class="feed-title" href="${{esc(it.url)}}" target="_blank" rel="noopener">${{esc(mainTitle)}}</a>
    ${{rawTitle}}
    ${{sumZh}}
    <div class="feed-meta"><span>${{fmtNum(metric)}} ${{esc(mLabel)}}</span></div>
  </div>`;
}}).join("") || '<div class="empty-telemetry">暂无动态数据</div>';

// 单期快照时的各平台榜首对照
const leadersEl = document.getElementById("leadersCompare");
if (leadersEl) {{
  leadersEl.innerHTML = Object.entries(DATA.sources || {{}}).map(([sid, src]) => {{
    const top = (src.entries || [])[0];
    if (!top) return "";
    const color = COLORS[sid] || "#38bdf8";
    const mainTitle = top.title_zh || top.title;
    const rawLine = top.title_zh && top.title_zh !== top.title ? `<div class="orig-sub">原文：${{esc(top.title)}}</div>` : "";
    const sumLine = top.summary_zh ? `<div class="zh-explain"><span class="zh-pill">解读</span><span>${{esc(top.summary_zh)}}</span></div>` : "";
    return `<div class="feed-card" style="border-left-color:${{color}}">
      <div class="feed-meta"><span style="color:${{color}};font-weight:600">${{esc(src.source_name)}} 榜首</span><span>${{fmtNum(top.primary_metric)}} ${{esc(top.primary_metric_label)}}</span></div>
      <a class="feed-title" href="${{esc(top.url)}}" target="_blank" rel="noopener">${{esc(mainTitle)}}</a>
      ${{rawLine}}${{sumLine}}
    </div>`;
  }}).join("");
}}

// 跨源共振卡片 + 悬停联动
const resCardsEl = document.getElementById("resonanceCards");
const overlaps = DATA.overlaps || [];
resCardsEl.innerHTML = overlaps.map((ov, idx) => {{
  const rows = (ov.items || []).map(it => {{
    const c = COLORS[it.source_id] || "#38bdf8";
    const tShow = it.title_zh || it.title;
    return `<div class="res-item-row">
      <span class="res-src-pill" style="background:${{c}}">${{esc(it.source_name)}} #${{it.rank}}</span>
      <a href="${{esc(it.url)}}" target="_blank" rel="noopener">${{esc(tShow)}}</a>
    </div>`;
  }}).join("");
  const sumNote = ov.summary_zh ? `<div class="res-summary">${{esc(ov.summary_zh)}}</div>` : "";
  return `<div class="res-card" data-topic="${{idx}}">
    <div class="res-card-head">
      <span class="res-topic-name">${{esc(ov.topic)}}</span>
      <span class="badge b-new">共振指数 ${{ov.resonance_score}} · 跨 ${{ov.platform_count}} 榜</span>
    </div>
    ${{sumNote}}
    ${{rows}}
  </div>`;
}}).join("");

function focusResonance(topicIdx, sourceId) {{
  document.querySelectorAll(".res-link").forEach(el => {{
    const match = (topicIdx !== null && el.dataset.topic === String(topicIdx)) || (sourceId !== null && el.dataset.source === sourceId);
    el.style.opacity = (topicIdx === null && sourceId === null) ? "0.54" : (match ? "1" : "0.08");
    el.style.strokeWidth = match ? "3.2" : "2";
  }});
  document.querySelectorAll(".res-card").forEach(el => {{
    el.classList.toggle("highlight", topicIdx !== null && el.dataset.topic === String(topicIdx));
  }});
}}
document.querySelectorAll(".res-topic").forEach(g => {{
  g.addEventListener("mouseenter", () => focusResonance(g.dataset.topic, null));
  g.addEventListener("mouseleave", () => focusResonance(null, null));
}});
document.querySelectorAll(".res-platform").forEach(g => {{
  g.addEventListener("mouseenter", () => focusResonance(null, g.dataset.source));
  g.addEventListener("mouseleave", () => focusResonance(null, null));
}});

// 全量矩阵检索与排序
let activeSource = "all";
let activeDiff = "all";

const sourceChipsEl = document.getElementById("sourceChips");
const srcKeys = ["all", ...Object.keys(DATA.sources || {{}})];
function renderSourceChips() {{
  sourceChipsEl.innerHTML = srcKeys.map(k => {{
    const lbl = k === "all" ? "全部平台" : (DATA.sources[k].source_name || k);
    return `<button class="filter-chip ${{activeSource === k ? "active" : ""}}" data-src="${{esc(k)}}" type="button">${{esc(lbl)}}</button>`;
  }}).join("");
  sourceChipsEl.querySelectorAll(".filter-chip").forEach(btn => btn.addEventListener("click", () => {{
    activeSource = btn.dataset.src;
    renderSourceChips();
    renderMatrix();
  }}));
}}

const diffChipsEl = document.getElementById("diffChips");
if (DATA.diff) {{
  const states = [["all","全部变化"],["new","★ 新上榜"],["rising","▲ 排名上升"],["falling","▼ 排名下降"],["steady","▬ 排名持平"]];
  function renderDiffChips() {{
    diffChipsEl.innerHTML = states.map(([k, lbl]) =>
      `<button class="filter-chip ${{activeDiff === k ? "active" : ""}}" data-st="${{k}}" type="button">${{lbl}}</button>`
    ).join("");
    diffChipsEl.querySelectorAll(".filter-chip").forEach(btn => btn.addEventListener("click", () => {{
      activeDiff = btn.dataset.st;
      renderDiffChips();
      renderMatrix();
    }}));
  }}
  renderDiffChips();
}}

function getFilteredEntries() {{
  const q = (document.getElementById("matrixSearch").value || "").trim().toLowerCase();
  const sortBy = document.getElementById("matrixSort").value;
  let rows = allEntries.filter(e => {{
    if (activeSource !== "all" && e.source_id !== activeSource) return false;
    if (activeDiff !== "all" && e.diff_state !== activeDiff) return false;
    if (q) {{
      const hay = [e.title, e.title_zh, e.description, e.summary_zh, e.language, e.author, ...(e.tags || [])].join(" ").toLowerCase();
      if (!hay.includes(q)) return false;
    }}
    return true;
  }});
  if (sortBy === "metric") {{
    rows = [...rows].sort((a, b) => (b.primary_metric || -1) - (a.primary_metric || -1));
  }} else if (sortBy === "delta") {{
    rows = [...rows].sort((a, b) => (b.rank_delta ?? (b.diff_state === "new" ? 999 : -999)) - (a.rank_delta ?? (a.diff_state === "new" ? 999 : -999)));
  }} else {{
    rows = [...rows].sort((a, b) => (a.rank || 999) - (b.rank || 999));
  }}
  return rows;
}}

function renderMatrix() {{
  const rows = getFilteredEntries();
  document.getElementById("matrixCount").textContent = `当前显示 ${{rows.length}} / 共 ${{allEntries.length}} 条热点（外文条目自动附带中文解读与原文链接）`;
  document.getElementById("matrixBody").innerHTML = rows.map(e => {{
    const c = COLORS[e.source_id] || "#38bdf8";
    const pct = typeof e.primary_metric === "number" ? Math.min(100, Math.round(e.primary_metric / (maxBySource[e.source_id] || 1) * 100)) : 0;
    const tags = (e.tags || []).slice(0, 3).map(t => `<span class="badge b-tag">${{esc(t)}}</span>`).join(" ");
    const disc = e.discussion_url && e.discussion_url !== e.url
      ? ` <a href="${{esc(e.discussion_url)}}" target="_blank" rel="noopener" style="color:var(--cyan);font-size:11.5px">[社区讨论]</a>`
      : "";
    const pub = e.published_at ? `<div style="font-size:11px;color:var(--txt-lo);margin-top:5px">${{esc(fmtCstShort(e.published_at))}}</div>` : "";
    const mainTitle = e.title_zh || e.title;
    const origTitle = e.title_zh && e.title_zh !== e.title ? `<div class="orig-sub">原文标题：${{esc(e.title)}}</div>` : "";
    const zhBlock = e.summary_zh ? `<div class="zh-explain"><span class="zh-pill">中文解读</span><span>${{esc(e.summary_zh)}}</span></div>` : "";
    const rawDesc = e.description && e.description !== e.summary_zh ? `<div class="desc-sub">原文摘录：${{esc(e.description)}}</div>` : "";
    return `<tr>
      <td class="rank-num">第${{e.rank}}名</td>
      <td><span style="color:${{c}};font-weight:600;white-space:nowrap">${{esc(e.source_name)}}</span></td>
      <td>${{diffBadge(e.diff_state, e.rank_delta)}}</td>
      <td>
        <a href="${{esc(e.url)}}" target="_blank" rel="noopener" style="font-weight:600;font-size:13.5px">${{esc(mainTitle)}}</a>${{disc}}
        ${{origTitle}}
        ${{zhBlock}}
        ${{rawDesc}}
      </td>
      <td>
        <div class="metric-bar-wrap">
          <span>${{fmtNum(e.primary_metric)}} ${{esc(e.primary_metric_label || "")}}</span>
          <div class="metric-track"><i style="width:${{pct}}%;background:${{c}}"></i></div>
        </div>
      </td>
      <td>${{tags}}${{pub}}</td>
    </tr>`;
  }}).join("") || '<tr><td colspan="6" class="empty-telemetry">没有符合当前筛选条件的条目</td></tr>';
}}

document.querySelectorAll("[data-jump-source]").forEach(btn => {{
  btn.addEventListener("click", () => {{
    activeSource = btn.dataset.jumpSource;
    renderSourceChips();
    renderMatrix();
    switchSector("matrix");
  }});
}});

document.getElementById("matrixSearch").addEventListener("input", renderMatrix);
document.getElementById("matrixSort").addEventListener("change", renderMatrix);

function downloadFile(filename, content, mime) {{
  const blob = new Blob([content], {{ type: mime }});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}}
document.getElementById("btnExportJson").addEventListener("click", () => {{
  downloadFile("领邦观潮-热点快照.json", JSON.stringify(DATA, null, 2), "application/json;charset=utf-8");
}});
document.getElementById("btnExportMd").addEventListener("click", () => {{
  const rows = getFilteredEntries();
  const md = ["# 领邦观潮 · 热点筛选导出", "", "| 来源平台 | 名次 | 中文标题 / 标题 | 中文解读 | 热度指标 | 原文链接 |", "| --- | :---: | --- | --- | :---: | --- |",
    ...rows.map(e => `| ${{e.source_name}} | 第${{e.rank}}名 | ${{(e.title_zh || e.title).replace(/\\|/g, "/")}} | ${{(e.summary_zh || "").replace(/\\|/g, "/")}} | ${{fmtNum(e.primary_metric)}} ${{e.primary_metric_label || ""}} | ${{e.url}} |`)
  ].join("\\n");
  downloadFile("领邦观潮-筛选报告.md", md, "text/markdown;charset=utf-8");
}});

renderSourceChips();
renderMatrix();
</script>
</body>
</html>
"""


def main() -> int:
    cli = argparse.ArgumentParser(description="将 LeadBondTrend 快照 JSON 渲染为全中文 Markdown 报告或科技感交互式 HTML 大屏。")
    cli.add_argument("--input", required=True, help="当前快照 JSON 路径")
    cli.add_argument("--diff", default=None, help="可选：对比的历史快照 JSON 路径")
    cli.add_argument("--auto-zh", action="store_true", help="自动联网翻译外文标题与简介为简体中文（离线自动降级为结构化中文速览）")
    cli.add_argument("--annotations", default=None, help="可选：注入外部/AI 编写的中文释义与导读 JSON 文件")
    cli.add_argument("--html", default=None, help="输出交互式 HTML 大屏路径")
    cli.add_argument("--markdown", default=None, help="输出 Markdown 报告路径（不指定且无 --html 时打印到标准输出）")
    args = cli.parse_args()

    payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
    if args.diff:
        radar = _load_sibling("leadbond_radar", "radar.py")
        prev = json.loads(Path(args.diff).read_text(encoding="utf-8"))
        payload["diff"] = radar.compute_diff(payload, prev)

    annotations = None
    if args.annotations:
        annotations = json.loads(Path(args.annotations).read_text(encoding="utf-8"))
    localize.localize_payload(payload, auto_translate=args.auto_zh, annotations=annotations)

    if args.html:
        out = Path(args.html)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_html(payload), encoding="utf-8")

    if args.markdown:
        out = Path(args.markdown)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_markdown(payload), encoding="utf-8")
    elif not args.html:
        sys.stdout.reconfigure(encoding="utf-8")
        print(render_markdown(payload))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
