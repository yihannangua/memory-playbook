# 变更日志

给已经用过旧版 skill 的项目对照升级用。倒序排列，最新在前。

升级约定：**新增可直接补；变更先看 diff；⚠ 标记的需人工确认后再改，尤其是影响已有历史记录的改动。**

## 2.4.0 — 2026-12-17

### 新增

- **§8.4 多对话项目状态总控上游化**：随包发行零依赖参考实现 `scripts/project_state.py`（`init` / `validate` / `show` / `add` / `claim` / `record` / `release` / `publish`）与 `tests/test_project_state.py`（21 项）。权威状态存 Git common-dir（linked worktree 共享、不同 clone 不共享）；`flock` + 原子替换；任务登记、认领租约与 token、修订号乐观锁、`document_sync` 文档 SHA-256 基线、`phases`、`code_context` 实际 git 状态核对、关闭门禁、规则 A/B 一并落地。
- **规则 A/B**：`acceptance=passed` 但任务未 `closed`、`state=planned` 但已有 `done/in_progress` 阶段，均在校验与写入时拒绝。
- **去项目化配置**：`.project-state.json` 可配 `schema` / `schema_version` / `task_id_pattern` / `deployment_envs` / `components`，默认 schema 为通用名 `project_status_v1`；不再在脚本里写死项目 schema、部署环境、组件或任务 ID 正则。
- **发布快照**：`publish` 导出 `.project-state/project_status.json`（`claims` 清空、不含 token），供 §8.7 生成视图与 CI 读取。
- **新增 reference**：`references/project-state.md`（协议、schema、命令、校验、接入、迁移）与 `references/project-state-output-format.md`（六段输出规范、图标、自检）。
- **新增模板**：`templates/AGENTS.project-state.md`（协议 + 任务收尾第 5 步 + 优先阅读条目）与 `templates/pre-commit-project-state`（可选：提交前 `validate`）。
- **legacy schema 迁移回归**：`test_legacy_schema_migration_preserves_registry` 用旧 schema 名 + 配置映射读取既有数据，验证 `validate/show/claim/record` 后历史字段与修订仍在。

### 变更

- ⚠ **§8.4 状态词表与字段/命令升级**：新增 `pending_sync` / `superseded`，保留旧 `not_applicable` 兼容；参考实现的字段为 `id` / `affected_docs` / `code_context` / facts 等，文档同步改为 `record --data '{"document_sync": [...]}'`，不再有独立的 `document_sync` / `close` / `not_applicable` 子命令。按旧版 guide 草案自建过脚本的项目，升级前先备份注册表、按 `references/project-state.md` §11 做字段/命令映射，不要把两份实现并存。
- `record` 字段白名单加入 `phases`（整体替换）；`code_context` 写入时若提供必须与实际 `branch/head/worktree/dirty_paths` 一致。
- §8.4 说明改写为「摘要 + 指向 `references/project-state.md`」；完整协议迁移到 reference；§8.6 输出规范迁移到 `references/project-state-output-format.md`，固定结构从五段改为六段（汇总新增阻塞分类，进行中/阻塞/待处理在前）。
- `scripts/sync_control_board.py` 默认事实源优先读 `.project-state/project_status.json`（找不到回退 `.project-state/tasks.json`）；支持 `acceptance` fact 对象与 `pending_sync` / `superseded` 状态；测试从 9 项增至 11 项。
- §8.7.11、§九 检查清单、`SKILL.md`、`README.md`、`使用指南.md` 同步：列出新增脚本/reference/模板与接入步骤；`00-总控.md` 模板状态列扩展。
- `scripts/build-skill.sh` 打包范围扩展为 4 份文档 + `references/` 2 篇 + `scripts/` 2 个 + `templates/` 4 个。
- `templates/control-board-ci.yml` 注释说明改用 `publish` 快照作为 CI 事实源。

## 2.3.0 — 2026-12-10

### 新增

- 接入方式表新增 **DeepSeek Harness (DSH)**：DSH 会自动加载项目根到工作目录的 `AGENTS.md`（与 `CLAUDE.md` 兼容），从 Codex 等工具切过来读同一份 `AGENTS.md` 即可继承 vault，不需要迁移格式。
- **§8.7 总控防漂移**：新增「单一事实源（L1）+ 生成视图（L2）+ 提交/CI 门禁（L3）」整改方案 —— `PROJECT-STATE` 标记块、`--apply` / `--check` 脚本契约、缺标记失败关闭、四个真实坑与两次必做演练；适用于「总控长期不更新」类项目。
- **§8.7.11 参考实现**：随包发行 `scripts/sync_control_board.py`（`--init` / `--apply` / `--check`，零依赖）与 9 项测试（渲染、幂等、漂移、缺标记、标记残缺、重复标记、init、非法事实源、CRLF 保留）。
- **提交/CI 模板**：`templates/pre-commit`（放 `.githooks/` + `core.hooksPath`，含 vault 不入库时的跳过处理）与 `templates/control-board-ci.yml`。

### 变更

