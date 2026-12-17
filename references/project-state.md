# 多对话任务状态总控：协议、Schema 与参考实现

> 对应 `memory-playbook-guide.md` §8.4，参考实现 `scripts/project_state.py`。
> 适用场景：同一台机器、同一个仓库里，多个 AI 对话/多个 linked worktree 并行改代码和文档。
> 不适用：需要跨机器/跨 clone 共享任务状态；那种场景需要外部共享存储，本协议不提供。

## 1. 一句话协议

**开工先 `show`，动手先 `claim`，更新带 `token` + `expected-task-revision`，收尾按门禁 `record` 关闭。**

权威状态只有一份，放在本机 Git common-dir；`00-总控.md` 的任务区只是它的生成视图。

## 2. 为什么需要它

Markdown 没有锁，多个对话同时改同一份总控时后写覆盖先写；`record` 的修订号比较把「悄悄覆盖」变成「明确报冲突」，`claim` 的租约把「互相不知道对方在做什么」变成「可见的占用」。

协议解决的是并发写入与状态滞后，不替代：

- 源文档自身的审查与验收；
- 发布/部署权限与门禁；
- 跨机器同步（本协议只覆盖本机）。

## 3. 存储、锁与范围

| 项 | 位置/行为 |
|---|---|
| 权威状态 | `<git-common-dir>/project-state-coordinator/project_status.json` |
| 互斥锁 | 同目录 `state.lock`，`flock` 串行；写入用临时文件 + 原子替换 |
| 发布快照 | `<repo>/.project-state/project_status.json`，不含任何认领 token |
| 覆盖范围 | 同一仓库的 linked worktree / 多对话共享；**不同 clone 不共享** |

常见位置：

- 普通仓库：`.git/project-state-coordinator/project_status.json`；
- linked worktree：主仓库 `.git` 下的同一份文件（由 `git rev-parse --git-common-dir` 决定）。

权威状态含认领 token，只留在本机，不要提交、不要发群。需要给别人看时用 `publish` 生成快照。

## 4. 配置文件

可选，位置 `<repo>/.project-state.json`；也可用全局 `--config PATH` 指定。CLI 参数优先于配置文件。默认值：

```json
{
  "schema": "project_status_v1",
  "schema_version": 1,
  "task_id_pattern": "^[A-Z][A-Z0-9-]{2,47}$",
  "deployment_envs": null,
  "components": null
}
```

| 配置项 | 说明 |
|---|---|
| `schema` | 注册表 schema 名称。历史项目可配成已有名称（如某项目的旧 schema），脚本不改写数据 |
| `schema_version` | 正整数，必须与注册表一致 |
| `task_id_pattern` | 任务 ID 正则，默认 `^[A-Z][A-Z0-9-]{2,47}$` |
| `deployment_envs` | `null` = 自由环境名；数组 = 只允许列出的部署环境 |
| `components` | `null` = 自由组件名；数组 = 只允许列出的组件 |

配置只能包含上表字段，未知字段会报错。`deployment_envs` / `components` 为空数组表示该维度没有任何合法 key；通常保持 `null` 更通用。

> 这些项就是原参考实现里项目专属硬编码的通用化出口：换项目只改配置，不改脚本源码。

## 5. 任务 Schema

注册表：

```json
{
  "schema": "project_status_v1",
  "schema_version": 1,
  "revision": 0,
  "updated_at_utc": "2026-01-01T00:00:00Z",
  "tasks": [],
  "claims": {},
  "audit": []
}
```

- `revision` 是非负整数，每次成功的写操作 +1。
- 时间字段一律 UTC ISO-8601，脚本写入形如 `2026-01-01T00:00:00Z`。
- `audit` 是操作审计数组；`claims` 是任务 ID → 认领租约，**只出现在权威状态，不进入发布快照**。

任务主要字段：

```text
id, title, phase, scope, state, revision, blocker, next_step,
affected_docs[], code_context{branch, head, worktree, dirty_paths},
implementation, tests, merge, deployments{}, runtime, acceptance,
evidence[], phases[], history[]
```

### 5.1 枚举

任务 `state`：

`planned | in_progress | blocked | awaiting_confirmation | pending_sync | closed | superseded`

另兼容旧版 memory-playbook 的收尾状态 `not_applicable`；新任务建议用 `closed`（正常完成）或 `superseded`（被替代/取消）。

事实状态（`implementation`、`tests`、`merge`、`runtime`、`acceptance` 及 deployments 内每个 fact）：

`unknown | planned | in_progress | passed | failed | blocked | not_applicable | stale`

阶段状态（`phases[].state`）：

