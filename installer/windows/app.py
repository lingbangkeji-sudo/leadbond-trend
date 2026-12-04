"""LeadBondTrend｜领邦观潮 Windows 桌面控制面板（Python 3.9+ 标准库 tkinter，零外部依赖）。"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import threading
import tkinter as tk
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk


APP_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = APP_ROOT / "leadbond-trend"
SCRIPTS_DIR = SKILL_DIR / "scripts"
DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "LeadBondTrend"
HISTORY_DIR = DATA_DIR / "history"
REPORTS_DIR = DATA_DIR / "reports"
LATEST_SNAP = HISTORY_DIR / "latest_snapshot.json"
LATEST_HTML = REPORTS_DIR / "latest_deck.html"


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(f"lb_desktop_{name}", SCRIPTS_DIR / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SOURCE_OPTIONS = [
    ("github", "GitHub 开源热榜"),
    ("hackernews", "Hacker News 极客榜"),
    ("baidu", "百度实时热搜"),
    ("v2ex", "V2EX 热门讨论"),
    ("huggingface", "Hugging Face AI论文"),
    ("lobsters", "Lobsters 极客社区"),
    ("juejin", "掘金技术热榜"),
    ("toutiao", "今日头条热榜"),
]

PRESET_MAP = {
    "全部 8 平台": [k for k, _ in SOURCE_OPTIONS],
    "默认 3 平台": ["github", "hackernews", "baidu"],
    "科技与开发": ["github", "hackernews", "v2ex", "lobsters", "juejin"],
    "AI 前沿": ["github", "huggingface", "hackernews", "lobsters", "v2ex"],
    "中文综合": ["baidu", "toutiao", "v2ex", "juejin"],
}


def sync_agent_skills() -> list[str]:
    """Copy bundled leadbond-trend skill into detected Codex / Antigravity / Claude skills dirs."""
    home = Path.home()
    codex_home = Path(os.environ["CODEX_HOME"]) if os.environ.get("CODEX_HOME") else (home / ".codex")
    targets = [
        ("Codex", codex_home / "skills" / "leadbond-trend", True),
        ("Antigravity", home / ".gemini" / "antigravity" / "skills" / "leadbond-trend", (home / ".gemini" / "antigravity").exists()),
        ("Claude Code", home / ".claude" / "skills" / "leadbond-trend", (home / ".claude").exists()),
    ]
    synced: list[str] = []
    for label, dst, should_install in targets:
        if not should_install:
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists():
            shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(
            SKILL_DIR,
            dst,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        synced.append(f"{label} ({dst})")
    return synced


class LeadBondDesktopApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("LeadBondTrend｜领邦观潮 · 桌面态势雷达")
        self.geometry("760x640")
        self.minsize(700, 580)
        self.configure(bg="#060c18")

        self._busy = False
        self._build_styles()
        self._build_ui()

    def _build_styles(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background="#060c18")
        style.configure("Panel.TFrame", background="#0d172a")
        style.configure("TLabel", background="#060c18", foreground="#e2e8f0", font=("Microsoft YaHei UI", 10))
        style.configure("Panel.TLabel", background="#0d172a", foreground="#cbd5e1", font=("Microsoft YaHei UI", 9))
        style.configure("Title.TLabel", background="#060c18", foreground="#22d3ee", font=("Microsoft YaHei UI", 15, "bold"))
        style.configure("Sub.TLabel", background="#060c18", foreground="#94a3b8", font=("Microsoft YaHei UI", 9))
        style.configure("TCheckbutton", background="#0d172a", foreground="#e2e8f0", font=("Microsoft YaHei UI", 9))
        style.map("TCheckbutton", background=[("active", "#13223b")])
        style.configure("Accent.TButton", background="#0891b2", foreground="#ffffff", font=("Microsoft YaHei UI", 10, "bold"), padding=(16, 9))
        style.map("Accent.TButton", background=[("active", "#06b6d4"), ("disabled", "#334155")])
        style.configure("Ghost.TButton", background="#14233c", foreground="#cbd5e1", font=("Microsoft YaHei UI", 9), padding=(10, 6))
        style.map("Ghost.TButton", background=[("active", "#1e3354")])
        style.configure("Horizontal.TProgressbar", troughcolor="#0f1b30", background="#22d3ee", bordercolor="#1e293b", lightcolor="#22d3ee", darkcolor="#0891b2")

    def _build_ui(self):
        # Header
        head = ttk.Frame(self, padding=(20, 16, 20, 8))
        head.pack(fill="x")
        ttk.Label(head, text="LeadBondTrend｜领邦观潮", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            head,
            text="8 大公开热榜并行采集 · 双语跨平台共振 · 历史排名跃迁对比 · 全中文科技感交互大屏",
            style="Sub.TLabel",
        ).pack(anchor="w", pady=(3, 0))

        # Preset & Source Selection Panel
        src_panel = ttk.Frame(self, style="Panel.TFrame", padding=(16, 12))
        src_panel.pack(fill="x", padx=20, pady=(6, 8))

        preset_row = ttk.Frame(src_panel, style="Panel.TFrame")
        preset_row.pack(fill="x", pady=(0, 8))
        ttk.Label(preset_row, text="快捷视角：", style="Panel.TLabel").pack(side="left", padx=(0, 8))
        for label in PRESET_MAP:
            ttk.Button(
                preset_row,
                text=label,
                style="Ghost.TButton",
                command=lambda k=label: self._apply_preset(k),
            ).pack(side="left", padx=(0, 6))

        grid = ttk.Frame(src_panel, style="Panel.TFrame")
        grid.pack(fill="x")
        self.source_vars: dict[str, tk.BooleanVar] = {}
        for idx, (sid, sname) in enumerate(SOURCE_OPTIONS):
            var = tk.BooleanVar(value=True)
            self.source_vars[sid] = var
            cb = ttk.Checkbutton(grid, text=sname, variable=var)
            cb.grid(row=idx // 4, column=idx % 4, sticky="w", padx=(0, 14), pady=4)

        # Filters & Options Panel
        opt_panel = ttk.Frame(self, style="Panel.TFrame", padding=(16, 12))
        opt_panel.pack(fill="x", padx=20, pady=(0, 8))

        r1 = ttk.Frame(opt_panel, style="Panel.TFrame")
        r1.pack(fill="x", pady=(0, 8))
        ttk.Label(r1, text="包含关键词（空格分隔）：", style="Panel.TLabel").pack(side="left")
        self.term_var = tk.StringVar()
        tk.Entry(r1, textvariable=self.term_var, bg="#08101e", fg="#f1f5f9", insertbackground="#22d3ee", relief="flat", width=22).pack(side="left", padx=(4, 14), ipady=3)

        ttk.Label(r1, text="排除关键词：", style="Panel.TLabel").pack(side="left")
        self.exclude_var = tk.StringVar()
        tk.Entry(r1, textvariable=self.exclude_var, bg="#08101e", fg="#f1f5f9", insertbackground="#22d3ee", relief="flat", width=18).pack(side="left", padx=(4, 0), ipady=3)

        r2 = ttk.Frame(opt_panel, style="Panel.TFrame")
        r2.pack(fill="x", pady=(0, 8))
        ttk.Label(r2, text="GitHub 周期：", style="Panel.TLabel").pack(side="left")
        self.period_var = tk.StringVar(value="日榜 (daily)")
        ttk.Combobox(
            r2,
            textvariable=self.period_var,
            state="readonly",
            width=14,
            values=["日榜 (daily)", "周榜 (weekly)", "月榜 (monthly)", "三榜全查 (all)"],
        ).pack(side="left", padx=(4, 14))

        ttk.Label(r2, text="GitHub 语言：", style="Panel.TLabel").pack(side="left")
        self.lang_var = tk.StringVar()
        tk.Entry(r2, textvariable=self.lang_var, bg="#08101e", fg="#f1f5f9", insertbackground="#22d3ee", relief="flat", width=12).pack(side="left", padx=(4, 14), ipady=3)

        ttk.Label(r2, text="每榜条数：", style="Panel.TLabel").pack(side="left")
        self.limit_var = tk.StringVar(value="12")
        ttk.Spinbox(r2, from_=5, to=30, textvariable=self.limit_var, width=5).pack(side="left", padx=(4, 0))

        r3 = ttk.Frame(opt_panel, style="Panel.TFrame")
        r3.pack(fill="x")
        self.auto_zh_var = tk.BooleanVar(value=True)
        self.diff_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(r3, text="自动汉化外文标题与简介（离线自动降级为中文速览）", variable=self.auto_zh_var).pack(side="left", padx=(0, 16))
        ttk.Checkbutton(r3, text="自动对比上次快照生成排名跃迁图表", variable=self.diff_var).pack(side="left")

        # Action Bar
        act = ttk.Frame(self, padding=(20, 6))
        act.pack(fill="x")
        self.run_btn = ttk.Button(act, text="开始观潮并打开全中文态势大屏", style="Accent.TButton", command=self._start_radar)
        self.run_btn.pack(side="left", padx=(0, 10))
        ttk.Button(act, text="打开上次大屏", style="Ghost.TButton", command=self._open_latest_html).pack(side="left", padx=(0, 8))
        ttk.Button(act, text="同步到 AI Skill 目录", style="Ghost.TButton", command=self._on_sync_skills).pack(side="left", padx=(0, 8))
        ttk.Button(act, text="核验 GitHub Skill", style="Ghost.TButton", command=self._open_skill_inspector).pack(side="left")

        # Progress & Status Log
        prog_box = ttk.Frame(self, padding=(20, 6, 20, 16))
        prog_box.pack(fill="both", expand=True)
        self.progress = ttk.Progressbar(prog_box, mode="indeterminate")
        self.progress.pack(fill="x", pady=(0, 8))

        self.log_text = tk.Text(
            prog_box,
            bg="#08101e",
            fg="#cbd5e1",
            insertbackground="#22d3ee",
            relief="flat",
            font=("Consolas", 10),
            height=11,
            wrap="word",
        )
        self.log_text.pack(fill="both", expand=True)
        self._log("领邦观潮桌面控制台已就绪。点击「开始观潮并打开全中文态势大屏」即可实时抓取热榜。")
        if LATEST_SNAP.is_file():
            self._log(f"已检测到上次历史快照，本次运行将自动生成排名跃迁与涨跌对比图表：{LATEST_SNAP}")

    def _apply_preset(self, name: str):
        selected = set(PRESET_MAP[name])
        for sid, var in self.source_vars.items():
            var.set(sid in selected)

    def _log(self, msg: str):
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"[{ts}] {msg}\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _open_latest_html(self):
        if LATEST_HTML.is_file():
            webbrowser.open(LATEST_HTML.as_uri())
        else:
            messagebox.showinfo("提示", "尚未生成过态势大屏，请先点击「开始观潮并打开全中文态势大屏」。")

    def _on_sync_skills(self):
        try:
            synced = sync_agent_skills()
            if synced:
                self._log("已同步 Skill 到：\n  - " + "\n  - ".join(synced))
                messagebox.showinfo("同步成功", "已将最新 leadbond-trend 同步到以下目录：\n\n" + "\n".join(synced))
            else:
                messagebox.showinfo("提示", "未检测到目标目录。")
        except Exception as exc:
            messagebox.showerror("同步失败", str(exc))

    def _open_skill_inspector(self):
        win = tk.Toplevel(self)
        win.title("GitHub Skill 一键核验")
        win.geometry("560x360")
        win.configure(bg="#060c18")

        top = ttk.Frame(win, padding=14)
        top.pack(fill="x")
        ttk.Label(top, text="输入 GitHub 仓库（owner/repo 或完整链接）：").pack(anchor="w")
        row = ttk.Frame(top)
        row.pack(fill="x", pady=(6, 0))
        target_var = tk.StringVar(value="lingbangkeji-sudo/leadbond-trend")
        tk.Entry(row, textvariable=target_var, bg="#0d172a", fg="#f1f5f9", insertbackground="#22d3ee", relief="flat").pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 8))

        out = tk.Text(win, bg="#08101e", fg="#cbd5e1", relief="flat", font=("Consolas", 10), wrap="word")
        out.pack(fill="both", expand=True, padx=14, pady=(0, 14))

        def _run_inspect():
            target = target_var.get().strip()
            if not target:
                return
            out.delete("1.0", "end")
            out.insert("end", f"正在核验 {target} ...\n")

            def _worker():
                try:
                    mod = _load_script("inspect_skill")
                    res = mod.inspect_repository(target)
                    lines = [
                        f"仓库：{res.get('repo')}（默认分支：{res.get('branch')}）",
                        f"是否含可安装 Skill：{'是' if res.get('is_skill_repo') else '否'}（共发现 {res.get('skill_count', 0)} 个）",
                        "",
                    ]
                    for sk in res.get("skills", []):
                        lines.append(f"- 技能名：{sk.get('name')} | 校验通过：{sk.get('valid')}")
                        lines.append(f"  目录：{sk.get('tree_url')}")
                        if sk.get("install_command"):
                            lines.append(f"  安装指令：{sk['install_command']}")
                        if sk.get("issues"):
                            lines.append(f"  提示：{'；'.join(sk['issues'])}")
                        lines.append("")
                    if res.get("error"):
                        lines.append(f"错误：{res['error']}")
                    text = "\n".join(lines)
                except Exception as exc:
                    text = f"核验失败：{exc}"
                win.after(0, lambda: (out.delete("1.0", "end"), out.insert("end", text)))

            threading.Thread(target=_worker, daemon=True).start()

        ttk.Button(row, text="开始核验", style="Accent.TButton", command=_run_inspect).pack(side="left")

    def _start_radar(self):
        if self._busy:
            return
        sources = [sid for sid, var in self.source_vars.items() if var.get()]
        if not sources:
            messagebox.showwarning("请选择平台", "请至少勾选一个热榜平台。")
            return
        try:
            limit = max(1, min(50, int(self.limit_var.get())))
        except ValueError:
            limit = 12

        period_raw = self.period_var.get()
        if "weekly" in period_raw:
            periods = ["weekly"]
        elif "monthly" in period_raw:
            periods = ["monthly"]
        elif "all" in period_raw:
            periods = ["daily", "weekly", "monthly"]
        else:
            periods = ["daily"]

        terms = [w for w in self.term_var.get().split() if w.strip()]
        excluded = [w for w in self.exclude_var.get().split() if w.strip()]
        language = self.lang_var.get().strip() or None
        auto_zh = self.auto_zh_var.get()
        use_diff = self.diff_var.get()

        self._busy = True
        self.run_btn.configure(state="disabled")
        self.progress.start(12)
        self._log(f"开始并行扫描 {len(sources)} 个平台（每榜 {limit} 条，自动汉化：{'开' if auto_zh else '关'}）...")

        def _worker():
            try:
                radar = _load_script("radar")
                localize = _load_script("localize")
                visualize = _load_script("visualize")

                HISTORY_DIR.mkdir(parents=True, exist_ok=True)
                REPORTS_DIR.mkdir(parents=True, exist_ok=True)

                prev_snap = None
                if use_diff and LATEST_SNAP.is_file():
                    try:
                        prev_snap = json.loads(LATEST_SNAP.read_text(encoding="utf-8"))
                    except Exception:
                        prev_snap = None

                result = radar.collect_radar(
                    sources,
                    periods=periods,
                    limit=limit,
                    terms=terms,
                    excluded=excluded,
                    language=language,
                    previous_snapshot=prev_snap,
                )
                self.after(0, lambda: self._log("抓取完成，正在进行中英双语共振分析与外文条目汉化..."))
                localize.localize_payload(result, auto_translate=auto_zh)

                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                snap_file = HISTORY_DIR / f"snapshot_{stamp}.json"
                html_file = REPORTS_DIR / f"deck_{stamp}.html"

                snap_text = json.dumps(result, ensure_ascii=False, indent=2)
                snap_file.write_text(snap_text, encoding="utf-8")
                # Only update baseline when unfiltered so future diffs stay clean
                if not terms and not excluded and not language:
                    LATEST_SNAP.write_text(snap_text, encoding="utf-8")

                html_content = visualize.render_html(result)
                html_file.write_text(html_content, encoding="utf-8")
                LATEST_HTML.write_text(html_content, encoding="utf-8")

                online = sum(1 for s in result["sources"].values() if s.get("status") != "error")
                ov_cnt = len(result.get("overlaps") or [])
                brief = result.get("briefing_zh") or ""

                def _done():
                    self._log(f"全部完成！在线平台 {online}/{len(sources)}，发现 {ov_cnt} 组跨平台共振话题。")
                    if brief:
                        self._log("导读：" + brief)
                    self._log(f"已生成全中文大屏：{html_file}")
                    webbrowser.open(html_file.as_uri())

                self.after(0, _done)
            except Exception as exc:
                self.after(0, lambda: (self._log(f"运行出错：{exc}"), messagebox.showerror("运行失败", str(exc))))
            finally:
                self.after(0, self._finish_busy)

        threading.Thread(target=_worker, daemon=True).start()

    def _finish_busy(self):
        self._busy = False
        self.progress.stop()
        self.run_btn.configure(state="normal")


def main() -> int:
    try:
        app = LeadBondDesktopApp()
        app.mainloop()
        return 0
    except Exception as exc:
        import traceback

        DATA_DIR.mkdir(parents=True, exist_ok=True)
        log_path = DATA_DIR / "error.log"
        log_path.write_text(traceback.format_exc(), encoding="utf-8")
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(
                0,
                f"领邦观潮启动遇到异常：\n{exc}\n\n详细日志已保存至：\n{log_path}",
                "LeadBondTrend｜领邦观潮 启动错误",
                0x10,
            )
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