- README 与仓库简介改为更直白的表述（先说痛点与收益，再讲实现）；「它解决什么」补充对话越聊越飘、换 agent 断档、开发跑偏三类问题。
- §8.4.7 改为「`project_state.py` 是唯一事实源，总控任务区由脚本生成」，去掉「摘要 + 机器状态两者都要做」的手工双写表述。
- `00-总控.md` 模板为任务表加「二选一、不得并存」约束并指向 §8.7.3 生成块；`00-使用与更新指南.md` 收尾流程第 7 条、§九 检查清单、`SKILL.md` 触发条件与硬约束同步。
- `scripts/build-skill.sh` 打包范围从 4 份文档扩展为 4 份文档 + 参考脚本 + 2 个模板，`skill/` 内开始出现 `scripts/` 与 `templates/` 子目录。
- SKILL/README 的「纯文档型技能 / 纯文档规范」表述改为「以文档为主，另附可选参考脚本」，与实际内容一致。

## 2.2.0 — 2026-12-07

### 变更

- ⚠ **项目更名**：`obsidian-vault-skill` → **`memory-playbook`**。仓库、技能名（`SKILL.md` 的 `name`）、README/使用指南/规范的标题与触发语全部同步；原仓库地址由 GitHub 自动重定向。
- 规范文件改名：`obsidian-vault-guide.md` → `memory-playbook-guide.md`；`obsidian-vault-guide-v1.md` → `memory-playbook-guide-v1.md`。
- 技能触发词由 `obsidian-vault` 改为 `memory-playbook`；`.obsidian-vault/` **目录名不变**（它指的是产出的知识库目录，与项目品牌无关）。

## 2.1.0 — 2026-12-07

### 新增

- **§8.6 总控查询输出格式规范**：五段结构（头部 → 汇总 → 进行中 → 待处理 → 已完成）、`phases` 存在即全量列出、未知字段标 `?`、禁止只给"状态 + 标题"、输出后强制自检三类问题。适用于有任务登记工具的项目。
- **§六 缺项即停止**：5 条停止条件 + 回报格式（缺什么 → 为什么必须知道 → 有哪些选项 → 各自后果）。
- **§8.5 发布证据链字段**：8 个字段（version/tag、commit、时间、target、evidence、verified_by、rollback、status）+ 发布前五项确认。
- **根目录 `SKILL.md`**：skill 入口（name/description + 执行顺序 + 硬约束），AI 可据此自动识别本技能。
- **`scripts/build-skill.sh`**：从根目录源文件生成 `skill/` 与 `skill.zip`，含 sha256 一致性校验、UTF-8 文件名校验、垃圾条目断言。
- **`README.md`、`LICENSE`（MIT）、`CHANGELOG.md`**。

### 变更

- ⚠ **任务状态词表**：`pending / in_progress / blocked / closed / not_applicable` → `closed / in_progress / awaiting_confirmation / planned / blocked`；旧 `pending` 视同 `planned`；`not_applicable` 保留为收尾状态，输出时单列「➖ 不适用」。**升级时需人工确认，因为会改变已有任务记录的含义。**
- `00-总控.md` 模板：状态列改为带图标五态；「固定动作」新增第 4 条（汇报按 §8.6 五段结构）。
- §8.4.3 `state` 字段定义与 §8.4.7 交叉引用同步；§三 约束新增「缺项即停止」条目；§九 检查清单新增 2 项。
- 文件分工表、SKILL.md 触发词与硬约束同步更新。

### 修复

- 回收汇总报告（现位于本地私有目录 `_内部资料/调研回收报告.md`）决议 #3 与实际不符（原写"是否覆盖正式 guide ⏳ 待定"，实际 v2 早已替换并归档 v1）；产出文件名改正。
- §二「10 条统一规范」改为逐条落地核对表：原称已全部回收，实查有 2 条未落地（"缺项即停止""脑图 Tab 层级输出规约"），本轮补齐前者、后者标为项目私有。

### 移除 / 不外化

- 原始回收报告（5 份，含真实主机路径、部署路径、内部端口、业务待办）移出公开仓库，改放本地私有目录 `_内部资料/回收/`，并在 `.gitignore` 排除。
- 「脑图 Tab 层级输出规约」与「四联核验」明确标为项目私有，不进入通用模板；其「发布证据链」已通用化为 §8.5。
- §8.6 示例中的内部任务编号与阶段名改为占位（`TASK-A-001`、`TASK-B-001` 等）；
- 各项目名称改为「项目 A–E」匿名写法；原始回收报告与回收汇总报告（`调研回收报告.md`）一并移出公开仓库，改放本地私有目录 `_内部资料/`，并在 `.gitignore` 排除。

## 2.0.0 — 2026-11-30

首个基于 5 个实战项目回收的合并版（公开文本中匿名记为项目 A–E）。

- 新增 **§七 Git 版本管理要求**：vault 是否入库两种策略（A 正文入库 / B 本地记忆，不给默认）、分支模型、提交规范、身份、安全、回滚纪律、核验依据。
- 新增 **§八 进度总控**：`00-总控.md`（对齐页）+ `当前状态.md`（事实页）+ `交接文档.md`（快照）、状态分层纪律、可选机器可读状态协议（claim/token/修订号）。
- 变更日志升级为四要素：日期 + 摘要 + 验证结果 + 遗留项。
- 新增模板：`00-总控.md`、`交接文档.md`、`问题台账.md`、`知识库地图.md`。
- 新增范围控制、防臆造三分法、链接校验、源文档不变性核对。
- 文件规范补充 `status` / `version` 字段。