`pending | in_progress | done | blocked | not_applicable`

文档同步状态（`affected_docs[].sync_state`）：

`pending | updated | not_applicable`

### 5.2 事实对象

`implementation` / `tests` / `merge` / `runtime` / `acceptance`，以及 deployments 的叶子，都是事实对象：

```json
{
  "status": "passed",
  "evidence": ["路径或证据说明"],
  "observed_at_utc": "2026-01-01T00:00:00Z",
  "note": ""
}
```

- `status=passed` 或 `failed` 时，`evidence` 必须非空，`observed_at_utc` 必须是合法 UTC；
- 其他状态可以暂时没有 `evidence` / `observed_at_utc`；
- `record` 写 fact 时，字符串简写（如 `"tests": "passed"`）会规范化为对象，但 `passed/failed` 仍必须带证据与时间。

`deployments` 默认是「环境 → 组件 → fact」：

```json
{
  "staging": {
    "api": {
      "status": "passed",
      "evidence": ["部署日志"],
      "observed_at_utc": "2026-01-01T00:00:00Z"
    }
  }
}
```

也接受「环境 → fact」的直接写法。环境名/组件名受 §4 配置约束；未配置时是自由 key。

### 5.3 文档基线

每个 `affected_docs` 条目：

```json
{
  "path": "docs/design.md",
  "required": true,
  "sync_state": "pending",
  "baseline_sha256": "<add 时文件的 64 位 SHA-256>",
  "sha256": "<add 时/最近一次 updated 的 64 位 SHA-256>",
  "reason": ""
}
```

- `add` 时自动计算并记录 SHA-256，初始 `sync_state=pending`；
- `record` 的 `document_sync` 可以把它改成 `updated` 或 `not_applicable`；
- `updated` 要求当前文件 SHA 与已记录基线**不同**（不能谎称已更新），并写入新的 `sha256`；
- `not_applicable` 必须写非空 `reason`；
- 路径必须是仓库内相对路径：拒绝绝对路径、`..` 和任何符号链接路径，文档必须真实落在仓库内。

### 5.4 阶段

```json
[
  {"name": "设计", "state": "done"},
  {"name": "实现", "state": "in_progress", "note": "可选"},
  {"name": "验收", "state": "pending"}
]
```

- `name` 非空且同一任务内不重复；
- `record` 时整体替换；
- 关闭时不允许留下 `pending / in_progress / blocked`。

## 6. CLI

所有命令都输出 JSON；成功时带 `"ok": true`。全局选项可放在子命令前后：

```text
--repo PATH      仓库/工作树路径（默认 cwd）
--config PATH    配置文件路径（默认 <repo>/.project-state.json）
--actor NAME     操作者；也可用环境变量 PROJECT_STATE_ACTOR
```

```bash
python3 scripts/project_state.py init
python3 scripts/project_state.py validate
python3 scripts/project_state.py show [--task-id ID]
python3 scripts/project_state.py add --data <JSON> --actor A
python3 scripts/project_state.py claim --task-id ID --expected-task-revision K \
  [--ttl-minutes N] --actor A
python3 scripts/project_state.py record --task-id ID --token T \
  --expected-task-revision K --data <JSON> --actor A
python3 scripts/project_state.py release --task-id ID --token T --actor A
python3 scripts/project_state.py publish
```

### 6.1 命令语义

| 命令 | 关键行为 |
|---|---|
| `init` | 创建空注册表（revision 0）。**已有注册表时拒绝覆盖并退出 1** |
| `validate` | 校验注册表 schema 与全部约束；通过退出 0，失败退出 1 并列出所有错误 |
| `show` | 全量输出权威状态 JSON（含活跃认领 token，仅限本机查看）；`--task-id` 只输出该任务对象 |
| `add` | 登记任务；必填 `id/title/phase/scope/next_step/affected_docs`；自动补齐其余字段、code_context 与文档 SHA |
| `claim` | 认领任务；必须给 `expected-task-revision`；TTL 默认 30 分钟，范围 1–1440；返回 `token` 与任务修订号 |
| `record` | 更新任务；必须带 token、actor、worktree、expected revision；成功时任务修订号 +1，租约顺延 30 分钟 |
| `release` | 释放认领；token 与 actor 必须匹配 |
| `publish` | 校验后导出快照到 `.project-state/project_status.json`，`claims` 置空、不含 token |

约定：

