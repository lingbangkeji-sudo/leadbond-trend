# LeadBondTrend｜领邦观潮

Hotlist | Trend Telemetry | Cross-Platform Resonance | Skill | Lingbang Tech

领邦科技出品。用中文指定想看的平台、领域或话题，**领邦观潮 v2** 并行采集 **8 大免鉴权公开热榜**，保留原始名次、各平台热度指标与发布时间；内置 **中英双语跨平台话题共振探测**、**历史快照变化对比（Diff）**、**零依赖科技感交互式 HTML 态势大屏** 以及 **GitHub 上榜 Skill 一键核验**。

## 核心能力一览

| 能力模块 | 说明 |
| --- | --- |
| **8 大公开信源并行采集** | GitHub Trending（日/周/月 + 编程语言/自然语言/星数阈值）、Hacker News（Top/Best/New/Show/Ask 5 板块）、百度热搜、V2EX 热门、Hugging Face Daily Papers、Lobsters、掘金热榜、今日头条热榜。 |
| **精准检索与预设视角** | 支持预设 `--source default\|all\|tech\|ai\|cn` 或自定义逗号组合；全平台统一支持 `--term`、`--exclude`（排除优先）与 `--match-mode any\|all`。 |
| **跨平台双语共振探测** | 内置中英双语科技实体对齐（如 `NVIDIA / 英伟达`、`LLM / 大模型`、`Agent / 智能体`），自动识别跨 2 个及以上平台的重合热点并计算共振指数。 |
| **趋势变化对比与全中文科技大屏** | `--save` / `--diff` 自动追踪新上榜、排名上升、下降与下榜；支持全中文界面、每图配套「读图指引」与顶部「本期观潮中文导读」；`--auto-zh` 自动汉化外文标题与简介（离线自动降级为中文领域速览），也支持 `--annotations zh.json` 注入精编中文解读；一键输出 Mermaid 报告或零 CDN 依赖交互式 HTML 态势大屏。 |
| **GitHub Skill 一键体检** | `scripts/inspect_skill.py` 自动检查目标仓库默认分支、`SKILL.md` Frontmatter、目录内文件与目录外引用，直接生成已核实的 `$skill-installer` 安装指令。 |

## Windows 电脑版一键安装（桌面控制台 + 自动同步 AI Skill）

适合希望直接双击使用的 Windows 10/11 用户（无需配置环境、无需管理员权限）：

