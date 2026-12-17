---
name: memory-playbook
description: >-
  为 AI 编程助手搭建或升级项目记忆库：在项目根目录建 .obsidian-vault/ 双向链接
  markdown 知识库，让 AI 跨会话复用项目上下文并管理进度。用于初始化项目知识库、
  把既有 docs 提炼成 vault、升级旧版 vault 落地、检查知识库是否合规，或回收各
  项目对这套规范做的本地化改进；也用于给同一仓库的多对话并行任务接上任务登记、
  认领租约、修订号与文档/关闭门禁。
---

# Memory Playbook · AI 项目记忆库规范

一套给 AI 编程助手用的「项目长期记忆」规范：把项目知识拆成 20–30 个小 markdown 文件，用 `[[双向链接]]` 织成网络，AI 每次只读 2–3 个相关文件就能进入上下文，任务结束再写回。

以文档为主，不依赖 Obsidian 应用；另附两个只依赖 Python 3 标准库的参考脚本：`scripts/project_state.py`（§8.4 多对话任务状态总控）与 `scripts/sync_control_board.py`（§8.7 总控生成，可选）。任何能读写文件与执行命令的 AI 助手都能用。

## 何时用

- 用户要「给这个项目建 AI 记忆库 / 初始化 obsidian vault / 让 AI 记住这个项目」。
- 项目每次新对话都要重复交代背景、进度、约定，想一劳永逸。
- 已有 `.obsidian-vault/` 但缺 Git 约定、缺进度总控、或日志没有验证结果与遗留项。
- 用户说「多个对话同时改这个仓库 / 互相覆盖 / 重复开工 / 做完了状态没变」：按 guide §8.4 与 `references/project-state.md` 接 `project_state.py`。
- 用户说「总控总是忘记更新 / 总控和任务状态对不上」：按 guide §8.7 接生成视图与提交/CI 门禁。
- 用户说「看总控 / 输出项目状态 / 有哪些任务在进行」：按 guide §8.6 / `references/project-state-output-format.md` 六段结构输出，进行中/阻塞/待处理任务的 `phases` 必须全量。
- 用户要把各项目对这套规范的改进收回来统一迭代（配合 `回收提示词.md`）。

## 怎么用（按顺序执行）

1. **诊断**：读 `memory-playbook-guide.md` §一（项目类型、技术栈、文档现状、命令、Git 现状、是否多对话/跨机）。
2. **选场景**：全新项目走 §四，已有项目改造走 §五；模板一律从 §三 抄，不要自创结构。
3. **配入口**：按 §六 写根目录指令文件（`AGENTS.md` / `CLAUDE.md` / `README.md`），顶部放「读入口 + 写日志」双向发现语。
4. **定 Git**：按 §7.1 二选一（vault 正文入库 / 整体不入库），写进 `.gitignore` 与首条 ADR，不臆造默认。
5. **按需加总控**：多对话/跨机才建 `00-总控.md` + `交接文档.md`（§八）；需求未定加 `问题台账.md`；多对话并发写同一仓库时按 §8.4 接 `scripts/project_state.py`（见下节）；有机器任务源时按 §8.7 接生成块与提交/CI 门禁（复制 `scripts/sync_control_board.py` 与 `templates/`，事实源用 `project_state.py publish` 快照）。
6. **收尾自检**：逐条过 §九 实施检查清单，`{{占位符}}` 必须全部替换，`[[链接]]` 必须指向真实且唯一的文件。

## 多对话任务总控（同一仓库多对话并行时推荐）

**什么时候用**：同一台机器、同一个仓库里，多个 AI 对话或多个 linked worktree 并行改代码/文档，出现互相覆盖、重复开工、状态滞后时。只覆盖本机同一仓库；**不同 clone / 不同机器不共享**，跨机需要另外的共享存储。

**如何初始化**：

1. 把 `scripts/project_state.py` 复制到项目 `scripts/`；已有旧脚本时保留注册表数据、替换实现，不并存两份（迁移见 `references/project-state.md` §11）。
2. 可选：在仓库根写 `.project-state.json`：`schema` / `schema_version` / `task_id_pattern` / `deployment_envs` / `components`。历史项目用 `schema` 配置兼容旧数据。
3. 运行 `python3 scripts/project_state.py init`，再运行 `validate`。
4. 把 `templates/AGENTS.project-state.md` 贴进 `AGENTS.md`（协议 + 任务收尾第 5 步 + 优先阅读条目）。
5. 可选：按 guide §三 建 `.obsidian-vault/00-总控.md`，再按 §8.7 接生成块（事实源用 `publish` 快照）；提交前跑 validate 用 `templates/pre-commit-project-state`。