- `claim` / `release` 不增加任务 `revision`，但会改变注册表 `revision`；
- `record` 增加任务 `revision`，并增加注册表 `revision`；
- 进入终态（`closed` / `superseded` / `not_applicable`）的 `record` 会自动释放认领，终端任务不可再次 `claim` / `record`；
- 所有写命令在写入前按 `validate` 的同一套规则校验整份注册表，校验失败则不落盘；
- `claim` 会拒绝任何未过期租约（包括同一 actor 的重复 claim）；过期租约可接管，旧 token 随即失效；
- `record` 校验 token、actor、worktree、修订号与租约有效期；其中 worktree 必须与认领时一致；
- `code_context` 在 `add` 时若未提供会自动从当前 git 状态填充；若提供则必须与当前 `branch/head/worktree/dirty_paths` 完全一致，否则拒绝；`record` 同理（不提供则保持不变）；
- `record --data` 字段白名单：`state/blocker/next_step/implementation/tests/merge/deployments/runtime/acceptance/evidence/document_sync/code_context/phases`；其他字段（含 `id/title/phase/revision/affected_docs`）拒绝；
- `--data` 接受 JSON 字符串、`@文件` 或 `-`（stdin）。

### 6.2 `document_sync` 写法

推荐数组形式：

```json
{
  "document_sync": [
    {"path": "docs/design.md", "sync_state": "updated"},
    {"path": "docs/old.md", "sync_state": "not_applicable", "reason": "只读归档，不改"}
  ]
}
```

也接受映射形式：

```json
{
  "document_sync": {
    "docs/design.md": "updated",
    "docs/old.md": {"sync_state": "not_applicable", "reason": "只读归档，不改"}
  }
}
```

只能更新该任务 `affected_docs` 中已有的路径；`not_applicable` 无 `reason` 会被拒绝。

### 6.3 `add` 示例

```json
{
  "id": "TASK-A-001",
  "title": "示例任务",
  "phase": "阶段一",
  "scope": "做什么、不做什么",
  "state": "in_progress",
  "next_step": "下一步可执行动作",
  "affected_docs": [
    {"path": "docs/design.md", "required": true},
    "docs/notes.md"
  ],
  "phases": [
    {"name": "设计", "state": "done"},
    {"name": "实现", "state": "in_progress"}
  ]
}
```

`state` 缺省为 `planned`。如果写了 `done/in_progress` 阶段却仍是 `planned`，规则 B 会拒绝；所以要给 `state: "in_progress"`。

## 7. 完整校验规则

### 7.1 Schema 层

- `schema`、`schema_version` 与配置一致；`revision` 为非负整数；`updated_at_utc` 合法 UTC；
- 任务 `id` 合法且不重复；`state` 合法；`revision ≥ 1`；`title/phase/scope/next_step` 非空字符串；`blocker` 是字符串；
- `code_context.head` 是 40–64 位 hex；`worktree` 非空；`dirty_paths` 是字符串数组；`branch` 非空；
- `affected_docs` 非空；每项 `path` 不重复且路径安全；`required` 为 bool；`sync_state` 合法；`not_applicable` 有 `reason`；`updated` 带 64 位 sha；
- 每个 fact 的 `status` 合法；`passed/failed` 有非空 `evidence` 与合法 `observed_at_utc`；
- `phases` 见 §5.4；`deployments` 的 key 受配置约束、叶子逐个按 fact 校验；
- `closed` 门禁：所有 `required` 文档不能是 `pending`；`acceptance.status` 必须是 `passed` 或 `not_applicable`；所有 `phases` 必须是 `done` 或 `not_applicable`；
- `claims` 必须指向存在的任务，且每项包含 `token/actor/worktree/claimed_at_utc/expires_at_utc`，`expires_at_utc` 晚于 `claimed_at_utc`；
- `history`、`audit`、`evidence` 是数组。

### 7.2 行为层

- `claim`：TTL 1–1440；actor 非空；必须有 expected revision；修订不符拒绝；终态拒绝；活跃租约拒绝；过期可接管；
- `record`：字段白名单之外拒绝；token/actor/worktree/revision/租约不一致拒绝；
- `document_sync`：只认 `affected_docs` 里的路径；`updated` 相对基线必须真的变化；`not_applicable` 必须有 `reason`；
- 路径安全：绝对路径、`..`、符号链接路径一律拒绝，且必须落在仓库内；
- `release`：token 与 actor 匹配；
- **规则 A**：`acceptance.status == "passed"` 且 `state != "closed"` → 报错；
- **规则 B**：`state == "planned"` 但存在 `done` / `in_progress` 阶段 → 报错。

规则 A/B 对 `validate`、`add`、`record` 都生效。要登记「验收通过」，通常在同一次 `record` 里同时把 `state` 设为 `closed`；只写验收通过、不关任务会被拒绝。

