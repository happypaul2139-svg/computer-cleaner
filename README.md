# Computer Cleaner · 磁盘清理助手

一个带中文交互网页的本地磁盘清理工具。可以独立运行，也可以通过支持本机脚本的 AI Agent 启动。适合检查 Mac 和 Windows 电脑里的大文件、重复下载、微信历史备份与系统快照。保留浏览器登录信息、应用缓存、聊天记录和项目文件。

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

默认扫描当前用户的主目录及部分系统备份位置。可追加 `--root "目录路径"` 只分析同卷指定目录，系统快照仍单独查询。首次可指定一个小目录试用。仅主目录和标准 Downloads 目录启动的扫描开放候选操作。Windows 实现尚未在 Windows 实机验证，建议先只读试用。macOS 已用模拟数据测试页面，并以空文件验证系统废纸篓。

<a id="agents"></a>

## 使用 AI Agent 启动

适用于 Codex、WorkBuddy、Claude Code、DeepSeek Harness、豆包工作、千问办公等工具。百度搭子（DuMate）的接入条件见下表。点击工具名称可查看平台文档。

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
| [百度搭子（DuMate）](https://cloud.baidu.com/doc/Dumate/s/5mmydgic3) | 本项目尚未确认桌面端能否直接导入并运行本机脚本。若客户端已提供本地执行工具，可让它读取解压目录并按下方提示启动。否则请独立运行。 |
| [腾讯 CodeBuddy IDE](https://www.codebuddy.cn/docs/ide/Features/Skills) | 放到工作区的 `.codebuddy/skills/computer-cleaner/`。 |

上表按各平台公开文档整理，尚未逐一完成客户端端到端测试。技能可导入与能否在本机执行脚本取决于客户端版本、授权范围和组织策略。`~` 表示用户主目录，Windows 下可用 `%USERPROFILE%` 定位。若已有同名技能，先核对版本，避免重复安装。

### 复制给 Agent 的提示词

> 请使用 computer-cleaner 技能，在我的电脑上以 --read-only 模式启动本地磁盘分析网页。重点检查微信备份、系统快照、重复下载和大文件。请保持服务运行，让我在本机浏览器查看结果。不要上传扫描信息，不要移动或删除文件。如果只能在云端运行，请停止并告诉我如何本地启动。

需要勾选清理时，先结束只读服务，再让 Agent 按正常模式启动。由你在网页中核对完整路径并确认操作。

## 怎么看结果

| 页面 | 作用 |
| --- | --- |
| 清理中心 | 搜索、排序、分类全选、实时统计。默认不选，筛选后仍保留隐藏选择，执行前展示全部路径并要求输入确认文字。 |
| 空间分析 | 查看卷容量与主目录下的大目录。目录统计包含子项，不能跨层相加。重新扫描对比本次会话的条目变化。 |
| 备份管理 | 识别常见新旧微信备份目录、MobileSync、历史清理副本、部分系统更新目录。macOS 查询 APFS 与 Time Machine，Windows 尝试查询卷影副本。权限不足时不提升权限。 |
| 保护与遗漏 | 查看受保护的大文件、历史版本线索、跳过原因及忽略名单。通过“所在目录”在系统中核对。 |

**只开放当前用户 Downloads 顶层的部分安装包和已验证有副本的重复压缩包。** 同大小候选做 SHA-256 校验，重复组锁定一份。安装包仍可能有用，请自行核实。应用备份请从应用内管理。未识别或无法判断的文件不会自动清理。

### 空间与隐私

- 文件大小不等于可释放空间。APFS 克隆、快照、压缩与稀疏文件可能共享磁盘块。Windows 分配量、实际独占空间和最终释放量无法确认时显示未知。只调用系统回收接口，不额外复制，不自动清空。移入回收站后通常不会立即增加可用空间。可从系统回收站恢复，勿在未核实前清空。
- 页面仅绑定 127.0.0.1，使用会话令牌和来源检查，无统计上报或外部网页资源。扫描结果仅驻留内存。主动忽略的路径保存在主目录的 `.computer-cleaner-ignore.json`。页面、终端与浏览器历史可能包含隐私信息。
- 不是全盘取证工具。未遍历其他分区、未授权目录、已识别的同步目录和链接。自定义备份、重定向下载目录、特殊语言的文件夹名可能漏检。同步盘或网络主目录请勿运行清理。无法确认备份完整性，不会读取聊天正文。扫描期间避免其他程序替换文件。
- 自测命令为 `python3 -m unittest discover -s tests`。测试用临时目录，模拟回收操作。

[Apache License 2.0](LICENSE)