**日常怎么用**：`show`（全量）→ `claim` → `record`（带 token + expected-task-revision）→ 改过的文档进 `document_sync` → `validate` → `publish`。命令、字段、冲突处理见 `references/project-state.md` §6–§8。

**注意事项**：

- 权威注册表在 Git common-dir，含认领 token，不提交、不外发；需要分享看 `publish` 快照（`.project-state/project_status.json`，claims 已清空）。
- `claim` 有租约；`record` 必须带当前 token、actor、worktree 与修订号；报冲突先 `show` 读最新再合并，不覆盖。
- 关闭门禁：必需文档不能 `pending`、`acceptance` 必须 `passed/not_applicable`、`phases` 必须全 `done/not_applicable`。
- 规则 A/B：`acceptance=passed` 必须同时 `state=closed`；`state=planned` 不得有 done/in_progress 阶段。
- `init` 不覆盖已有数据；迁移时不要重跑 init。给用户输出总控按 `references/project-state-output-format.md` 六段结构。

## 文件清单

| 文件 | 用途 |
|------|------|
| `memory-playbook-guide.md` | 完整规范（千余行），AI 的执行依据，按需加载不整篇背 |
| `scripts/project_state.py` | §8.4 参考实现：`init` / `validate` / `show` / `add` / `claim` / `record` / `release` / `publish` |
| `scripts/sync_control_board.py` | §8.7 参考实现：`--init` / `--apply` / `--check`；默认读 `project_state` 快照 |
| `references/project-state.md` | §8.4 协议、schema、命令、校验、接入与迁移完整说明 |
| `references/project-state-output-format.md` | §8.6 总控输出格式规范（六段结构、图标、自检） |
| `templates/AGENTS.project-state.md` | 指令文件片段：协议 + 任务收尾第 5 步 + 优先阅读 |
| `templates/pre-commit`、`templates/pre-commit-project-state`、`templates/control-board-ci.yml` | §8.7 / §8.4 提交钩子与 CI 模板 |
| `使用指南.md` | 给人看的 70 余行上手说明；需要向用户解释时用它，不要把长规范转述给用户 |
| `回收提示词.md` | 跨机器只读回收各项目本地化改进的提示词 |
| `CHANGELOG.md` | 版本变更；升级老项目时逐条对照，⚠ 标记的先问用户 |
| `memory-playbook-guide-v1.md` | v1 存档，只读留底 |
| `scripts/build-skill.sh` | 生成 `skill/` 与 `skill.zip` 的构建脚本（改了上面任一份文档后跑它） |

## 硬约束

- **三分法**：区分「已确认事实 / 建议 / 待确认」，不把推测写成已确认；外部 CLI、环境、接口形态没核实时标"待确认"。
- **缺项即停止**：关键前提缺失或互相矛盾时停下来问，不靠"通常情况"补齐（见 guide §六）。
- **收尾闭环**：每次任务结束必须更新 `90-日志/变更日志.md`（日期 + 摘要 + 验证结果 + 遗留项），没有变更也要如实写"无变更"及核查过程。
- **状态分层**：不写笼统的"完成"，写清实际到了「已编码 / 已测试 / 已合并 / 已部署 / 已验收」哪一层。
- **总控输出**：先汇总后明细，进行中/阻塞/待处理在前，`phases` 全量列出，未知字段标 `?`，不贴原始 JSON（guide §8.6 / `references/project-state-output-format.md`）。
- **总控单一事实源**：有机器可读任务状态时，总控任务区由脚本渲染（guide §8.7），删除同义手工表；适用项目必须接生成块并用钩子 + CI 做门禁，不接需在变更日志说明理由。多对话并发写同一仓库时按 §8.4 用 `project_state.py`，事实源用 `publish` 快照。
- **只读边界**：回收他人项目时全程只读，不改被调研项目的任何文件。
- **不碰源文档**：不删除、不改写 `docs/` 与用户附件；不把大段代码、完整 DDL、请求响应正文、密钥复制进 vault。

## 不做什么

- 不在用户项目里安装 Obsidian、插件或后台脚本。
- 不把千余行规范整篇塞进上下文；按 §一 → §四/§五 → §三 → §九 的顺序只取需要的部分。
- 不为凑行数填充内容；信息不足就保持简短并标"待确认"。
