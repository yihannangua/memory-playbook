# Memory Playbook · 给 AI 编程助手一个项目记忆库

> **一句话**：让 AI 记住你的项目——每次新对话，不用再从头讲一遍。

每次开新对话，AI 都不记得这个项目干到哪、为什么这么设计、踩过哪些坑，你得重新交代一遍。这个仓库把"重讲"变成一次性投入：在项目根目录建一个 `.obsidian-vault/` 笔记库，把项目知识拆成 20–30 个小 markdown 文件，用 `[[双向链接]]` 连成网。AI 每次任务只读相关的 2–3 篇就能接上上下文，干完活再把结果写回去。

以文档为主，另附两个零依赖的 Python 脚本（可选）：不装 Obsidian，不装插件。任何能读写文件的 AI 助手都能用——Claude Code / Codex / Cursor / Copilot / Windsurf / Aider / 通用 agent。

记忆是项目里的普通 Markdown 文件，不属于任何一家工具：今天用 Codex，明天换 DSH 或 Claude Code，读的都是同一份 vault。

## 它解决什么

| 你会遇到的问题 | 这套规范怎么解 |
| --- | --- |
| 每次新会话都要交代背景、架构、进度、坑 | AI 先读 vault，2–3 篇就够 |
| 对话越聊越长，AI 越答越飘，早先的约定说忘就忘 | 项目知识不堆在对话里；开个新对话，从 vault 重建上下文 |
| 换 agent 就断档：Codex 里聊透的，DSH / Claude Code 接不上 | 记忆是纯 Markdown + 统一 `AGENTS.md` 入口，换谁读都是同一份 |
| 开发跑偏，越改离目标越远 | 开工先定范围（做什么 / 明确不做什么），取舍写进 `40-决策记录/`，偏离时按记录拉回 |
| 文档一大坨，AI 定位不到重点 | 拆成小文件 + 入口路由，按需加载 |
| 说"做完了"，但说不清到哪一步 | 状态分层：已编码 / 已测试 / 已合并 / 已部署 / 已验收 |
| 多个对话在同一仓库并行，互相覆盖、重复开工、做完了状态没变 | 任务登记 + 认领租约 + 修订号乐观锁 + 文档基线/阶段/关闭门禁（`project_state.py`，§8.4） |
| 总控写着更新了，其实早就过期 | 任务状态只存一份，总控任务区由脚本生成；提交钩子 + CI 门禁拦住未更新（guide §8.7） |
| 换电脑、隔几天回来就接不上 | `00-总控.md` + 交接文档，跨机器续上 |

## 建完长什么样

```
你的项目/
├── AGENTS.md                  # 入口：告诉 AI 先读 vault
└── .obsidian-vault/
    ├── 00-入口.md             # 项目一句话 + 按任务导航
    ├── 00-总控.md             # 多对话 / 跨机时的任务总控（可选）
    ├── 10-规划/               # 当前状态、路线图、交接文档
    ├── 20-架构/               # 架构概览与关键模块
    ├── 40-决策记录/           # 为什么这么定
    └── 90-日志/变更日志.md    # 每次任务做了什么、验证了什么
```

目录会按项目类型裁剪，完整模板见 [memory-playbook-guide.md](memory-playbook-guide.md) §二。

## 30 秒上手

把本仓库放到任意位置，然后在你自己的项目里对 AI 说：

> 用 `/path/to/这个仓库` 的 memory-playbook skill 初始化本项目。

它会按 [memory-playbook-guide.md](memory-playbook-guide.md) 建 `.obsidian-vault/`、写入口文件、配 Git 约定、跑检查清单。给人看的说明在 [使用指南.md](使用指南.md)。

## 文件

| 文件 | 用途 |
|------|------|
| [SKILL.md](SKILL.md) | 技能入口：触发条件、执行顺序、硬约束 |
| [memory-playbook-guide.md](memory-playbook-guide.md) | 完整规范（千余行），AI 的执行依据 |
| [使用指南.md](使用指南.md) | 给人看的 5 步上手 |
| [CHANGELOG.md](CHANGELOG.md) | 版本变更，老项目据此判断要不要升级 |
| [回收提示词.md](回收提示词.md) | 跨机器回收各项目本地化改进的提示词 |
| `scripts/project_state.py` | 可选：多对话任务状态总控（`init` / `validate` / `show` / `add` / `claim` / `record` / `release` / `publish`，guide §8.4） |
| `scripts/sync_control_board.py` | 可选：让 `00-总控.md` 任务区由事实源生成（`--init` / `--apply` / `--check`，guide §8.7） |
| `references/project-state.md`、`references/project-state-output-format.md` | §8.4 协议完整说明与 §8.6 总控输出规范 |
| `templates/` | 可选：AGENTS 协议片段、提交钩子与 CI 模板，配合上面的脚本使用 |
| [memory-playbook-guide-v1.md](memory-playbook-guide-v1.md) | v1 存档，仅追溯 |
| `scripts/build-skill.sh` | 生成 `skill/` 与 `skill.zip`（改了源文件就跑） |

## 已经用过旧版的项目怎么升级

本仓库只提供规范，**项目里的 `.obsidian-vault/` 不在本仓库内**，所以 `git pull` 不会动你的数据。

1. `git pull`（或下载 Release 里的 `skill.zip`）；
2. 在你的项目里对 AI 说：「用最新版 memory-playbook skill 检查并升级本项目 `.obsidian-vault/`」；
3. AI 对照 [CHANGELOG.md](CHANGELOG.md) 逐条补齐：缺的文件新建、旧模板段落更新、**已本地改过的内容只报冲突不覆盖**；
4. 升级后跑 guide §九 检查清单，在 `90-日志/变更日志.md` 记录（含验证结果与遗留项）。

版本间有**不兼容变更**时会在 CHANGELOG 里标 ⚠，例如 2.0 → 2.1 的任务状态词表 `pending → planned`，需要人工确认后再改历史记录。

## 隐私说明

本仓库只放**通用规范**。各真实项目的名称、原始回收报告与回收汇总（含真实主机路径、部署路径、内部端口、业务待办）都不在公开仓库内，统一存放在本地私有目录 `_内部资料/`，已在 `.gitignore` 中排除。公开文本中需要举例时统一写作「项目 A–E」。

## 许可证

[MIT](LICENSE)
