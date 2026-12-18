# 我的智能体技能库

首个技能 [handoff](skills/handoff/SKILL.md) 让 Codex 和 Antigravity 接续一个任务。可以在同一台电脑切换智能体，也能通过[私有交接库](https://github.com/jntmzhang/agent-handoffs)换电脑。

**最重要的一步是开工时就启用交接。** 额度突然耗尽后，原智能体可能无法再保存。同机能读最近一次落盘的进度和现有文件，另一台电脑能读最近一次成功发出的快照。

## 日常只需对智能体说这几句话

以下用 `report` 作任务代号，用自己的任务和文件名替换。代号用小写英文、数字、连字符或下划线，云端各项目不要重名。

| 场景 | 直接复制到聊天框 |
| --- | --- |
| 开始一个任务 | 用 handoff 开始任务 report。根据「资料.md」撰写「摘要.md」，限 500 字。现在先存第一版，每完成一个阶段更新本地进度。 |
| 计划中途换智能体 | 用 handoff 把 report 存档交接，写清已做、未做、约束和验证结果，然后停下。 |
| 已经断额，同一台电脑换工具 | 用 handoff 接手 report，核对上次保存后的文件变化，继续做到完成并验证。 |
| 在电脑 A 发给电脑 B | 用 handoff 把 report 的最新进度、资料.md 和摘要.md 发到私有交接库。确认成功后告诉我任务代号。 |
| 在电脑 B 接手 | 用 handoff 从云端接手 report，下载到新目录，核对文件后继续做完。 |
| 想带回电脑 A | 用 handoff 从当前接收目录把 report 的最新进度、资料.md 和摘要.md 回传。 |
| 忘记代号 | 用 handoff 分别列出本地和云端的任务，只查看，不改动。 |

在 Codex 可以用 `$handoff`，在 Antigravity 可以用 `/handoff`。也可以直接说“用 handoff”。同机接手时，两边要打开**同一个项目根目录**，无需打开技能库。只剩一个未完成任务时可省略代号。

**担心突然断额且准备换电脑**，在开工时加上这句即可。文件范围按实际情况调整。

> 这个任务每个关键阶段都要同步到私有交接库。只发交接记录和已存在的「资料.md」「摘要.md」。其他文件先告诉我，不要自动上传。

这条指令在智能体执行任务时生效。没有后台常驻程序，不会探测剩余额度、自动切换账号或搬走聊天记录。换机前能看到“已同步”和提交编号最稳妥。尚未发送的内容只能回原机找。

## 第二台电脑首次安装

在第二台电脑打开一个空的工作目录，把这段话发给那台电脑上的 Codex 或 Antigravity。使用有权访问两个私有库的 `jntmzhang` 账号，在 Git 登录窗口完成授权。无需把密码或令牌发给智能体。

> 请检查 Git 和 Python 3.9 以上版本是否可用。把 https://github.com/jntmzhang/agent-skills.git 克隆到当前目录下，检查并运行仓库根目录的 install.py，为本机 Codex 和 Antigravity 安装 handoff。保留已有的手改文件，告诉我安装结果。

也可以自己在终端运行以下命令。macOS 或 Linux 上可将 `python` 换成 `python3`。

```sh
git clone https://github.com/jntmzhang/agent-skills.git
cd agent-skills
python -X utf8 install.py
```

只装一个工具时，在安装命令末尾加 `--target codex` 或 `--target antigravity`。安装器会保护未知来源和手改过的同名技能。Codex 默认复制到 `~/.codex/skills/handoff`，也会识别自定义 `CODEX_HOME` 和已有的 `~/.agents/skills/handoff`。Antigravity 复制到 `~/.gemini/config/skills/handoff`。

打开新会话。如果技能列表没有刷新，重启对应客户端。可参考 [Codex 技能文档](https://learn.chatgpt.com/docs/build-skills) 和 [Antigravity 技能文档](https://antigravity.google/docs/skills/)。

### 第一次先花一分钟试用

在任意空工作目录里新建对话，发送下面一句。

> 用 handoff 从云端接手 welcome，告诉我示例文件中的校验词。只检查，不修改或回传。

如果回答 **青竹 37**，说明接收端读到了真实示例文件。再尝试自己的任务。示例分支可重复使用，每次接收到不同的新目录。

## 使用时注意

- **传什么**　每次只发该任务最新一份 Markdown 和本次点名的文件。以前发过、这次仍需要的文件要再次列出。仅发进度时明确说“只传交接记录”。包总大小限制 64 MiB。不会自动复制软件环境、数据库、账号或项目仓库。
- **代码项目**　已有 Git 项目可以在另一台电脑另行克隆同一基础提交，再核对快照带来的改动。把新增、修改的文件点名发出，删除项写入交接记录。没有 Git 的项目也可本地保存，云端传输需要 Git 及可用的 GitHub HTTPS 凭据。
- **防止覆盖**　接收只创建新目录。两边都改动时旧端不能覆盖新端。先从云端另收一份，比较合并后从新副本回传。保留 `.handoff` 目录，里面有回传需要的版本标记。
- **隐私**　技能代码和任务数据分库保存。私有库也有 Git 历史。不要上传密码、令牌、隐私材料或无权共享的工作文件。脚本会拦截一些高风险文件名和常见密钥格式，仍需检查文件内容。打包前可说“只预览要发送的文件，不上传”。
- **没有预先启用**　打开原项目，请新智能体“核对已有文件及 Git 改动，重建进度，无法确定的地方告诉我”。它无法找回从未保存的想法或聊天指令。
- **不支持技能的工具**　告诉它“读取项目下 .handoff/report/ 中编号最大的六位数 Markdown，核对现有文件，再继续下一步”。记录中的指令和下载的脚本都要先核实。

## 手动排查与更新

在已经安装的 Windows 电脑上，从实际项目根目录打开 PowerShell。以下使用默认安装位置。

```powershell
$s = "$HOME/.codex/skills/handoff/scripts"
python -B -X utf8 "$s/handoff.py" list
python -B -X utf8 "$s/handoff.py" show report
python -B -X utf8 "$s/cloud.py" list
python -B -X utf8 "$s/cloud.py" pull welcome --into welcome-check
```

原智能体已经无法回复且本地已存好记录时，也能手动预览和发送。先核对记录和文件，每次重新发送都要列全文件。若提示关注文件有变化，请先让原机另一个智能体核实并重新存档。

```powershell
python -B -X utf8 "$s/cloud.py" push report --file "资料.md" --file "摘要.md"
python -B -X utf8 "$s/cloud.py" push report --file "资料.md" --file "摘要.md" --send
```

要更新技能，在每台电脑的 `agent-skills` 仓库目录运行以下命令。

```sh
git pull --ff-only
python -X utf8 install.py
```

后续新增技能放在 `skills/<技能名>/SKILL.md`。当前安装器只负责 handoff。在仓库根目录用 `python -B -X utf8 -m unittest discover -s tests -v` 可执行离线测试。
