"""LeadBondTrend visual telemetry renderer: Markdown charts & self-contained Sci-Fi HTML Dashboard.

Python 3.9+, standard library only. Zero external CDN dependencies.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


SOURCE_COLORS = {
    "github": "#38bdf8",      # Electric Sky
    "hackernews": "#fb923c",  # Signal Amber-Orange
    "baidu": "#60a5fa",       # Azure Telemetry
    "v2ex": "#a78bfa",        # Ion Violet
    "huggingface": "#facc15", # Solar Gold
    "lobsters": "#fb7185",    # Crimson Pulse
    "juejin": "#2dd4bf",      # Cyber Teal
    "toutiao": "#f97316",     # Flame Orange
}

LANG_COLORS = [
    "#22d3ee", "#38bdf8", "#818cf8", "#2dd4bf", "#f59e0b",
    "#fb7185", "#a78bfa", "#34d399", "#f97316", "#94a3b8",
]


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
        return cst.strftime("%Y-%m-%d %H:%M:%S UTC+8")
    except ValueError:
        return iso_str


def _bar(ratio: float, width: int = 10, fill: str = "█", empty: str = "░") -> str:
    clamped = max(0.0, min(1.0, ratio))
    filled = int(round(clamped * width))
    return fill * filled + empty * (width - filled)


def _short(text: str, max_len: int = 34) -> str:
    text = " ".join((text or "").split())
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def _safe_mermaid_label(text: str, max_len: int = 24) -> str:
    cleaned = _short(text, max_len)
    return cleaned.replace('"', "'").replace("[", "(").replace("]", ")").replace("`", "")


def render_markdown(payload: dict) -> str:
    """Render a structured Markdown report with Unicode telemetry bars and Mermaid charts."""
    lines: list[str] = []
    gen_at = payload.get("generated_at")
    sources = payload.get("sources", {})
    overlaps = payload.get("overlaps", [])
    diff = payload.get("diff")
    analytics = payload.get("analytics", {})

    lines.append("# LeadBondTrend｜领邦观潮 · 多平台热点态势报告")
    lines.append("")
    lines.append(f"- **抓取时间**：`{_fmt_cst(gen_at)}`（UTC：`{gen_at or '—'}`）")
    lines.append(f"- **整体状态**：`{payload.get('status', 'unknown')}` | **覆盖平台**：`{len(sources)}` 个")
    query = payload.get("query") or {}
    if query.get("terms"):
        lines.append(
            f"- **检索条件**：包含 `{', '.join(query['terms'])}`（模式：`{query.get('match_mode', 'any')}`）"
            + (f"；排除 `{', '.join(query['exclude'])}`" if query.get("exclude") else "")
        )
    lines.append("")

    # 1. Source telemetry summary table
    lines.append("## 1. 信源覆盖与响应概览")
    lines.append("")
    lines.append("| 平台 | 状态 | 扫描/返回 | 延迟 | 榜单入口 |")
    lines.append("| --- | :---: | :---: | :---: | --- |")
    for sid, src in sources.items():
        st = src.get("status", "error")
        badge = "🟢 ok" if st == "ok" else ("🟡 partial" if st == "partial" else "🔴 error")
        scanned = src.get("scanned_count", 0)
        returned = len(src.get("entries", []))
        lat = f"{src['latency_ms']}ms" if isinstance(src.get("latency_ms"), int) else "—"
        url = src.get("board_url") or src.get("source_url") or ""
        link = f"[原榜]({url})" if url else "—"
        err = f"（{src['error']}）" if src.get("error") else ""
        lines.append(f"| **{src.get('source_name', sid)}** | {badge}{err} | {scanned} / {returned} | `{lat}` | {link} |")
    lines.append("")

    # 2. Trend Diff section with Mermaid xychart-beta + Unicode velocity bars
    if diff:
        summary = diff.get("summary") or {}
        lines.append("## 2. 历史快照变化对比（Trend Diff）")
        lines.append("")
        lines.append(
            f"- **对比基准**：`{_fmt_cst(diff.get('baseline_at'))}` → `{_fmt_cst(diff.get('current_at'))}`"
        )
        lines.append(
            f"- **变化统计**：★ 新上榜 `{summary.get('new', 0)}` | ▲ 上升 `{summary.get('rising', 0)}` | "
            f"▬ 持平 `{summary.get('steady', 0)}` | ▼ 下降 `{summary.get('falling', 0)}` | ✕ 下榜 `{summary.get('dropped', 0)}`"
        )
        lines.append("")

        movers = (diff.get("top_rising") or [])[:6] + (diff.get("top_falling") or [])[:6]
        if movers:
            x_labels = ", ".join(f'"{_safe_mermaid_label(m["title"], 14)}"' for m in movers)
            y_vals = ", ".join(str(m.get("rank_delta") or 0) for m in movers)
            max_abs = max(abs(m.get("rank_delta") or 0) for m in movers) + 2
            lines.append("```mermaid")
            lines.append("xychart-beta")
            lines.append('    title "排名变化幅值 (Rank Delta)"')
            lines.append(f"    x-axis [{x_labels}]")
            lines.append(f'    y-axis "名次变化 (+升 / -降)" {-max_abs} --> {max_abs}')
            lines.append(f"    bar [{y_vals}]")
            lines.append("```")
            lines.append("")

            lines.append("| 变化 | 平台 | 轨迹 | 热度变化 | 条目 |")
            lines.append("| :---: | --- | :---: | :---: | --- |")
            scale = max(1, max(abs(m.get("rank_delta") or 0) for m in movers))
            for m in movers:
                delta = m.get("rank_delta") or 0
                bar = _bar(abs(delta) / scale, width=8)
                tag = f"▲ +{delta} `{bar}`" if delta > 0 else f"▼ {delta} `{bar}`"
                traj = f"#{m.get('prev_rank')} → #{m.get('curr_rank')}"
                md = m.get("metric_delta")
                md_str = (f"+{_fmt_num(md)}" if md > 0 else _fmt_num(md)) if isinstance(md, (int, float)) else "—"
                lines.append(f"| {tag} | {m.get('source_name')} | `{traj}` | `{md_str}` | [{_short(m['title'], 46)}]({m['url']}) |")
            lines.append("")

        top_new = (diff.get("top_new") or [])[:8]
        if top_new:
            lines.append("### 新上榜焦点（NEW）")
            lines.append("")
            for item in top_new:
                lines.append(
                    f"- `★ NEW` **[{item['source_name']} #{item['curr_rank']}]** "
                    f"[{item['title']}]({item['url']})（{_fmt_num(item.get('curr_metric'))} {item.get('metric_label') or ''}）"
                )
            lines.append("")

    # 3. GitHub Multi-Period Trajectory (when multiple periods fetched)
    gh_multi = analytics.get("github_multi_period") or []
    if gh_multi:
        lines.append("## GitHub 多周期排名轨迹对照")
        lines.append("")
        lines.append("| 仓库 | 语言 | 总星数 | 日榜 | 周榜 | 月榜 |")
        lines.append("| --- | :---: | :---: | :---: | :---: | :---: |")
        for item in gh_multi[:10]:
            pr = item.get("period_ranks") or {}
            pg = item.get("period_gains") or {}
            def _cell(p):
                if p not in pr:
                    return "—"
                g = f" (+{_fmt_num(pg[p])})" if pg.get(p) is not None else ""
                return f"#{pr[p]}{g}"
            lines.append(
                f"| [{item['title']}]({item['url']}) | `{item.get('language') or '—'}` | "
                f"`{_fmt_num(item.get('stars'))}` | {_cell('daily')} | {_cell('weekly')} | {_cell('monthly')} |"
            )
        lines.append("")

    # 4. Cross-Platform Resonance
    if overlaps:
        lines.append("## 跨平台共振话题（多榜重合）")
        lines.append("")
        lines.append("```mermaid")
        lines.append("flowchart LR")
        for idx, ov in enumerate(overlaps[:6], 1):
            tid = f"T{idx}"
            tlabel = _safe_mermaid_label(f"{ov['topic']} ({ov['platform_count']}榜)", 26)
            lines.append(f'    {tid}(["{tlabel}"])')
            for pid in ov.get("platforms", []):
                pname = _safe_mermaid_label((sources.get(pid) or {}).get("source_name", pid), 18)
                lines.append(f'    P_{pid}["{pname}"] --> {tid}')
        lines.append("```")
        lines.append("")
        for ov in overlaps[:8]:
            score_bar = _bar(ov.get("resonance_score", 0) / 100.0, width=10)
            p_names = " / ".join((sources.get(p) or {}).get("source_name", p) for p in ov.get("platforms", []))
            lines.append(
                f"### 共振话题：{ov['topic']} — 共振指数 `{ov['resonance_score']}` `{score_bar}`（{p_names}）"
            )
            for it in ov.get("items", [])[:6]:
                lines.append(f"- **[{it['source_name']} #{it['rank']}]** [{it['title']}]({it['url']})")
            lines.append("")

    # 5. Language Breakdown
    langs = analytics.get("language_breakdown") or []
    if langs:
        lines.append("## GitHub 上榜语言分布")
        lines.append("")
        max_cnt = max(x["count"] for x in langs) or 1
        for x in langs:
            lines.append(f"- `{x['language']:14s}` `{_bar(x['count'] / max_cnt, width=14)}` **{x['count']}**")
        lines.append("")

    # 6. Per-platform ranked tables
    lines.append("## 各平台热榜明细")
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
        lines.append("| 名次 | 条目 | 热度 / 指标 | 标签 / 语言 |")
        lines.append("| :---: | --- | --- | --- |")
        for e in entries:
            pm = e.get("primary_metric")
            pm_label = e.get("primary_metric_label") or ""
            bar = _bar((pm or 0) / max_m, width=6) if isinstance(pm, (int, float)) and pm > 0 else ""
            metric_str = f"`{_fmt_num(pm)}` {pm_label} `{bar}`" if pm is not None else "—"
            tags = ", ".join(e.get("tags") or []) or (e.get("language") or "—")
            title_cell = f"[{e['title']}]({e['url']})"
            if e.get("discussion_url") and e["discussion_url"] != e["url"]:
                title_cell += f" · [讨论]({e['discussion_url']})"
            lines.append(f"| #{e.get('rank')} | {title_cell} | {metric_str} | {tags} |")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _build_slopegraph_svg(payload: dict) -> str:
    """Build custom inline SVG slopegraph: Diff rank trajectory OR GitHub multi-period trajectory."""
    diff = payload.get("diff")
    analytics = payload.get("analytics") or {}

    # Mode 1: Snapshot Diff Rank Trajectory Slopegraph
    if diff:
        movers = []
        for sdata in (diff.get("by_source") or {}).values():
            for it in sdata.get("items", []):
                if it["state"] in {"rising", "falling", "new"} and (it.get("curr_rank") or 99) <= 20:
                    movers.append(it)
            for it in sdata.get("dropped", [])[:4]:
                if (it.get("prev_rank") or 99) <= 20:
                    movers.append(it)

        # Pick top 14 most dynamic items for crisp visual clarity
        def _priority(m):
            if m["state"] in {"rising", "falling"}:
                return (0, -abs(m.get("rank_delta") or 0), m.get("curr_rank") or 99)
            if m["state"] == "new":
                return (1, m.get("curr_rank") or 99, 0)
            return (2, m.get("prev_rank") or 99, 0)

        movers.sort(key=_priority)
        movers = movers[:14]
        if movers:
            w, h = 760, 420
            x_left, x_right = 215, 535
            y_top, y_bot = 52, 382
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
            ]

            # Axis guide rails & ticks
            parts.append(f'<line x1="{x_left}" y1="{y_top - 10}" x2="{x_left}" y2="{y_bot + 10}" stroke="rgba(148,163,184,0.28)" stroke-width="1"/>')
            parts.append(f'<line x1="{x_right}" y1="{y_top - 10}" x2="{x_right}" y2="{y_bot + 10}" stroke="rgba(34,211,238,0.4)" stroke-width="1.2"/>')
            parts.append(f'<text x="{x_left}" y="26" text-anchor="middle" class="svg-axis-title">BASELINE // 上期名次</text>')
            parts.append(f'<text x="{x_right}" y="26" text-anchor="middle" class="svg-axis-title svg-cyan">CURRENT // 当前名次</text>')

            for tick in (1, max(2, max_rank // 2), max_rank):
                ty = ry(tick)
                parts.append(f'<line x1="{x_left}" y1="{ty:.1f}" x2="{x_right}" y2="{ty:.1f}" stroke="rgba(148,163,184,0.08)" stroke-dasharray="3 4"/>')
                parts.append(f'<text x="{x_left - 8}" y="{ty + 3:.1f}" text-anchor="end" class="svg-tick">#{tick}</text>')
                parts.append(f'<text x="{x_right + 8}" y="{ty + 3:.1f}" text-anchor="start" class="svg-tick">#{tick}</text>')

            # Avoid right/left label collisions with gentle vertical relaxation
            right_used: list[float] = []
            left_used: list[float] = []

            def relax(target_y: float, used: list[float], min_gap: float = 20.0) -> float:
                y = target_y
                for prev in sorted(used):
                    if abs(y - prev) < min_gap:
                        y = prev + min_gap
                y = min(y_bot + 8, max(y_top - 4, y))
                used.append(y)
                return y

            for idx, m in enumerate(movers):
                st = m["state"]
                title = html.escape(_short(m.get("title", ""), 24))
                src_tag = html.escape((m.get("source_id") or "").upper()[:4])
                url = html.escape(m.get("url") or "#")
                if st in {"rising", "falling"}:
                    y1 = ry(m["prev_rank"])
                    y2 = ry(m["curr_rank"])
                    delta = m["rank_delta"]
                    stroke = "url(#gRise)" if st == "rising" else "url(#gFall)"
                    color = "#10b981" if st == "rising" else "#fb7185"
                    cx1 = x_left + (x_right - x_left) * 0.42
                    cx2 = x_left + (x_right - x_left) * 0.58
                    d_lbl = f"+{delta}" if delta > 0 else str(delta)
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
                        f'<text x="{x_right + 28}" y="{ly + 4:.1f}" class="svg-label" fill="#e2e8f0">'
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
                        f'<text x="{x_right + 28}" y="{ly + 4:.1f}" class="svg-label" fill="#e2e8f0">'
                        f'<tspan fill="#22d3ee" font-weight="700">NEW</tspan> '
                        f'<tspan fill="#64748b">[{src_tag}]</tspan> {title}</text></a>'
                    )
                    parts.append("</g>")
                elif st == "dropped":
                    y1 = ry(m["prev_rank"])
                    ly = relax(y1, left_used)
                    parts.append(f'<g class="slope-item" data-idx="{idx}">')
                    parts.append(
                        f'<line x1="{x_left}" y1="{y1:.1f}" x2="{x_left + 40}" y2="{y1:.1f}" '
                        f'stroke="#64748b" stroke-width="1.4" stroke-dasharray="3 3"/>'
                    )
                    parts.append(f'<circle cx="{x_left}" cy="{y1:.1f}" r="3.5" fill="#475569"/>')
                    parts.append(
                        f'<text x="{x_left - 26}" y="{ly + 4:.1f}" text-anchor="end" class="svg-label" fill="#94a3b8">'
                        f'{title} <tspan fill="#64748b">DROP</tspan></text>'
                    )
                    parts.append("</g>")
            parts.append("</svg>")
            return "\n".join(parts)

    # Mode 2: GitHub Multi-Period Trajectory (daily -> weekly -> monthly)
    gh_multi = analytics.get("github_multi_period") or []
    if gh_multi:
        w, h = 760, 390
        xs = {"daily": 150, "weekly": 360, "monthly": 560}
        y_top, y_bot = 52, 355
        max_r = max([max(it["period_ranks"].values()) for it in gh_multi] + [12])

        def ry(r):
            return y_top + (r - 1) / max(1, max_r - 1) * (y_bot - y_top)

        parts = [f'<svg viewBox="0 0 {w} {h}" class="telemetry-svg" role="img" aria-label="GitHub 多周期排名轨迹图">']
        for p, x in xs.items():
            parts.append(f'<line x1="{x}" y1="{y_top-8}" x2="{x}" y2="{y_bot+8}" stroke="rgba(56,189,248,0.28)" stroke-width="1.2"/>')
            parts.append(f'<text x="{x}" y="26" text-anchor="middle" class="svg-axis-title svg-cyan">{p.upper()}</text>')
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

    # Mode 3: Multi-Platform Top-10 Heat Concentration Curves (normalized intensity by rank #1..#10)
    sources = payload.get("sources") or {}
    active = [(sid, src) for sid, src in sources.items() if src.get("status") != "error" and src.get("entries")]
    w, h = 760, 360
    x0, x1, y0, y1 = 62, 720, 44, 305
    parts = [f'<svg viewBox="0 0 {w} {h}" class="telemetry-svg" role="img" aria-label="多平台热榜头部集中度对比曲线">']
    parts.append('<text x="62" y="24" class="svg-axis-title svg-cyan">CROSS-SOURCE HEAT CONCENTRATION // 各平台前 10 名归一化热度衰减曲线</text>')
    for pct in (0, 25, 50, 75, 100):
        yy = y1 - pct / 100.0 * (y1 - y0)
        parts.append(f'<line x1="{x0}" y1="{yy:.1f}" x2="{x1}" y2="{yy:.1f}" stroke="rgba(148,163,184,0.12)" stroke-dasharray="3 4"/>')
        parts.append(f'<text x="{x0 - 8}" y="{yy + 3:.1f}" text-anchor="end" class="svg-tick">{pct}%</text>')
    for rank in range(1, 11):
        xx = x0 + (rank - 1) / 9.0 * (x1 - x0)
        parts.append(f'<text x="{xx:.1f}" y="{y1 + 20}" text-anchor="middle" class="svg-tick">#{rank}</text>')

    legend_x = x0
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
        # Legend item
        sname = html.escape(src.get("source_name", sid))
        parts.append(f'<rect x="{legend_x}" y="336" width="10" height="4" rx="1" fill="{color}"/>')
        parts.append(f'<text x="{legend_x + 14}" y="341" class="svg-tick" fill="#cbd5e1">{sname}</text>')
        legend_x += max(78, len(sname) * 9 + 26)
        if legend_x > w - 80:
            legend_x = x0
    parts.append("</svg>")
    return "\n".join(parts)


def _build_delta_bars_svg(payload: dict) -> str:
    """Build diverging horizontal bar chart for rank deltas (when diff active) or source scan/match bars."""
    diff = payload.get("diff")
    if diff:
        movers = (diff.get("top_rising") or [])[:6] + (diff.get("top_falling") or [])[:6]
        if movers:
            w = 560
            row_h = 28
            h = max(180, 48 + len(movers) * row_h)
            mid_x = 300
            max_bar = 190
            max_abs = max(abs(m.get("rank_delta") or 0) for m in movers) or 1
            parts = [f'<svg viewBox="0 0 {w} {h}" class="telemetry-svg" role="img" aria-label="双向排名涨跌幅柱图">']
            parts.append(f'<line x1="{mid_x}" y1="28" x2="{mid_x}" y2="{h - 14}" stroke="rgba(148,163,184,0.35)" stroke-width="1"/>')
            parts.append(f'<text x="{mid_x}" y="18" text-anchor="middle" class="svg-axis-title">RANK VELOCITY // 涨跌幅 (- / +)</text>')
            for idx, m in enumerate(movers):
                y = 38 + idx * row_h
                delta = m.get("rank_delta") or 0
                bw = max(6, abs(delta) / max_abs * max_bar)
                label = html.escape(_short(m.get("title", ""), 18))
                if delta > 0:
                    parts.append(f'<rect x="{mid_x + 2}" y="{y}" width="{bw:.1f}" height="16" rx="2" fill="#10b981" opacity="0.88"/>')
                    parts.append(f'<text x="{mid_x + bw + 8:.1f}" y="{y + 12}" class="svg-tick" fill="#34d399">+{delta}</text>')
                    parts.append(f'<text x="{mid_x - 8}" y="{y + 12}" text-anchor="end" class="svg-label" fill="#cbd5e1">{label}</text>')
                else:
                    parts.append(f'<rect x="{mid_x - 2 - bw:.1f}" y="{y}" width="{bw:.1f}" height="16" rx="2" fill="#fb7185" opacity="0.88"/>')
                    parts.append(f'<text x="{mid_x - bw - 8:.1f}" y="{y + 12}" text-anchor="end" class="svg-tick" fill="#fda4af">{delta}</text>')
                    parts.append(f'<text x="{mid_x + 8}" y="{y + 12}" text-anchor="start" class="svg-label" fill="#cbd5e1">{label}</text>')
            parts.append("</svg>")
            return "\n".join(parts)

    # Fallback: Source Latency & Volume Comparison Telemetry Bars
    telemetry = (payload.get("analytics") or {}).get("source_telemetry") or []
    w = 560
    row_h = 34
    h = max(180, 48 + len(telemetry) * row_h)
    max_lat = max((t.get("latency_ms") or 0 for t in telemetry), default=1) or 1
    parts = [f'<svg viewBox="0 0 {w} {h}" class="telemetry-svg" role="img" aria-label="各平台响应延迟与采集量对比">']
    parts.append('<text x="14" y="18" class="svg-axis-title svg-cyan">SOURCE TELEMETRY // 采集响应延迟 (ms) 与条目覆盖</text>')
    for idx, t in enumerate(telemetry):
        y = 36 + idx * row_h
        sid = t["source_id"]
        color = SOURCE_COLORS.get(sid, "#38bdf8")
        lat = t.get("latency_ms") or 0
        bw = max(4, lat / max_lat * 270)
        sname = html.escape(t.get("source_name", sid))
        parts.append(f'<text x="14" y="{y + 13}" class="svg-label" fill="#e2e8f0">{sname}</text>')
        parts.append(f'<rect x="165" y="{y + 2}" width="270" height="14" rx="2" fill="rgba(148,163,184,0.08)"/>')
        parts.append(f'<rect x="165" y="{y + 2}" width="{bw:.1f}" height="14" rx="2" fill="{color}" opacity="0.85"/>')
        parts.append(f'<text x="444" y="{y + 13}" class="svg-tick" fill="#94a3b8">{lat}ms · {t.get("returned_count", 0)}/{t.get("scanned_count", 0)}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def _build_turnover_svg(payload: dict) -> str:
    """Build per-platform diff turnover composition stacked bar chart (or category breakdown)."""
    diff = payload.get("diff")
    if diff and diff.get("by_source"):
        rows = list(diff["by_source"].items())
        w = 460
        row_h = 36
        h = max(180, 56 + len(rows) * row_h)
        bar_x, bar_w = 135, 290
        parts = [f'<svg viewBox="0 0 {w} {h}" class="telemetry-svg" role="img" aria-label="各平台榜单换血构成图">']
        parts.append('<text x="12" y="18" class="svg-axis-title">TURNOVER COMPOSITION // 榜单变化构成</text>')
        colors = [("new", "#22d3ee", "NEW"), ("rising", "#10b981", "UP"), ("steady", "#475569", "EQ"), ("falling", "#fb7185", "DN")]
        lx = 12
        for _, c, lbl in colors:
            parts.append(f'<rect x="{lx}" y="28" width="9" height="6" rx="1" fill="{c}"/>')
            parts.append(f'<text x="{lx + 13}" y="34" class="svg-tick">{lbl}</text>')
            lx += 58
        for idx, (sid, sdata) in enumerate(rows):
            y = 50 + idx * row_h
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
    """Build custom bipartite constellation SVG connecting platforms to cross-platform overlapping topics."""
    overlaps = (payload.get("overlaps") or [])[:8]
    sources = payload.get("sources") or {}
    if not overlaps:
        return (
            '<div class="empty-telemetry">'
            '<div class="empty-code">SIGNAL // NO MULTI-PLATFORM OVERLAP DETECTED</div>'
            '<p>当前抓取窗口内各平台热点各自独立，未发现跨越两个及以上平台的重合话题。</p>'
            '</div>'
        )

    active_pids = [sid for sid in sources if any(sid in ov.get("platforms", []) for ov in overlaps)]
    w = 760
    h = max(320, 68 + max(len(active_pids), len(overlaps)) * 42)
    left_x, right_x = 175, 520

    parts = [
        f'<svg viewBox="0 0 {w} {h}" class="telemetry-svg" role="img" aria-label="跨平台话题共振网络图">',
        '<text x="20" y="24" class="svg-axis-title">SOURCE NODES // 信源节点</text>',
        f'<text x="{right_x}" y="24" class="svg-axis-title svg-cyan">RESONANT TOPICS // 共振话题</text>',
    ]

    p_pos: dict[str, float] = {}
    p_step = (h - 80) / max(1, len(active_pids) - 1) if len(active_pids) > 1 else 0
    for idx, pid in enumerate(active_pids):
        p_pos[pid] = (h / 2) if len(active_pids) == 1 else (58 + idx * p_step)

    t_pos: list[float] = []
    t_step = (h - 80) / max(1, len(overlaps) - 1) if len(overlaps) > 1 else 0
    for idx in range(len(overlaps)):
        t_pos.append((h / 2) if len(overlaps) == 1 else (58 + idx * t_step))

    # Draw signal paths first
    for tidx, ov in enumerate(overlaps):
        ty = t_pos[tidx]
        for pid in ov.get("platforms", []):
            if pid not in p_pos:
                continue
            py = p_pos[pid]
            color = SOURCE_COLORS.get(pid, "#38bdf8")
            mx1 = left_x + 115
            mx2 = right_x - 115
            parts.append(
                f'<path d="M {left_x} {py:.1f} C {mx1} {py:.1f}, {mx2} {ty:.1f}, {right_x} {ty:.1f}" '
                f'fill="none" stroke="{color}" stroke-width="2" opacity="0.52" '
                f'class="res-link" data-topic="{tidx}" data-source="{html.escape(pid)}"/>'
            )

    # Platform nodes
    for pid, py in p_pos.items():
        color = SOURCE_COLORS.get(pid, "#38bdf8")
        sname = html.escape((sources.get(pid) or {}).get("source_name", pid))
        parts.append(f'<g class="res-platform" data-source="{html.escape(pid)}">')
        parts.append(f'<rect x="18" y="{py - 14:.1f}" width="152" height="28" rx="3" fill="#0b1324" stroke="{color}" stroke-opacity="0.65"/>')
        parts.append(f'<circle cx="{left_x}" cy="{py:.1f}" r="4.5" fill="{color}"/>')
        parts.append(f'<text x="30" y="{py + 4:.1f}" class="svg-label" fill="#e2e8f0">{sname}</text>')
        parts.append("</g>")

    # Topic nodes
    for tidx, ov in enumerate(overlaps):
        ty = t_pos[tidx]
        score = ov.get("resonance_score", 50)
        r = 5 + (score / 100.0) * 5
        tlabel = html.escape(_short(ov.get("topic", ""), 22))
        parts.append(f'<g class="res-topic" data-topic="{tidx}">')
        parts.append(f'<circle cx="{right_x}" cy="{ty:.1f}" r="{r + 4:.1f}" fill="rgba(34,211,238,0.12)"/>')
        parts.append(f'<circle cx="{right_x}" cy="{ty:.1f}" r="{r:.1f}" fill="#22d3ee"/>')
        parts.append(
            f'<text x="{right_x + 16}" y="{ty + 4:.1f}" class="svg-label" fill="#f8fafc" font-weight="600">'
            f'{tlabel} <tspan fill="#22d3ee" font-weight="400">({ov["platform_count"]}榜 · {score})</tspan></text>'
        )
        parts.append("</g>")

    parts.append("</svg>")
    return "\n".join(parts)


def render_html(payload: dict) -> str:
    """Render a zero-dependency, sci-fi Obsidian Telemetry Command Deck HTML dashboard."""
    sources = payload.get("sources") or {}
    overlaps = payload.get("overlaps") or []
    diff = payload.get("diff")
    analytics = payload.get("analytics") or {}
    gen_at = payload.get("generated_at") or ""

    online_cnt = sum(1 for s in sources.values() if s.get("status") != "error")
    total_scanned = sum(s.get("scanned_count") or 0 for s in sources.values())
    total_returned = sum(len(s.get("entries") or []) for s in sources.values())

    slope_svg = _build_slopegraph_svg(payload)
    delta_svg = _build_delta_bars_svg(payload)
    turnover_svg = _build_turnover_svg(payload)
    resonance_svg = _build_resonance_svg(payload)

    # Language ribbon segments
    langs = analytics.get("language_breakdown") or []
    total_lang = sum(x["count"] for x in langs) or 1
    lang_segs = []
    lang_legend = []
    for idx, x in enumerate(langs):
        pct = x["count"] / total_lang * 100
        color = LANG_COLORS[idx % len(LANG_COLORS)]
        lname = html.escape(x["language"])
        lang_segs.append(
            f'<div class="lang-seg" style="width:{pct:.2f}%;background:{color}" title="{lname}: {x["count"]} ({pct:.1f}%)"></div>'
        )
        lang_legend.append(
            f'<span class="lang-chip"><i style="background:{color}"></i>{lname} <b>{x["count"]}</b></span>'
        )

    # Source health telemetry rows
    health_rows = []
    max_lat = max((s.get("latency_ms") or 0 for s in sources.values()), default=1) or 1
    for sid, src in sources.items():
        st = src.get("status", "error")
        color = SOURCE_COLORS.get(sid, "#38bdf8")
        lat = src.get("latency_ms") or 0
        lat_pct = min(100, lat / max_lat * 100) if lat else 4
        st_cls = "led-ok" if st == "ok" else ("led-warn" if st == "partial" else "led-err")
        health_rows.append(
            f'<button class="health-row" data-jump-source="{html.escape(sid)}" type="button">'
            f'<span class="led {st_cls}"></span>'
            f'<span class="h-name">{html.escape(src.get("source_name", sid))}</span>'
            f'<span class="h-bar"><em style="width:{lat_pct:.0f}%;background:{color}"></em></span>'
            f'<span class="h-stat">{len(src.get("entries") or [])}条 · {lat}ms</span>'
            f'</button>'
        )

    # Safe embedded JSON for interactive client-side filtering, sorting, search & export
    safe_json = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    safe_colors = json.dumps(SOURCE_COLORS)

    diff_summary = (diff or {}).get("summary") or {}
    diff_kpi_html = ""
    if diff:
        diff_kpi_html = (
            f'<div class="kpi-pill kpi-cyan"><span>NEW</span><b>{diff_summary.get("new", 0)}</b></div>'
            f'<div class="kpi-pill kpi-green"><span>▲ UP</span><b>{diff_summary.get("rising", 0)}</b></div>'
            f'<div class="kpi-pill kpi-rose"><span>▼ DN</span><b>{diff_summary.get("falling", 0)}</b></div>'
        )

    hero_title = (
        "RANK VELOCITY & TRAJECTORY // 排名跃迁斜率轨迹"
        if diff
        else (
            "MULTI-PERIOD TRAJECTORY // GitHub 多周期排名轨迹"
            if analytics.get("github_multi_period")
            else "HEAT CONCENTRATION PROFILE // 多平台热度集中度曲线"
        )
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LeadBondTrend｜领邦观潮 · 态势雷达大屏</title>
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
  --sans: "Inter", "PingFang SC", "Microsoft YaHei", system-ui, -apple-system, sans-serif;
}}
* {{ box-sizing: border-box; }}
html, body {{
  margin: 0; padding: 0; min-height: 100vh;
  background: var(--bg-void);
  color: var(--txt-hi);
  font-family: var(--sans);
  font-size: 14px;
  line-height: 1.5;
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
.shell {{ display: grid; grid-template-columns: 74px minmax(0, 1fr); min-height: 100vh; }}

/* Left Tactical Telemetry Spine */
.spine {{
  position: sticky; top: 0; height: 100vh;
  background: rgba(7, 13, 25, 0.94);
  border-right: 1px solid var(--line-dim);
  display: flex; flex-direction: column; align-items: center;
  padding: 16px 0; gap: 14px; z-index: 30;
  backdrop-filter: blur(10px);
}}
.radar-emblem {{
  width: 42px; height: 42px; position: relative;
  display: grid; place-items: center;
}}
.radar-emblem svg {{ width: 42px; height: 42px; }}
.radar-sweep {{ transform-origin: 21px 21px; animation: sweep 5.5s linear infinite; }}
@keyframes sweep {{ from {{ transform: rotate(0deg); }} to {{ transform: rotate(360deg); }} }}
@media (prefers-reduced-motion: reduce) {{ .radar-sweep {{ animation: none; }} }}
.nav-group {{ display: flex; flex-direction: column; gap: 8px; width: 100%; align-items: center; margin-top: 8px; }}
.nav-btn {{
  width: 54px; height: 50px; border: 1px solid transparent; background: transparent;
  color: var(--txt-mid); cursor: pointer; border-radius: 4px;
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px;
  font-family: var(--mono); font-size: 10px; transition: all 0.16s ease; position: relative;
}}
.nav-btn b {{ font-size: 12px; letter-spacing: 0.04em; color: var(--txt-hi); }}
.nav-btn:hover {{ background: rgba(34, 211, 238, 0.07); color: var(--cyan); }}
.nav-btn.active {{
  background: rgba(34, 211, 238, 0.12);
  border-color: var(--line-cyan);
  color: var(--cyan);
}}
.nav-btn.active::before {{
  content: ""; position: absolute; left: -10px; top: 10px; bottom: 10px;
  width: 3px; background: var(--cyan); box-shadow: 0 0 10px var(--cyan);
}}
.spine-foot {{ margin-top: auto; display: flex; flex-direction: column; gap: 8px; align-items: center; }}
.util-btn {{
  width: 46px; height: 32px; border: 1px solid var(--line-dim); background: var(--bg-panel);
  color: var(--txt-mid); font-family: var(--mono); font-size: 10px; border-radius: 3px;
  cursor: pointer; transition: all 0.15s;
}}
.util-btn:hover {{ border-color: var(--cyan); color: var(--cyan); }}

/* Main Command Deck */
.deck {{ display: flex; flex-direction: column; min-width: 0; }}
.topbar {{
  position: sticky; top: 0; z-index: 20;
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 14px;
  padding: 12px 24px;
  background: rgba(6, 11, 22, 0.88);
  border-bottom: 1px solid var(--line-dim);
  backdrop-filter: blur(12px);
}}
.brand-block {{ display: flex; align-items: center; gap: 14px; }}
.brand-title {{ font-weight: 700; font-size: 15px; letter-spacing: 0.06em; display: flex; align-items: center; gap: 8px; }}
.brand-tag {{
  font-family: var(--mono); font-size: 10px; padding: 2px 7px;
  background: rgba(34, 211, 238, 0.12); border: 1px solid var(--line-cyan); color: var(--cyan);
  clip-path: polygon(6px 0, 100% 0, 100% calc(100% - 6px), calc(100% - 6px) 100%, 0 100%, 0 6px);
}}
.clock-line {{ font-family: var(--mono); font-size: 11px; color: var(--txt-mid); font-variant-numeric: tabular-nums; }}
.kpi-strip {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
.kpi-pill {{
  display: flex; align-items: baseline; gap: 6px; padding: 5px 10px;
  background: var(--bg-panel); border: 1px solid var(--line-dim);
  font-family: var(--mono); font-variant-numeric: tabular-nums;
  clip-path: polygon(0 0, calc(100% - 7px) 0, 100% 7px, 100% 100%, 7px 100%, 0 calc(100% - 7px));
}}
.kpi-pill span {{ font-size: 10px; color: var(--txt-lo); letter-spacing: 0.05em; }}
.kpi-pill b {{ font-size: 13px; color: var(--txt-hi); }}
.kpi-cyan b {{ color: var(--cyan); }}
.kpi-green b {{ color: var(--emerald); }}
.kpi-rose b {{ color: var(--rose); }}

/* Chamfered Tactical Panels */
.workspace {{ padding: 20px 24px 40px; max-width: 1560px; width: 100%; margin: 0 auto; }}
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
  padding-bottom: 10px; margin-bottom: 12px;
  border-bottom: 1px solid rgba(148, 163, 184, 0.1);
}}
.panel-kicker {{
  font-family: var(--mono); font-size: 11px; letter-spacing: 0.08em;
  color: var(--cyan); text-transform: uppercase;
}}
.panel-sub {{ font-size: 12px; color: var(--txt-mid); }}

/* Asymmetric Mission-Control Grid */
.bento-overview {{ display: grid; grid-template-columns: minmax(0, 1.75fr) minmax(300px, 1fr); gap: 18px; align-items: start; }}
.stack-col {{ display: flex; flex-direction: column; gap: 18px; min-width: 0; }}
.split-2 {{ display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); gap: 18px; margin-top: 18px; }}

/* SVG Styling */
.telemetry-svg {{ width: 100%; height: auto; display: block; overflow: visible; }}
.svg-axis-title {{ font-family: var(--mono); font-size: 10.5px; fill: #94a3b8; letter-spacing: 0.09em; }}
.svg-cyan {{ fill: #22d3ee; }}
.svg-tick {{ font-family: var(--mono); font-size: 10.5px; fill: #64748b; font-variant-numeric: tabular-nums; }}
.svg-label {{ font-family: var(--sans); font-size: 11.5px; }}
.svg-mini {{ font-family: var(--mono); font-size: 10px; fill: #040811; font-weight: 700; }}
.slope-item {{ transition: opacity 0.15s; cursor: pointer; }}
.res-link {{ transition: opacity 0.18s, stroke-width 0.18s; }}
.res-topic, .res-platform {{ cursor: pointer; }}

/* Stage Tabs */
.stage-tabs {{ display: flex; gap: 6px; }}
.stage-tab {{
  font-family: var(--mono); font-size: 11px; padding: 4px 10px;
  background: transparent; border: 1px solid var(--line-dim); color: var(--txt-mid);
  cursor: pointer; border-radius: 2px;
}}
.stage-tab.active {{ border-color: var(--cyan); color: var(--cyan); background: rgba(34, 211, 238, 0.1); }}
.stage-pane {{ display: none; }}
.stage-pane.active {{ display: block; }}

/* Language Spectrum Ribbon */
.lang-ribbon {{ display: flex; height: 10px; width: 100%; gap: 2px; margin: 10px 0; overflow: hidden; }}
.lang-seg {{ height: 100%; transition: opacity 0.15s; }}
.lang-seg:hover {{ opacity: 0.78; }}
.lang-legend {{ display: flex; flex-wrap: wrap; gap: 10px; font-family: var(--mono); font-size: 11px; color: var(--txt-mid); }}
.lang-chip {{ display: inline-flex; align-items: center; gap: 5px; }}
.lang-chip i {{ width: 8px; height: 8px; border-radius: 1px; display: inline-block; }}
.lang-chip b {{ color: var(--txt-hi); }}

/* Source Health Strip */
.health-list {{ display: flex; flex-direction: column; gap: 7px; }}
.health-row {{
  width: 100%; display: grid; grid-template-columns: 10px 118px 1fr auto; align-items: center; gap: 10px;
  padding: 7px 9px; background: rgba(15, 25, 45, 0.65); border: 1px solid rgba(148, 163, 184, 0.1);
  color: var(--txt-hi); cursor: pointer; text-align: left; transition: border-color 0.15s;
}}
.health-row:hover {{ border-color: var(--cyan); }}
.led {{ width: 7px; height: 7px; border-radius: 50%; }}
.led-ok {{ background: var(--emerald); box-shadow: 0 0 8px var(--emerald); }}
.led-warn {{ background: var(--amber); box-shadow: 0 0 8px var(--amber); }}
.led-err {{ background: var(--rose); box-shadow: 0 0 8px var(--rose); }}
.h-name {{ font-size: 12px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.h-bar {{ height: 5px; background: rgba(148, 163, 184, 0.12); overflow: hidden; display: block; }}
.h-bar em {{ display: block; height: 100%; }}
.h-stat {{ font-family: var(--mono); font-size: 11px; color: var(--txt-mid); font-variant-numeric: tabular-nums; }}

/* Highlight Feed & Signal Matrix */
.feed-list {{ display: flex; flex-direction: column; gap: 8px; max-height: 410px; overflow-y: auto; padding-right: 4px; }}
.feed-card {{
  padding: 9px 11px; background: rgba(10, 18, 34, 0.72);
  border-left: 2.5px solid var(--sky); border-top: 1px solid rgba(148, 163, 184, 0.08);
  display: flex; flex-direction: column; gap: 4px;
}}
.feed-card:hover {{ background: rgba(18, 32, 56, 0.85); }}
.feed-meta {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; font-family: var(--mono); font-size: 11px; color: var(--txt-mid); }}
.feed-title {{ font-size: 13px; font-weight: 600; color: var(--txt-hi); }}
.feed-title:hover {{ color: var(--cyan); }}

/* Badges */
.badge {{
  display: inline-flex; align-items: center; padding: 1px 6px;
  font-family: var(--mono); font-size: 10.5px; border-radius: 2px; font-variant-numeric: tabular-nums;
}}
.b-new {{ background: rgba(34, 211, 238, 0.16); color: var(--cyan); border: 1px solid rgba(34, 211, 238, 0.35); }}
.b-up {{ background: rgba(16, 185, 129, 0.16); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.35); }}
.b-dn {{ background: rgba(251, 113, 133, 0.16); color: #fda4af; border: 1px solid rgba(251, 113, 133, 0.35); }}
.b-eq {{ background: rgba(148, 163, 184, 0.12); color: var(--txt-mid); }}
.b-tag {{ background: rgba(56, 189, 248, 0.1); color: #7dd3fc; border: 1px solid rgba(56, 189, 248, 0.22); }}

/* Resonance Cards */
.res-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 14px; margin-top: 16px; }}
.res-card {{
  padding: 13px 15px; background: rgba(11, 19, 36, 0.84); border: 1px solid var(--line-dim);
  display: flex; flex-direction: column; gap: 8px; transition: border-color 0.15s;
}}
.res-card.highlight {{ border-color: var(--cyan); box-shadow: 0 0 18px rgba(34, 211, 238, 0.12); }}
.res-card-head {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; }}
.res-topic-name {{ font-weight: 700; font-size: 14px; color: var(--cyan); }}
.res-item-row {{ font-size: 12.5px; display: flex; gap: 8px; align-items: baseline; }}
.res-src-pill {{ font-family: var(--mono); font-size: 10px; padding: 1px 5px; border-radius: 2px; flex-shrink: 0; color: #040811; font-weight: 700; }}

/* Filter Toolbar & Signal Table */
.toolbar {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 14px; }}
.search-box {{
  flex: 1; min-width: 220px; padding: 8px 12px;
  background: var(--bg-hull); border: 1px solid var(--line-dim); color: var(--txt-hi);
  font-family: var(--sans); font-size: 13px; outline: none;
}}
.search-box:focus {{ border-color: var(--cyan); }}
.chip-bar {{ display: flex; flex-wrap: wrap; gap: 6px; }}
.filter-chip {{
  padding: 5px 10px; font-family: var(--mono); font-size: 11px; cursor: pointer;
  background: var(--bg-hull); border: 1px solid var(--line-dim); color: var(--txt-mid);
}}
.filter-chip.active {{ border-color: var(--cyan); color: var(--cyan); background: rgba(34, 211, 238, 0.12); }}
.sort-select {{
  padding: 7px 10px; background: var(--bg-hull); border: 1px solid var(--line-dim);
  color: var(--txt-hi); font-family: var(--mono); font-size: 11.5px;
}}
.matrix-wrap {{ overflow-x: auto; }}
.matrix-table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
.matrix-table th {{
  text-align: left; padding: 9px 10px; font-family: var(--mono); font-size: 11px;
  color: var(--txt-mid); border-bottom: 1px solid var(--line-cyan); white-space: nowrap;
}}
.matrix-table td {{ padding: 10px; border-bottom: 1px solid rgba(148, 163, 184, 0.08); vertical-align: top; }}
.matrix-table tr:hover td {{ background: rgba(34, 211, 238, 0.04); }}
.rank-num {{ font-family: var(--mono); font-weight: 700; color: var(--cyan); font-variant-numeric: tabular-nums; }}
.desc-sub {{ font-size: 12px; color: var(--txt-mid); margin-top: 3px; max-width: 620px; }}
.metric-bar-wrap {{ display: flex; flex-direction: column; gap: 3px; min-width: 115px; font-family: var(--mono); font-size: 11.5px; font-variant-numeric: tabular-nums; }}
.metric-track {{ height: 4px; background: rgba(148, 163, 184, 0.12); width: 100%; }}
.metric-track i {{ display: block; height: 100%; }}

.tip-banner {{
  margin-top: 14px; padding: 10px 14px;
  background: rgba(34, 211, 238, 0.07); border-left: 3px solid var(--cyan);
  font-family: var(--mono); font-size: 11.5px; color: #cbd5e1;
}}
.empty-telemetry {{ padding: 28px; text-align: center; color: var(--txt-mid); border: 1px dashed var(--line-dim); }}
.empty-code {{ font-family: var(--mono); font-size: 12px; color: var(--cyan); margin-bottom: 6px; }}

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
      <button class="nav-btn active" data-sector="overview" type="button"><b>01</b><span>总览</span></button>
      <button class="nav-btn" data-sector="diff" type="button"><b>02</b><span>对比</span></button>
      <button class="nav-btn" data-sector="resonance" type="button"><b>03</b><span>共振</span></button>
      <button class="nav-btn" data-sector="matrix" type="button"><b>04</b><span>矩阵</span></button>
    </nav>
    <div class="spine-foot">
      <button class="util-btn" id="btnExportJson" type="button" title="导出 JSON 快照">JSON</button>
      <button class="util-btn" id="btnExportMd" type="button" title="导出当前筛选 Markdown">MD</button>
    </div>
  </aside>

  <div class="deck">
    <header class="topbar">
      <div class="brand-block">
        <div class="brand-title">
          <span>LEADBOND TREND</span>
          <span class="brand-tag">领邦观潮 // V2</span>
        </div>
        <div class="clock-line">{html.escape(_fmt_cst(gen_at))} · UTC {html.escape(gen_at)}</div>
      </div>
      <div class="kpi-strip">
        <div class="kpi-pill"><span>SOURCES</span><b>{online_cnt}/{len(sources)}</b></div>
        <div class="kpi-pill"><span>SCANNED</span><b>{total_scanned}</b></div>
        <div class="kpi-pill"><span>SIGNALS</span><b>{total_returned}</b></div>
        <div class="kpi-pill kpi-cyan"><span>RESONANCE</span><b>{len(overlaps)}</b></div>
        {diff_kpi_html}
      </div>
    </header>

    <main class="workspace">
      <!-- SECTOR 01: OVERVIEW -->
      <section class="sector active" id="sector-overview">
        <div class="bento-overview">
          <div class="stack-col">
            <div class="hud-panel">
              <div class="panel-head">
                <div>
                  <div class="panel-kicker">{hero_title}</div>
                  <div class="panel-sub">切换视角查看排名变化轨迹、跨源共振网络或响应遥测对比</div>
                </div>
                <div class="stage-tabs">
                  <button class="stage-tab active" data-stage="slope" type="button">跃迁/对比图</button>
                  <button class="stage-tab" data-stage="res" type="button">跨源共振图</button>
                  <button class="stage-tab" data-stage="delta" type="button">涨跌/延迟柱图</button>
                </div>
              </div>
              <div class="stage-pane active" id="stage-slope">{slope_svg}</div>
              <div class="stage-pane" id="stage-res">{resonance_svg}</div>
              <div class="stage-pane" id="stage-delta">{delta_svg}</div>
            </div>

            {f'''<div class="hud-panel">
              <div class="panel-head">
                <div class="panel-kicker">LANGUAGE SPECTRUM // GitHub 上榜编程语言频谱</div>
                <div class="panel-sub">共 {total_lang} 个上榜仓库</div>
              </div>
              <div class="lang-ribbon">{"".join(lang_segs)}</div>
              <div class="lang-legend">{"".join(lang_legend)}</div>
            </div>''' if langs else ''}
          </div>

          <div class="stack-col">
            <div class="hud-panel">
              <div class="panel-head">
                <div class="panel-kicker">SOURCE HEALTH MATRIX // 信源在线遥测</div>
                <div class="panel-sub">点击任一平台直达筛选矩阵</div>
              </div>
              <div class="health-list">{"".join(health_rows)}</div>
            </div>

            <div class="hud-panel">
              <div class="panel-head">
                <div class="panel-kicker">HIGHLIGHT SIGNALS // 高优先级动态</div>
                <div class="panel-sub">自动聚合头部飙升与榜首条目</div>
              </div>
              <div class="feed-list" id="overviewFeed"></div>
            </div>
          </div>
        </div>
      </section>

      <!-- SECTOR 02: DIFF & COMPARISON -->
      <section class="sector" id="sector-diff">
        <div class="hud-panel">
          <div class="panel-head">
            <div>
              <div class="panel-kicker">{hero_title}</div>
              <div class="panel-sub">{"基准快照 " + html.escape(_fmt_cst(diff.get("baseline_at"))) + " → 当前快照 " + html.escape(_fmt_cst(diff.get("current_at"))) if diff else "当前为单期快照，自动展示多周期 / 跨平台热度分布对比"}</div>
            </div>
          </div>
          {slope_svg}
          {"" if diff else '<div class="tip-banner">TIP // 使用 python3 scripts/radar.py --save snap1.json 保存基线，随后通过 --diff snap1.json --html report.html 解锁历史排名跃迁、新上榜与飙升对比图。</div>'}
        </div>

        <div class="split-2">
          <div class="hud-panel">
            <div class="panel-head">
              <div class="panel-kicker">{"VELOCITY DELTA // 双向排名涨跌幅" if diff else "SOURCE TELEMETRY // 平台延迟与采集对比"}</div>
            </div>
            {delta_svg}
          </div>
          <div class="hud-panel">
            <div class="panel-head">
              <div class="panel-kicker">{"TURNOVER COMPOSITION // 各平台榜单换血率" if turnover_svg else "TOP SIGNALS COMPARISON // 各平台榜首对照"}</div>
            </div>
            {turnover_svg if turnover_svg else '<div class="feed-list" id="leadersCompare"></div>'}
          </div>
        </div>
      </section>

      <!-- SECTOR 03: CROSS-PLATFORM RESONANCE -->
      <section class="sector" id="sector-resonance">
        <div class="hud-panel">
          <div class="panel-head">
            <div>
              <div class="panel-kicker">CROSS-PLATFORM RESONANCE NETWORK // 跨平台话题共振星图</div>
              <div class="panel-sub">悬停或点击节点高亮对应跨源路径与各平台关注角度</div>
            </div>
          </div>
          {resonance_svg}
        </div>
        <div class="res-grid" id="resonanceCards"></div>
      </section>

      <!-- SECTOR 04: FULL SIGNAL MATRIX -->
      <section class="sector" id="sector-matrix">
        <div class="hud-panel">
          <div class="panel-head">
            <div class="panel-kicker">SIGNAL INTELLIGENCE MATRIX // 全量信号检索矩阵</div>
            <div class="panel-sub" id="matrixCount"></div>
          </div>
          <div class="toolbar">
            <input class="search-box" id="matrixSearch" type="search" placeholder="输入关键词实时筛选标题、简介、标签、作者或语言...">
            <select class="sort-select" id="matrixSort">
              <option value="rank">按原榜名次</option>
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
                  <th>来源</th>
                  <th>变化</th>
                  <th>标题与摘要</th>
                  <th>热度指标</th>
                  <th>标签 / 时间</th>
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

// Build diff lookup map by entry_key
const diffMap = new Map();
if (DATA.diff && DATA.diff.by_source) {{
  Object.values(DATA.diff.by_source).forEach(s => {{
    (s.items || []).forEach(it => diffMap.set(it.entry_key, it));
    (s.dropped || []).forEach(it => diffMap.set(it.entry_key, it));
  }});
}}

// Flatten all entries for matrix & highlight feeds
const allEntries = [];
const maxBySource = {{}};
Object.entries(DATA.sources || {{}}).forEach(([sid, src]) => {{
  const list = src.entries || [];
  let maxM = 1;
  list.forEach(e => {{ if (typeof e.primary_metric === "number" && e.primary_metric > maxM) maxM = e.primary_metric; }});
  maxBySource[sid] = maxM;
  list.forEach(e => {{
    const d = diffMap.get(e.entry_key);
    allEntries.push({{
      ...e,
      source_id: sid,
      source_name: src.source_name || sid,
      diff_state: d ? d.state : "none",
      rank_delta: d ? d.rank_delta : null,
      metric_delta: d ? d.metric_delta : null,
    }});
  }});
}});

function diffBadge(state, delta) {{
  if (state === "new") return '<span class="badge b-new">★ NEW</span>';
  if (state === "rising") return `<span class="badge b-up">▲ +${{delta}}</span>`;
  if (state === "falling") return `<span class="badge b-dn">▼ ${{delta}}</span>`;
  if (state === "steady") return '<span class="badge b-eq">▬ 0</span>';
  return '<span class="badge b-eq">LIVE</span>';
}}

// Sector Navigation
function switchSector(name) {{
  document.querySelectorAll(".nav-btn").forEach(b => b.classList.toggle("active", b.dataset.sector === name));
  document.querySelectorAll(".sector").forEach(s => s.classList.toggle("active", s.id === "sector-" + name));
}}
document.querySelectorAll(".nav-btn").forEach(b => b.addEventListener("click", () => switchSector(b.dataset.sector)));

// Overview Stage Tabs
document.querySelectorAll(".stage-tab").forEach(btn => {{
  btn.addEventListener("click", () => {{
    const key = btn.dataset.stage;
    document.querySelectorAll(".stage-tab").forEach(x => x.classList.toggle("active", x === btn));
    document.querySelectorAll(".stage-pane").forEach(p => p.classList.toggle("active", p.id === "stage-" + key));
  }});
}});

// Overview Highlight Feed
const feedEl = document.getElementById("overviewFeed");
const highlightItems = DATA.diff
  ? [...(DATA.diff.top_rising || []).slice(0, 5), ...(DATA.diff.top_new || []).slice(0, 5)]
  : allEntries.filter(e => e.rank <= 2).slice(0, 10);

feedEl.innerHTML = highlightItems.map(it => {{
  const sid = it.source_id;
  const color = COLORS[sid] || "#38bdf8";
  const rank = it.curr_rank ?? it.rank;
  const metric = it.curr_metric ?? it.primary_metric;
  const mLabel = it.metric_label ?? it.primary_metric_label ?? "";
  const state = it.state ?? it.diff_state ?? "none";
  return `<div class="feed-card" style="border-left-color:${{color}}">
    <div class="feed-meta">
      <span>${{esc(it.source_name)}} · #${{rank}}</span>
      ${{diffBadge(state, it.rank_delta)}}
    </div>
    <a class="feed-title" href="${{esc(it.url)}}" target="_blank" rel="noopener">${{esc(it.title)}}</a>
    <div class="feed-meta"><span>${{fmtNum(metric)}} ${{esc(mLabel)}}</span></div>
  </div>`;
}}).join("") || '<div class="empty-telemetry">暂无动态数据</div>';

// Leaders compare (when no diff turnover chart)
const leadersEl = document.getElementById("leadersCompare");
if (leadersEl) {{
  leadersEl.innerHTML = Object.entries(DATA.sources || {{}}).map(([sid, src]) => {{
    const top = (src.entries || [])[0];
    if (!top) return "";
    const color = COLORS[sid] || "#38bdf8";
    return `<div class="feed-card" style="border-left-color:${{color}}">
      <div class="feed-meta"><span style="color:${{color}}">${{esc(src.source_name)}} #1</span><span>${{fmtNum(top.primary_metric)}} ${{esc(top.primary_metric_label)}}</span></div>
      <a class="feed-title" href="${{esc(top.url)}}" target="_blank" rel="noopener">${{esc(top.title)}}</a>
    </div>`;
  }}).join("");
}}

// Resonance Cards + SVG interactivity
const resCardsEl = document.getElementById("resonanceCards");
const overlaps = DATA.overlaps || [];
resCardsEl.innerHTML = overlaps.map((ov, idx) => {{
  const rows = (ov.items || []).map(it => {{
    const c = COLORS[it.source_id] || "#38bdf8";
    return `<div class="res-item-row">
      <span class="res-src-pill" style="background:${{c}}">${{esc(it.source_name)}} #${{it.rank}}</span>
      <a href="${{esc(it.url)}}" target="_blank" rel="noopener">${{esc(it.title)}}</a>
    </div>`;
  }}).join("");
  return `<div class="res-card" data-topic="${{idx}}">
    <div class="res-card-head">
      <span class="res-topic-name">${{esc(ov.topic)}}</span>
      <span class="badge b-new">共振 ${{ov.resonance_score}} · ${{ov.platform_count}}榜</span>
    </div>
    ${{rows}}
  </div>`;
}}).join("");

function focusResonance(topicIdx, sourceId) {{
  document.querySelectorAll(".res-link").forEach(el => {{
    const match = (topicIdx !== null && el.dataset.topic === String(topicIdx)) || (sourceId !== null && el.dataset.source === sourceId);
    el.style.opacity = (topicIdx === null && sourceId === null) ? "0.52" : (match ? "1" : "0.08");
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

// Signal Matrix filtering & rendering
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
  const states = [["all","全部状态"],["new","★ 新上榜"],["rising","▲ 上升"],["falling","▼ 下降"],["steady","▬ 持平"]];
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
      const hay = [e.title, e.description, e.language, e.author, ...(e.tags || [])].join(" ").toLowerCase();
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
  document.getElementById("matrixCount").textContent = `显示 ${{rows.length}} / ${{allEntries.length}} 条信号`;
  document.getElementById("matrixBody").innerHTML = rows.map(e => {{
    const c = COLORS[e.source_id] || "#38bdf8";
    const pct = typeof e.primary_metric === "number" ? Math.min(100, Math.round(e.primary_metric / (maxBySource[e.source_id] || 1) * 100)) : 0;
    const tags = (e.tags || []).slice(0, 3).map(t => `<span class="badge b-tag">${{esc(t)}}</span>`).join(" ");
    const disc = e.discussion_url && e.discussion_url !== e.url
      ? ` <a href="${{esc(e.discussion_url)}}" target="_blank" rel="noopener" style="color:var(--cyan);font-size:11px">[讨论]</a>`
      : "";
    const pub = e.published_at ? `<div style="font-family:var(--mono);font-size:10.5px;color:var(--txt-lo);margin-top:4px">${{esc(e.published_at.slice(0,16).replace("T"," "))}}</div>` : "";
    return `<tr>
      <td class="rank-num">#${{e.rank}}</td>
      <td><span style="color:${{c}};font-weight:600;white-space:nowrap">${{esc(e.source_name)}}</span></td>
      <td>${{diffBadge(e.diff_state, e.rank_delta)}}</td>
      <td>
        <a href="${{esc(e.url)}}" target="_blank" rel="noopener" style="font-weight:600">${{esc(e.title)}}</a>${{disc}}
        ${{e.description ? `<div class="desc-sub">${{esc(e.description)}}</div>` : ""}}
      </td>
      <td>
        <div class="metric-bar-wrap">
          <span>${{fmtNum(e.primary_metric)}} ${{esc(e.primary_metric_label || "")}}</span>
          <div class="metric-track"><i style="width:${{pct}}%;background:${{c}}"></i></div>
        </div>
      </td>
      <td>${{tags}}${{pub}}</td>
    </tr>`;
  }}).join("") || '<tr><td colspan="6" class="empty-telemetry">没有符合筛选条件的条目</td></tr>';
}}

// Click source health row to jump to matrix filtered by that source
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

// Download helpers
function downloadFile(filename, content, mime) {{
  const blob = new Blob([content], {{ type: mime }});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}}
document.getElementById("btnExportJson").addEventListener("click", () => {{
  downloadFile("leadbond-trend-snapshot.json", JSON.stringify(DATA, null, 2), "application/json;charset=utf-8");
}});
document.getElementById("btnExportMd").addEventListener("click", () => {{
  const rows = getFilteredEntries();
  const md = ["# LeadBondTrend 筛选导出", "", "| 来源 | 名次 | 标题 | 热度 | 链接 |", "| --- | :---: | --- | :---: | --- |",
    ...rows.map(e => `| ${{e.source_name}} | #${{e.rank}} | ${{e.title.replace(/\\|/g, "/")}} | ${{fmtNum(e.primary_metric)}} ${{e.primary_metric_label || ""}} | ${{e.url}} |`)
  ].join("\\n");
  downloadFile("leadbond-trend-filtered.md", md, "text/markdown;charset=utf-8");
}});

renderSourceChips();
renderMatrix();
</script>
</body>
</html>
"""


def main() -> int:
    cli = argparse.ArgumentParser(description="将 LeadBondTrend 快照 JSON 渲染为 Markdown 报告或科技感交互式 HTML 大屏。")
    cli.add_argument("--input", required=True, help="当前快照 JSON 路径")
    cli.add_argument("--diff", default=None, help="可选：对比的历史快照 JSON 路径")
    cli.add_argument("--html", default=None, help="输出交互式 HTML 大屏路径")
    cli.add_argument("--markdown", default=None, help="输出 Markdown 报告路径（不指定且无 --html 时打印到标准输出）")
    args = cli.parse_args()

    payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
    if args.diff:
        import importlib.util
        spec = importlib.util.spec_from_file_location("leadbond_radar", Path(__file__).resolve().with_name("radar.py"))
        radar = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(radar)
        prev = json.loads(Path(args.diff).read_text(encoding="utf-8"))
        payload["diff"] = radar.compute_diff(payload, prev)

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