## 8. 日常流程

### 8.1 开工

```bash
python3 scripts/project_state.py show
# 看有没有同范围任务与活跃认领；有重叠先沟通/合并
python3 scripts/project_state.py claim \
  --task-id TASK-A-001 --expected-task-revision 3 --actor codex-session-1
```

记下返回的 `token`、`task_revision`、`expires_at_utc`。

### 8.2 推进

```bash
python3 scripts/project_state.py record \
  --task-id TASK-A-001 --token <T> --expected-task-revision 3 \
  --actor codex-session-1 \
  --data '{"phases":[{"name":"设计","state":"done"},{"name":"实现","state":"in_progress"}],"next_step":"补测试"}'
```

- 改了源文档：把路径放进 `document_sync`；
- 阶段变化：整体 `phases` 替换；
- 冲突：`修订冲突` / `token 无效` / `worktree 不匹配` 时先 `show` 读最新，再合并或停下来；
- 长时间任务：`record` 会自动续租，不需要手工刷新。

### 8.3 收尾

1. 改完文件后，在 `record` 里提交 `phases`（全 done/not_applicable）、`acceptance`（passed/not_applicable）、`document_sync`；
2. 同一次或最后一次 `record` 把 `state` 设为 `closed`；
3. 运行 `validate`，退出 0；
4. 运行 `publish`，让生成视图有最新快照；
5. 按你的总控流程更新 `00-总控.md` 的手写部分（「最近完成」等）；标记块由脚本生成，不手改。

### 8.4 并发冲突速查

| 报错 | 含义 | 处理 |
|---|---|---|
| 修订冲突 | 另一对话已 `record` 过 | `show` 看最新，基于新 revision 合并再写 |
| token 无效 | 租约被接管/已释放 | 重新 `claim`；不要复用旧 token |
| token 无效（过期） | 租约已过期 | 重新 `claim` |
| worktree 与认领不匹配 | 换了一个 worktree | 回认领时的工作树，或重新 `claim` |
| 任务已被 A 认领 | 活跃租约存在 | 等租约过期、请 A `release`、或先核对是否重复 |

## 9. 接入步骤（初始化）

1. **放脚本**：把本 skill 的 `scripts/project_state.py` 复制到项目 `scripts/project_state.py`（放哪里可自定，但保持单一副本）。
2. **可选配置**：需要历史 schema、专属 ID 规则、环境/组件白名单时，在仓库根建 `.project-state.json`。
3. **初始化权威状态**：

   ```bash
   python3 scripts/project_state.py init
   python3 scripts/project_state.py validate
   ```

   `init` 只在没有注册表时成功；已有数据不要重跑 `init`。
4. **接入口文件**：把 `templates/AGENTS.project-state.md` 的片段贴进项目 `AGENTS.md`（或等价指令文件），按其中「优先阅读」「本机跨对话任务状态协议」「任务收尾第 5 步」三处接入。
5. **建/接总控视图**：若项目还没有 `.obsidian-vault/00-总控.md`，先按 `memory-playbook-guide.md` §三 模板建立；再按 §8.7 放 `PROJECT-STATE` 标记块并删除手写任务表。`sync_control_board.py` 默认优先读 `.project-state/project_status.json`，找不到再回退 `.project-state/tasks.json`。
6. **接门禁（可选但推荐）**：
   - 把 `templates/pre-commit-project-state` 装进项目的 `.githooks/pre-commit`（它调用 `validate`）；
   - 总控生成视图的 `--apply` / `--check` 门禁另见 §8.7 与 `templates/pre-commit`；
   - 需要 CI 检查总控文字时，先 `publish` 并把 `.project-state/project_status.json` 纳入版本库；CI 读快照即可（权威注册表在 common-dir，CI 看不到它）。
7. **演练**：至少跑一次 `claim → record → validate`，再制造一次修订冲突或文档未同步，确认报错。没有失败路径的演练不算接好。

可选的提交钩子片段（只跑 validate；不修改文件）：

```bash
#!/usr/bin/env bash
set -euo pipefail
python3 scripts/project_state.py validate
```

这条钩子不替代 §8.7 的生成视图门禁；两者各自有效。绕过风险与 §8.7.5 相同：`--no-verify`、未安装钩子的工作副本、完全不提交的会话都不受约束。

## 10. 与生成视图、总控输出的关系

