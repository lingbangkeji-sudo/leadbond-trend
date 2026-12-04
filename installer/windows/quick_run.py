"""LeadBondTrend｜领邦观潮 极速一键出图脚本（直接采集全部 8 榜并打开全中文科技感大屏）。"""

from __future__ import annotations

import importlib.util
import json
import os
import webbrowser
from datetime import datetime
from pathlib import Path


APP_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = APP_ROOT / "leadbond-trend" / "scripts"
DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "LeadBondTrend"
HISTORY_DIR = DATA_DIR / "history"
REPORTS_DIR = DATA_DIR / "reports"
LATEST_SNAP = HISTORY_DIR / "latest_snapshot.json"
LATEST_HTML = REPORTS_DIR / "latest_deck.html"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"lb_quick_{name}", SCRIPTS_DIR / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    radar = _load("radar")
    localize = _load("localize")
    visualize = _load("visualize")

    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    prev = None
    if LATEST_SNAP.is_file():
        try:
            prev = json.loads(LATEST_SNAP.read_text(encoding="utf-8"))
        except Exception:
            prev = None

    print("[领邦观潮] 正在并行扫描 8 大公开热榜...")
    result = radar.collect_radar(list(radar.ALL_SOURCES), periods=["daily"], limit=12, previous_snapshot=prev)
    print("[领邦观潮] 正在自动汉化外文条目并生成中文态势导读...")
    localize.localize_payload(result, auto_translate=True)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    snap_text = json.dumps(result, ensure_ascii=False, indent=2)
    (HISTORY_DIR / f"snapshot_{stamp}.json").write_text(snap_text, encoding="utf-8")
    LATEST_SNAP.write_text(snap_text, encoding="utf-8")

    html_file = REPORTS_DIR / f"deck_{stamp}.html"
    html_content = visualize.render_html(result)
    html_file.write_text(html_content, encoding="utf-8")
    LATEST_HTML.write_text(html_content, encoding="utf-8")

    print(f"[领邦观潮] 已生成全中文态势大屏：{html_file}")
    webbrowser.open(html_file.as_uri())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
