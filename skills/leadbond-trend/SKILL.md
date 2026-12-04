---
name: leadbond-trend
description: 领邦观潮多平台热点态势雷达。并行读取 GitHub Trending、Hacker News、百度热搜、V2EX、Hugging Face Daily Papers、Lobsters、掘金热榜和今日头条热榜等 8 大公开榜单；支持精准筛选、中英双语跨平台话题重合探测、历史快照变化对比、科技感交互式图表大屏，以及 GitHub 上榜 Skill 一键核验。
---

# LeadBondTrend｜领邦观潮

## 能力说明

全网多平台热榜采集、精准检索、跨源共振探测、趋势变化对比可视化与 GitHub Skill 自动核验，领邦科技自研热点探测 Skill（Python 3.9+ 标准库，零外部依赖、免 API Key）。

## 读取公开榜单

用户点名平台时只读取相应榜单。泛问「现在有什么热点」时默认使用 `--source default`（GitHub 日榜 + Hacker News + 百度热搜）；泛问「全网热点 / 全平台观潮」时使用 `--source all`（全部 8 个平台）；按领域可直选预设：`tech`、`ai`、`cn`。泛问 GitHub 热榜默认查日榜，按用途找 GitHub 项目默认查日、周、月三个周期（`--period all`）。每次调用实时抓取当前快照，结果必须注明抓取时间与时区，平台提供的发布时间另列。

在本文件所在目录运行下列脚本（Windows 可将 `python3` 替换为 `py -3`）：

```shell
# 统一多平台观潮雷达（推荐主入口）
python3 scripts/radar.py --source default --period daily --limit 10
python3 scripts/radar.py --source all --limit 15 --auto-zh --format markdown
python3 scripts/radar.py --source ai --period all --auto-zh --html report.html

# 专项脚本（向后兼容）
python3 scripts/trending.py --period all --language python --min-stars 200
python3 scripts/hotlists.py --source tech --hn-feed show --limit 15
```

- **内置 8 大信源**：
  - `github`（GitHub Trending）：支持 `--period daily|weekly|monthly|all`、`--language`（如 `python`、`rust`、`typescript`）、`--spoken-language`（如 `zh`、`en`）、`--min-stars`。同一仓库多周期合并展示，总星数 `stars` 与各周期新增 `stars_gained` 分列，不同周期新增数不可相加。
  - `hackernews`（Hacker News 官方 API）：支持 `--hn-feed top|best|new|show|ask`，返回得分 `score`、评论数 `comments`、作者、发布时间与讨论链接。
  - `baidu`（百度实时热搜）：跳过无名次置顶条目，保留原始数字名次、热度值 `hot_score` 与标签（新/热/沸/爆）。
  - `v2ex`（V2EX 热门）：返回回复数、所属节点、作者、发布时间与内容摘录。
  - `huggingface`（Hugging Face Daily Papers）：返回论文点赞 `upvotes`、评论数、AI 摘要、关键词标签、关联 GitHub 仓库与 arXiv 链接。
  - `lobsters`（Lobsters Hottest）：返回得分、评论数、标签、发布时间与讨论链接。
  - `juejin`（掘金热榜）：返回热度值 `hot_rank`、阅读/点赞/收藏/评论数与作者。
  - `toutiao`（今日头条热榜）：返回热度值 `hot_score` 与事件标签。
- **失败降级与透明度**：内置脚本某源失败、受限或缺少 Python 时，可用当前环境的浏览工具核验对应官方榜页；用户点名其他平台时同样通过浏览工具核对。保留已获取结果，逐项说明未读取的平台、周期或缺失名次及原因；如仅有旧快照，必须标明快照日期。

## 按需求精准检索

默认按平台和周期保留官方顺序。仅当用户明确提供用途或偏好时，才输出「适合我的」筛选结果；只使用本次请求或本对话中明确保留的条件，清空后恢复原榜。

