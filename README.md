# GitHub 热榜中文搜索

用自己的话找 GitHub 热榜项目。例如，告诉 Codex「我想在 Windows 上给视频自动加字幕」，它会从当前榜单里找相关项目，给出英文原简介、中文解读、匹配理由和 GitHub 原链接。直接问「今天热榜有什么」即可按官方顺序浏览。读榜和自定义搜索均可匿名访问 GitHub。

## 安装到 Codex

在 Codex 对话框发送下面这条指令，即可从[公开技能目录](https://github.com/lingbangkeji-sudo/github-trending-zh-skill/tree/main/skills/github-trending-zh)安装：

```text
$skill-installer 请安装 https://github.com/lingbangkeji-sudo/github-trending-zh-skill/tree/main/skills/github-trending-zh
```

### 朋友发来 ZIP

把朋友发来的 `github-trending-zh.zip` 附到 Codex 桌面版或提供电脑上的 ZIP 路径，发送下面这句话。也可以从[发布页下载 Skill 安装包](https://github.com/lingbangkeji-sudo/github-trending-zh-skill/releases/latest/download/github-trending-zh.zip)。

> 请将这个 ZIP 里的 github-trending-zh 安装到我的个人 Skills 目录。安装后检查 github-trending-zh/SKILL.md 和 scripts/trending.py 是否都在。如果已有同名 Skill，请先告诉我。

手动安装时，打开 ZIP，将里面的 `github-trending-zh` 文件夹复制到个人 Skills 目录。Windows 默认在 `%USERPROFILE%\.codex\skills`，macOS 和 Linux 默认在 `~/.codex/skills`。设置过 `CODEX_HOME` 的用户放在其 `skills` 子目录。解压完成后，`skills/github-trending-zh/SKILL.md` 应直接可见。安装后在下一条消息输入：

```text
$github-trending-zh 帮我用中文看本周热榜前五名，保留原排名和链接。
```

## 按自己的需求搜索

| 想做什么 | 可以这样说 |
| --- | --- |
| 浏览原榜 | 今天热榜前五名是什么？给我中英对照。 |
| 自定义用途 | 我想自动整理 PDF 发票。帮我看日榜、周榜、月榜，把支持本地运行的项目排在前面。 |
| 加入排除条件 | 本月有哪些记账工具？排除证券交易，注明哪些能在 Windows 上用。 |
| 找可以安装的 Skill | 找适合做演示文稿的 Codex Skill。核实技能目录，并给我可复制的安装指令。 |

每次调用时读取 GitHub 当前展示的榜单，并报告抓取时间。没有输入自定义需求时，直接展示原榜；给出需求后，才会显示「适合我的」匹配结果。若[官方热榜](https://github.com/trending)内没有匹配，助手会说明本次检索范围，提供一个可点的 GitHub 全站仓库搜索链接。你也可以直接说「继续查全站」。

## 搜到其他 Skill 后怎么装

看中某一项，可以直接告诉 Codex「帮我核实第 2 个是不是可安装的 Skill，给我安装指令」。确认后，把结果里的 `$skill-installer` 那一行发到 Codex，再用 `$技能名` 加上你要做的事。一个仓库可以包含多个技能，请使用所选技能自己的目录链接。

少数技能需要一起安装仓库里的其他组件，热榜会给出作者的 Codex 安装方法。普通软件也会上热榜，结果会给出项目主页，安装方法见项目自己的 README 或 Releases。

## 运行环境

自带的抓取脚本使用 Python 3.9 或更新版本的标准库，读取公开榜单无需 GitHub 令牌。中文解读由调用这个 Skill 的助手完成。也可以直接运行脚本查看周榜原始数据。

```shell
python3 skills/github-trending-zh/scripts/trending.py --period weekly
```

Windows 安装了 Python 启动器时可把命令开头换成 `py -3`。
