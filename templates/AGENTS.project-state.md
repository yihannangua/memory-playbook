# AGENTS.md 片段：本机跨对话任务状态协议

> 把下面三段分别贴进项目的 `AGENTS.md`（或等价指令文件）对应位置。
> 命令里的 `python3` 按项目实际解释器替换（如 `.venv/bin/python`）。

---

## 优先阅读（第 2 条）

```text
2. .obsidian-vault/00-总控.md，并运行 `python3 scripts/project_state.py show`（全量，不只看自己那条）——先看多对话任务状态，认领后再开工。
```

---

## 本机跨对话任务状态协议

```text
- 权威状态位于本机 Git common-dir（`<common-dir>/project-state-coordinator/project_status.json`）：
  同一仓库的 linked worktree 共享，不同 clone 不共享。
- 开始：先 `show` 查看现有任务避免重叠，再用 `claim` 认领，记下 `token` 与任务修订号；
  有重叠先核对，不重复开工。
- 更新：改动任务字段用 `record`，必须带当前 `token`、`--actor` 和 `expected-task-revision`；
  本任务改过的源文档放进 `document_sync`；`phases` 整体替换。
- 收尾：必需文档未同步不能 `closed`；验收与 `phases` 未完成也不能 `closed`；
  `acceptance=passed` 时必须同时把任务关掉，不能挂在进行中；`not_applicable` 须写理由。
- 发布/部署/生产类任务仍按各自门禁执行；本协议只登记协调状态，不替代门禁。
- 冲突：`claim`/`record` 报修订冲突、token 无效、worktree 不匹配或任务已被认领时，
  说明另一对话已更新或占用；先 `show` 读最新再合并，不要用旧上下文覆盖。
- 不要手改权威注册表；不要同时手写 `00-总控.md` 的机器任务表（由 `publish` 快照 + 生成脚本渲染）。
- 向用户汇报总控时：先汇总后明细，进行中/阻塞/待处理在前，进行中任务的 `phases` 全量列出，
  未知标 `?`，不贴原始 JSON。
```

---

## 任务收尾标准动作（第 5 步）

按项目自己的编号调整；这一条应紧接在「更新总控/变更日志」之后、最终回复之前：

```text
5. 更新 `.obsidian-vault/00-总控.md` 的「最近完成」与 `updated`，并同步机器状态：
   运行 `python3 scripts/project_state.py show`（全量），核对每个任务：
   `code_context.head` 是否已过期、`next_step` 的前提是否仍成立、`affected_docs` 是否仍为 `pending`；
   本任务已完成就按协议 `record`（带 token 与 expected-task-revision）登记文档同步、验收与 phases，
   然后关闭为 `closed`；发现过期/不一致就 `claim` 后 `record` 修正，不要留假状态。
   最后运行 `python3 scripts/project_state.py validate`，确认退出 0。
```

若项目同时启用 `scripts/sync_control_board.py`（guide §8.7）：

```text
- 任务状态变化并 `record` 后运行 `publish`，让 `.project-state/project_status.json` 更新；
- 运行生成视图脚本的 `--apply` / `--check`，标记块内不手改；
- 不要把权威注册表（含 token）提交到仓库。
```
