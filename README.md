# LeadBondTrend｜领邦观潮

Hotlist | Trend | Skill | Lingbang Tech

领邦科技出品。用中文指定想看的平台和话题，领邦观潮会读取当前可访问的热榜，按来源列出名次、原文链接和抓取时间，也能把不同平台对同一话题的关注点整理成摘要。

## 安装到 Codex

把下面这句话发给 Codex：

```text
$skill-installer 请安装 https://github.com/lingbangkeji-sudo/leadbond-trend/tree/main/skills/leadbond-trend
```

也可以下载 [领邦观潮 ZIP 安装包](https://github.com/lingbangkeji-sudo/leadbond-trend/releases/latest/download/leadbond-trend.zip)，把 ZIP 拖进 Codex，发送「请把附件里的 leadbond-trend 安装到我的个人 Skills 目录」。手动安装时，将 ZIP 里的 `leadbond-trend` 文件夹复制到个人 Skills 目录，使 `skills/leadbond-trend/SKILL.md` 直接可见。Windows 默认目录为 `%USERPROFILE%\.codex\skills`，macOS 与 Linux 默认为 `~/.codex/skills`。已自定义 `CODEX_HOME` 的用户使用其 `skills` 子目录。

## 这样使用

| 想了解什么 | 发给 Codex |
| --- | --- |
| 多平台热点 | `$leadbond-trend 分别看百度热搜、Hacker News 和 GitHub 日榜的前三名。用中文各写一句话，带上名次和原链接。` |
| 按主题筛选 | `$leadbond-trend 最近各榜有哪些 AI 视频工具？给我匹配理由、所在平台和抓取时间。` |
| 看话题的不同侧面 | `$leadbond-trend 从这次热榜里选一个至少出现在两个平台的话题，对照各自关注点；没有重合就直说。` |
| 找可以安装的 Skill | `$leadbond-trend 找 GitHub 本周上榜的 Codex Skill，核实安装目录，列出原排名和安装指令。` |

## 数据来源与更新

| 内置来源 | 读取范围 |
| --- | --- |
| [GitHub Trending](https://github.com/trending) | 官方日榜、周榜和月榜；保留仓库的原始名次。 |
| [Hacker News](https://news.ycombinator.com/) | 按[官方 Top Stories 接口](https://github.com/HackerNews/API#new-top-and-best-stories)的顺序读取热门条目，附讨论链接。 |
| [百度热搜](https://top.baidu.com/board?tab=realtime) | 实时榜中有名次的条目。 |

每次调用时联网获取，各平台决定自身榜单的更新频率。跨平台保留各自名次，并报告成功读取的范围和时间。指定其他平台时，助手可用浏览工具核对其公开官方榜单。来源暂不可用或未找到匹配时，会在结果中说明。

抓取脚本使用 **Python 3.9+ 标准库**，读取上述公开榜单无需 GitHub 令牌。中文解读、主题匹配和话题摘要由调用此 Skill 的助手完成。只看 GitHub 时可保留日、周、月原排名；主动提供用途后，才显示个性化匹配。

## 从旧版升级

已安装 `github-trending-zh` 的用户可以用上方指令安装新版，再用 `$leadbond-trend` 调用。已经分享的 [旧版 GitHub 热榜 Skill](https://github.com/lingbangkeji-sudo/leadbond-trend/tree/main/skills/github-trending-zh) 仍可单独安装。
