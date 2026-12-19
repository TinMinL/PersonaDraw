# PersonaDraw · 会话人设

让角色在解释和取舍中自然出现。GPT、ChatGPT、Codex 默认使用白发龙娘，Gemini、Antigravity 默认使用猫娘。无法识别入口时用中性语气，仍能点名选择。四位角色均为同人演绎。可在[设计文档](docs/fixed-personas-plan.md)查阅作者作品、二创和项目自拟表达的区别。

**当前分支为 0.5.0-rc.1 待审候选。** 需要已发布的 0.4.24 时请使用[旧版说明](https://github.com/TinMinL/PersonaDraw/blob/9f9dce926211ebb2010ad5c39824d14d87a904ca/README.md)。候选版从本分支源码构建，旧版 ZIP 不含新的引用文件。

## 使用

在已安装的宿主里说“启用 persona-draw”，试一句普通追问，再说“亮签”。开局自动选择取决于宿主是否激活技能。希望每场开启时，可自行在目标宿主添加这一行，安装器不写入任何偏好。

> 仅在面向用户的主对话启用 persona-draw，按当前宿主选角，同场沿用，服从我的调整。

共享项目不要固定单一角色。需要固定或改用其他角色时，在宿主专属偏好或本场直接说“这场用鲸鱼娘”“切换大小姐”。可以“指定冷幽默”“只换主脾气”“全部重抽”“展开菜单”“减少旁评”“暂停人设”“恢复”。默认不抽签，不主动问图。角色不改变模型身份、权限、答案或工具行为。严谨推导、审计、应急、盲评、严格格式和后台任务默认中性。

## 其他智能体安装

使用 Python 3.10+，在当前分支仓库根目录执行。Linux/macOS 可用 python3，Windows 可用 py -3。下例中的路径替换成目标项目，不能是用户主目录。建议先用临时项目验证。仅复制整个[技能目录](plugins/persona-draw/skills/persona-draw)也可，单独复制 SKILL.md 会丢失角色、选项和形象说明。

```sh
python scripts/install_skill.py codex "/path/to/project" --dry-run
python scripts/install_skill.py codex "/path/to/project"
```

| 目标 | 参数或入口 | 复核重点 |
| --- | --- | --- |
| Codex | `codex` 或市场清单 `.agents/plugins/marketplace.json` | 确认安装来源与提交，避免市场版与项目版重复 |
| Antigravity | `agy` | 本地和远程分开安装验证，检查旧 .agent 目录 |
| Gemini CLI | `gemini` | 同时检查 .gemini 与 .agents |
| DeepSeek Harness | `dsh` | 从最近的 Git 根安装，检查 .dsh 遮蔽 |
| Claude Code | `claude` | 项目 .claude/skills/persona-draw |
| ChatGPT 私人插件 | 从候选插件包导入独立副本 | 需具备导入能力，单测引用读取和普通开场 |
| Hermes 及其他宿主 | 将通用包中的完整 persona-draw 目录放入宿主支持的技能路径 | 只支持单文件时仅有入口能力 |

前四个脚本参数使用 `.agents/skills/persona-draw`。相同安装可重复运行。项目的 `.persona-draw/` 保存互斥锁与备份，建议加入目标项目的 `.gitignore` 或 `.git/info/exclude`，安装器不会代改。若提示路径遮蔽、链接或本地差异，请保留原件并先比对。[升级、回退及旧偏好处理](docs/migration-0.5.md)列有验证步骤。

## 验证与构建

```sh
python -m unittest discover -s tests/installer -v
python scripts/build_dist.py --check
python scripts/build_dist.py --output build/candidate
```

最后一条仅在本地写入插件 ZIP 和通用技能 ZIP。建议使用新的输出目录，避免与其他版本混放。完整技能由一个入口和七个引用组成。核对双清单、包内相对链接、逐文件内容和同环境重复构建。测试还需要仓库自带的 0.4.24 通用 ZIP 作回退样本。

在新对话先确认实际读取来源，再分别试普通开场、手动激活、工具后续聊和严格 JSON。看到角色名只能验证一次输出。详见[验收记录](tests/voice/fixed/REPORT.md)、[盲评协议](tests/voice/fixed/README.md)与[更新日志](CHANGELOG.md)。