1. 下载 [Windows 电脑版一键安装包（LeadBondTrend-Windows-Setup.zip）](https://github.com/lingbangkeji-sudo/leadbond-trend/releases/latest/download/LeadBondTrend-Windows-Setup.zip)。
2. 完整解压后，双击 **`双击安装-领邦观潮.bat`**。
3. 安装程序会自动完成：
   - 检测 Python 3.9+（未安装时支持通过 Windows 内置 `winget` 一键自动安装）；
   - 部署桌面控制台与极速出图工具到 `%LOCALAPPDATA%\LeadBondTrend`；
   - 自动同步 `leadbond-trend` Skill 到本机 Codex（以及已检测到的 Antigravity / Claude Code）Skills 目录；
   - 在 **桌面** 与 **开始菜单** 生成「领邦观潮」快捷方式（支持一键卸载）。
4. 日常双击桌面「领邦观潮」，点击「开始观潮并打开全中文态势大屏」，自动采集 8 大热榜、自动汉化外文条目，并自动对比上次快照生成排名跃迁图表。

## 安装到 Codex / Agent Skills

把下面这句话发给 Codex：

```text
$skill-installer 请安装 https://github.com/lingbangkeji-sudo/leadbond-trend/tree/main/skills/leadbond-trend
```

也可以下载 [领邦观潮 ZIP 安装包](https://github.com/lingbangkeji-sudo/leadbond-trend/releases/latest/download/leadbond-trend.zip)，把 ZIP 拖进 Codex，发送「请把附件里的 leadbond-trend 安装到我的个人 Skills 目录」。手动安装时，将 ZIP 里的 `leadbond-trend` 文件夹复制到个人 Skills 目录，使 `skills/leadbond-trend/SKILL.md` 直接可见：

- Windows 默认：`%USERPROFILE%\.codex\skills`
- macOS / Linux 默认：`~/.codex/skills`
- 已自定义 `CODEX_HOME` 的用户使用其 `skills` 子目录

## 这样使用

| 想了解什么 | 发给助手 |
| --- | --- |
| 多平台热点 | `$leadbond-trend 分别看百度热搜、Hacker News 和 GitHub 日榜的前三名，附名次、热度指标、中文摘要和原链接。` |
| 全网科技/AI 观潮 | `$leadbond-trend 扫描全部 8 个平台，重点整理今天 AI 和开源领域的热点，并生成交互式 HTML 态势大屏。` |
| 按条件精准筛选 | `$leadbond-trend 在 GitHub 本周 Python 热榜里找和 Agent 相关且超过 500 星的项目，排除教程类仓库。` |
| 跨平台共振对照 | `$leadbond-trend 从全网热榜找出至少出现在两个平台的话题，画图对照各自关注点；没有重合就直说。` |
| 趋势变化对比 | `$leadbond-trend 对比上次保存的快照和现在的热榜，用图表展示新上榜和排名飙升最快的话题。` |
| 找可安装的 Skill | `$leadbond-trend 找 GitHub 本周上榜的 Codex Skill，自动核实 SKILL.md 和安装目录，列出原排名与安装指令。` |

## 内置数据源

| 内置来源 | 参数名 | 采集口径与元数据 |
| --- | --- | --- |
| [GitHub Trending](https://github.com/trending) | `github` | 日/周/月榜；支持语言与星数筛选；含总星数、Forks、周期新增星数。 |
| [Hacker News](https://news.ycombinator.com/) | `hackernews` | 官方 API 支持 `top`/`best`/`new`/`show`/`ask`；含得分、评论数、作者、发布时间与讨论链接。 |
| [百度热搜](https://top.baidu.com/board?tab=realtime) | `baidu` | 实时热搜数字排名（跳过置顶）；含热度值、标签（新/热/沸/爆）与摘要。 |
| [V2EX 热门](https://www.v2ex.com/?tab=hot) | `v2ex` | 官方公开热门接口；含回复数、所属节点、作者、发布时间与正文摘录。 |
| [Hugging Face Papers](https://huggingface.co/papers) | `huggingface` | 官方 Daily Papers 接口；含点赞、评论、AI 摘要、关键词标签、arXiv 与关联 GitHub 仓库。 |
| [Lobsters](https://lobste.rs/) | `lobsters` | 官方 Hottest JSON；含得分、评论数、标签、发布时间与讨论链接。 |
| [掘金热榜](https://juejin.cn/hot/articles) | `juejin` | 官方文章热榜；含热度值、阅读/点赞/收藏/评论数与作者。 |
| [今日头条热榜](https://www.toutiao.com/) | `toutiao` | 官方热点榜；含热度值与事件标签。 |

所有脚本仅使用 **Python 3.9+ 标准库**，无需第三方依赖、无需配置 API Key。

## 命令行快速参考

在 `skills/leadbond-trend` 目录下运行（Windows 可用 `py -3`）：

```shell
# 1. 统一多平台采集 + 自动汉化 + 生成 Markdown 报告
python3 scripts/radar.py --source all --limit 10 --auto-zh --format markdown

# 2. 保存基线快照，稍后对比趋势变化并生成全中文科技感 HTML 态势大屏
python3 scripts/radar.py --source all --save snap_t1.json
python3 scripts/radar.py --source all --diff snap_t1.json --auto-zh --html trend_deck.html

# 3. 按编程语言、星数与 AND/OR 关键词精准筛选 GitHub 热榜
python3 scripts/trending.py --period all --language rust --min-stars 300 --term ai --term agent --match-mode all

# 4. 核验 GitHub 仓库是否为可安装的 Skill
python3 scripts/inspect_skill.py lingbangkeji-sudo/leadbond-trend
```

## 本地测试与重新打包

在仓库根目录执行：

```shell
# 运行全套单元测试（Python 标准库 unittest）
python3 -m unittest discover -s tests -v

# 重新生成 dist/leadbond-trend.zip（统一 LF 与可复现时间戳）
python3 scripts/package.py
```

## 从旧版升级

已安装 `github-trending-zh` 的用户可直接安装新版并用 `$leadbond-trend` 调用；原有 `scripts/trending.py` 与 `scripts/hotlists.py` 参数保持向后兼容。仓库内 [旧版 GitHub 热榜 Skill](https://github.com/lingbangkeji-sudo/leadbond-trend/tree/main/skills/github-trending-zh) 仍保留单独可用。
