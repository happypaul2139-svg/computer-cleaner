# Computer Cleaner · 磁盘清理助手

一个带中文交互网页的本地磁盘清理工具。可以独立运行，也可以通过支持本机脚本的 AI Agent 启动。适合检查 Mac 和 Windows 电脑里的大文件、重复下载、下载日志、崩溃转储、微信历史备份与系统快照。保留浏览器登录信息、应用缓存、聊天记录和项目文件。

**[AI Agent 接入指南](#agents)**　·　[下载 ZIP](https://github.com/happypaul2139-svg/computer-cleaner/archive/refs/heads/main.zip)　·　[清理规则](references/rules.md)　·　[Skill 入口](SKILL.md)

## 两分钟启动

需要 Python 3.9 或更新版本。运行时仅使用标准库，无需 Node、管理员权限或 AI 账号。

1. 下载 ZIP 并完整解压。把项目放在本地非同步目录。
2. macOS 双击 `Start.command`，Windows 10/11 双击 `Start.cmd`。若系统阻止脚本或没有执行权限，可以在解压目录打开终端，使用下方命令。
3. 浏览器自动打开随机端口的本机页面。保留终端窗口，扫描过程中会更新文件数量。结束时在终端按 Ctrl+C。浏览器没有打开时，复制终端打印的完整网址到本机浏览器，勿外发。

| 平台 | 正常启动 | 仅读取，不开放清理 |
| --- | --- | --- |
| macOS | `python3 scripts/cleaner.py` | `python3 scripts/cleaner.py --read-only` |
| Windows | `py -3 scripts/cleaner.py` | `py -3 scripts/cleaner.py --read-only` |

想直接看清理清单，可在启动命令后加 `--quick`。它检查个人目录与已知独立备份位置，跳过其他受保护目录及系统快照统计。

默认扫描当前用户的主目录及部分系统备份位置。可追加 `--root "目录路径"` 只分析同卷指定目录，系统快照仍单独查询。首次可指定一个小目录试用。只允许操作当前用户主目录内可识别的个人文件和独立备份。独立备份识别需要从主目录启动。Windows 实现尚未在 Windows 实机验证，建议先只读试用。macOS 已用模拟数据测试页面，并以空文件验证系统废纸篓。

<a id="agents"></a>

## 使用 AI Agent 启动

适用于 Codex、WorkBuddy、Claude Code、DeepSeek Harness、豆包工作、千问办公等工具。点击工具名称可查看平台文档。

**先确认运行位置。** Agent 需要能在你的电脑上运行 Python 3.9+、读取目标目录，并保持本地网页服务运行。如果任务只在云端或隔离沙箱运行，扫描结果只反映该环境。请改用上面的独立启动方式，无需上传个人文件或开放公网端口。

### 安装方法

下载并解压本页顶部的 ZIP，将包含 `SKILL.md` 的文件夹改名为 `computer-cleaner`。保留同级的 `scripts/`、`assets/` 和 `references/`，不要只复制 Markdown 文件。需要上传 ZIP 时，将这个文件夹重新压缩为 `computer-cleaner.zip`。

| AI Agent | 接入方式 |
| --- | --- |
| [Codex](https://developers.openai.com/codex/skills/) | 将整个文件夹放到 `~/.agents/skills/`，在对话中输入 `$computer-cleaner`。 |
| [腾讯 WorkBuddy](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market) | 在「技能」→「添加技能」→「上传技能」中选择本地技能包。 |
| [Claude Code](https://code.claude.com/docs/en/skills) | 放到 `~/.claude/skills/computer-cleaner/`，在会话中输入 `/computer-cleaner`。 |
| [DeepSeek Harness](https://deepseek-harness.github.io/deepseek-harness/reference/subsystems/skills) | 放到当前项目的 `.dsh/skills/computer-cleaner/`，确保该目录下直接包含 `SKILL.md`。 |
| [豆包工作](https://www.doubao.com/work/docs/zh-cn/articles/081010973544) | 在「插件·技能·伙伴」的技能页选择「上传技能」，上传完整文件夹。 |
| [千问办公（QwenWork）](https://docs.qwenwork.cn/features/skills) | 放到 `~/.qwenworkcn/skills/computer-cleaner/`，在新对话中按名称调用。 |
| [腾讯 CodeBuddy IDE](https://www.codebuddy.cn/docs/ide/Features/Skills) | 放到工作区的 `.codebuddy/skills/computer-cleaner/`。 |

上表按各平台公开文档整理，尚未逐一完成客户端端到端测试。技能可导入与能否在本机执行脚本取决于客户端版本、授权范围和组织策略。`~` 表示用户主目录，Windows 下可用 `%USERPROFILE%` 定位。若已有同名技能，先核对版本，避免重复安装。

### 复制给 Agent 的提示词

```text
请使用 computer-cleaner 技能帮我清理电脑，打开可视化清理页面，让我自行选择需要清理的文件。
```

## 怎么看结果

页面只列出可以清理的项目，按预计能腾出的空间从大到小排列。

- **建议清理** 包括重复下载的文件、软件崩溃记录和安装包。确认不再需要后再选。
- **自主决定** 包括备份、照片、视频、文档和项目素材，可能是唯一原件。点「查看详情」可以逐项勾选。

同一类文件合并展示。例如两套微信备份共用一批数据时，会说明只删一套和两套都删的区别。顶部「已选文件大小」是各文件大小相加的结果，实际能腾多少请看「清空后预计能腾出」。页面使用十进制 GB 和 MB，无法判断时显示「暂时无法估算」。

点击 **定位文件**，页面会高亮目标并请求 Finder 或 Windows 文件资源管理器选中它。**定位备份** 对应整套备份所在的文件夹。系统未选中时可复制完整路径。更新后请重启服务，使用新会话地址。

所有分类在同一页，按大小排序。每组显示用途及移走后的影响，长列表可以继续展开。全选覆盖当前搜索匹配的整组，包含尚未展开的行。顶部“已选文件大小”和底栏实时同步，包含筛选后隐藏的已选项。提交前会展示每项的完整路径和影响，需要输入确认文字。

| 可以自主选择的内容 | 移走前需要核对 |
| --- | --- |
| 照片、视频、文档、设计稿、音频 | 可能是唯一原件，对应的本地路径和引用会失效 |
| 项目素材、渲染帧、预览 | 工程可能无法正常预览或导出，先确认能否再生成 |
| 安装包、独立压缩包、历史版本 | 离线安装或回退可能需要这些文件 |
| 下载日志、Java 崩溃记录及转储 | 后续排障、审计是否仍需要 |
| 重复下载文件 | 本机完整 SHA-256 校验，默认锁定一份基准，其他路径可能仍有引用 |
| 微信历史备份、设备备份、历史清理副本 | 只允许按可识别的完整目录选择。先退出相关应用，停止同步，核对是否有其他可用恢复来源 |

应用运行目录、缓存、登录凭据、系统快照等仍受保护。备份仅按路径结构识别，不能证明副本完整或一定可恢复。未识别的文件类型不会开放，具体范围见[清理规则](references/rules.md)。

### 空间与隐私

- 在支持相应文件属性的 macOS 上，先统计独占字节。只有同一 APFS 克隆组的全部引用都已选中，才将相同的共享分配量计入一次。例如两份共享 48 GiB 数据的备份，只选一份可能几乎不释放空间，两份一起清空约释放 48 GiB。引用数不一致、属性不可用或共享量不一致时显示未知。估算来自扫描时的文件元数据，无法逐块确认部分写入、快照或扫描后的变化。
- 文件大小不等于可释放空间。APFS 克隆、快照、压缩与稀疏文件可能共享磁盘块。Windows 分配量、实际独占空间和最终释放量无法确认时显示未知。只调用系统回收接口，不额外复制，不自动清空。移入回收站后通常不会立即增加可用空间。可从系统回收站恢复，勿在未核实前清空。
- 页面仅绑定 127.0.0.1，使用会话令牌和来源检查，无统计上报或外部网页资源。扫描结果仅驻留内存。主动忽略的路径保存在主目录的 `.computer-cleaner-ignore.json`。页面、终端与浏览器历史可能包含隐私信息。
- 不是全盘取证工具。未遍历其他分区、未授权目录、已识别的同步目录和链接。自定义备份、重定向下载目录、特殊语言的文件夹名可能漏检。同步盘或网络主目录请勿运行清理。无法确认备份完整性，不会读取聊天正文。扫描期间避免其他程序替换文件。
- 自测命令为 `python3 -m unittest discover -s tests`。测试用临时目录，模拟回收操作。

[Apache License 2.0](LICENSE)