- `project_state.py` 是 **L1 单一事实源**；
- `publish` 产出的 `.project-state/project_status.json` 是可提交的快照（claims 已清空），供 `sync_control_board.py` 渲染 `00-总控.md` 的 `PROJECT-STATE` 标记块，也供 CI 读取；
- 面向用户汇报时不要贴 JSON，按 `references/project-state-output-format.md` 的六段结构输出；
- 不要把权威注册表手工复制到仓库里当第二份数据；不要把同一份任务表同时手写在总控中。

## 11. 迁移已有项目

目标：保留原注册表数据，切换到 skill 提供的通用脚本，且只有一份实现。

1. **备份**权威注册表文件（common-dir 下的 `project_status.json`）。
2. **先 validate，不改数据**：把项目内的旧脚本命名/调用切到新脚本（或直接用 skill 里的脚本），保留数据文件不动。
3. **schema 名用配置兼容**：如果旧注册表 `schema` 不是通用默认值，在 `.project-state.json` 写 `{"schema": "<旧名>"}` 后运行 `validate`。**不要把旧数据的 schema 字段手工改成默认值来凑**。
4. **环境/组件**：旧脚本如果写死了环境或组件枚举，在配置里用 `deployment_envs` / `components` 显式列出；不写就按自由 key 接受（更通用）。旧脚本写死的任务 ID 规则，用 `task_id_pattern` 配置。
5. **不要重新 `init`**。已有注册表时 `init` 会拒绝覆盖，这是预期行为。
6. **跑迁移回归**：`validate` 退出 0；`show` 抽查任务、阶段、历史；`claim → record → validate` 一次；再 `publish` 一次。
7. **删除第二份实现**：旧项目私有脚本如果只是新旧字段转换，保留成薄适配层；否则删除/改为调用唯一的新实现。**两份实现各自演进就是下一次漂移的源头**。项目调用点统一，不要有的对话用旧脚本、有的用新脚本。
8. **schema 版本策略**：`schema_version` 只在破坏性字段变化时升级；升级前保留旧注册表副本，明确迁移映射后再改配置/数据。脚本不自动重写 schema 版本。

仓库内 `tests/test_project_state.py` 的 `test_legacy_schema_migration_preserves_registry` 是迁移回归样例：它用历史 schema 名 + 配置映射读取既有数据，验证 `validate`、`show`、`claim`、`record` 后历史字段与审计记录仍在。

> 如果历史数据来自更早的 memory-playbook 草案（例如字段名是 `task_id` / `owner` / `document_sync`，而不是本文件的 `id` / `affected_docs`），需要先做一次有记录的字段映射；先把旧注册表备份，逐字段对照本文件 §5 再迁移。

## 12. 边界与已知限制

- **本机、单仓库**：linked worktree 共享，不同 clone / 不同机器不共享。
- **monorepo / 子模块**：一个 monorepo（单个 Git 仓库）内共享同一份注册表；git submodule 是独立 Git 仓库，**不与父仓库共享**。需要跨仓库/跨子模块统一登记时不要假设共享，应另行设计汇总层。
- **仓库至少要有一个提交**：`add` 会把 `HEAD` 自动写进 `code_context`；空仓库无法登记任务，请先创建首个提交。
- **终态不可重开**：`closed/superseded/not_applicable` 不能再次认领或 `record`；要补记录就新建任务并引用旧任务。
- **`validate` 不核对当前文件内容**：它检查 schema 与约束，不重新 hash 文档或核对 `code_context` 是否过期；这些核对发生在写操作。`code_context` 是否过期仍需开工时人工核对（与 guide 的总控查询自检配合）。
- **快照不是权威状态**：快照清空了 claims，不含 token；不要拿快照当锁使用。
- **`show` 含 token**：只在本机看；对外分享用 `publish`。
- **空的 `record --data '{}'`** 合法，会续租并让修订号 +1；它不是「无操作」。
- 失败写操作不改变文件；锁文件在 common-dir 中，不随提交走。

## 13. 测试与参考文件

| 文件 | 作用 |
|---|---|
| `scripts/project_state.py` | 参考实现（Python 3.9+ 标准库，无第三方依赖） |
| `tests/test_project_state.py` | 覆盖 init、worktree 共享、并发认领、过期接管、修订/actor/token、关闭门禁、规则 A/B、phases、路径安全、快照去 token、配置通用化、legacy schema 迁移 |
| `templates/AGENTS.project-state.md` | 可粘贴到项目 AGENTS.md 的协议片段 |
| `templates/pre-commit-project-state` | 可选：提交前跑 validate 的片段 |
| `scripts/sync_control_board.py` | L2 生成视图（读项目状态快照或旧 `tasks.json`） |
| `references/project-state-output-format.md` | 向用户汇报总控的格式规范 |