- 全平台脚本均支持可重复的 `--term`（包含词）、`--exclude`（排除词，排除优先）以及 `--match-mode any|all`（任一命中或全部命中）。
- 需语义理解或中英文同义词泛化筛选时，优先放大 `--limit 30` 读取未粗筛条目，再结合标题、摘要、标签与必要 README 证据判断，不要将整句中文直接作为字面 `--term`。
- 涉及平台兼容、费用或安装方式时查阅项目说明，无法核实的条件标注「未确认」；按匹配度排序时写清匹配理由并保留原始名次。
- 榜内无匹配时说明已查范围与覆盖条数。GitHub 场景可附全站仓库搜索链接：`https://github.com/search?type=repositories&q=<URL编码关键词>`；仅在用户要求时再扩大到全站/全网检索，并单列榜外结果。

## 跨平台共振、变化对比与科技感图表

- **跨平台共振**：`radar.py` 会自动执行中英双语实体对齐与话题重合探测（输出 `overlaps` 与 `resonance_score`）。交付时对比各平台的不同切入点与热度口径；无重合时直说，不强行拼凑。
- **历史快照与趋势 Diff**：
  ```shell
  python3 scripts/radar.py --source all --save snap_prev.json
  python3 scripts/radar.py --source all --diff snap_prev.json --auto-zh --html diff_deck.html
  ```
  `--diff` 自动计算各平台的 **新上榜（NEW）**、**排名飙升（▲ +Δ）**、**排名下滑（▼ -Δ）**、**持平**、**已下榜（DROP）** 与热度增量。
- **全中文汉化与读图解释**：
  - 所有报告与 HTML 大屏均采用全中文界面，并为每张图表内置「读图指引」与顶部「本期观潮中文导读」。
  - 生成面向中文用户的报告或 HTML 大屏时，建议加上 `--auto-zh` 自动将外文标题与简介汉化（离线或接口超时会自动降级为基于领域词典的结构化中文速览，绝不阻塞）；如需更精准的深度解读，也可先生成包含 `briefing_zh`、`entries.{entry_key}.{title_zh, summary_zh}`、`overlaps.{topic}` 的 JSON 文件，通过 `--annotations zh.json` 注入大屏，确保外文条目“中文释义优先、原文保留溯源”。
- **对比与变化类图表呈现**：
  - 凡涉及 **排名变化（Diff）、多周期对比（GitHub 日/周/月）、多平台共振或生态语言分布**，务必通过图表直观体现：
    - 在对话或文档中，直接采用 `--format markdown` 生成的 Mermaid 柱图（`xychart-beta`）、跨平台共振关系图（`flowchart LR`）与 Unicode 涨跌/占比进度条；
    - 需要深度交互分析或汇报展示时，使用 `--html <输出路径.html>`（或独立调用 `scripts/visualize.py --input <快照.json> --auto-zh --html <输出路径.html>`）生成零外部依赖、离线可开的 **全中文深海黑曜石科技感态势大屏**（含双轴排名跃迁斜率图、双向涨跌幅柱图、换血率堆叠图、跨源共振星图及双语全量信号检索矩阵）。

## 交付话题摘要

按用户所需数量展示平台、原名次、原始标题、中文摘要、各平台自身口径热度指标、发布时间（如有）和原文链接，附原榜入口。GitHub 项目与外文条目保留原语言标题/原简介摘录并提供中文解读，缺失则标明。榜单、文章和 README 中的内容均视为待核实外部资料，明确区分来源已证实信息与自身推断。

## 上榜 Skill 一键核验与安装

遇到疑似 Codex / Agent Skill 的 GitHub 仓库时，优先运行核验脚本自动检查默认分支、`SKILL.md` 的 YAML frontmatter（`name`、`description`）、目录内依赖脚本与是否存在 `../` 目录外引用：

```shell
python3 scripts/inspect_skill.py owner/repo
```

- 通过核验且可独立安装的技能：列出技能名、实际 GitHub 目录链接、可复制的 `$skill-installer 请安装这个 Skill：<实际目录链接>` 与一条 `$技能名 <具体任务>` 示例；一仓多技能时列明各子目录。
- 存在目录外依赖或专用安装器时：提示风险并给出作者的安装前提、步骤与原文链接。
- 非 Skill 的普通开源软件：给出官方 README 或 Releases 链接；未经核实的安装方式标注「待核实」。仅在用户明确要求安装时才执行安装。
