> 📖 本文件为入口索引，详细架构知识在 `.obsidian-vault/`，从 `00-入口.md` 开始按 [[链接]] 按需加载。
>
> 每次任务开始：先读 `00-入口.md`、`00-总控.md`（若有）与 `00-使用与更新指南.md`。每次任务结束：必须更新 `90-日志/变更日志.md`（含验证结果与遗留项），状态、架构、接口、命令或决策变化时同步对应笔记，并在最终回复说明本次 vault 更新情况；无需更新也要说明原因。

# Memory Playbook — AI 项目知识库搭建指南（v2）

> 在任何项目中使用 Obsidian 双向链接 `[[link]]` + frontmatter + 模块化 markdown，为 AI 编程助手搭建结构化的项目长期记忆。
>
> 适配 Claude Code / Codex / Cursor / Copilot / Windsurf / Aider / 通用 agent。
>
> **v2 迭代说明**：本版基于 5 个实战项目的回收（匿名记为项目 A–E）统一迭代 —— ① 新增「Git 版本管理要求」（含 vault 是否入库的两种策略与完整分支/提交/回滚纪律）；② 新增「进度总控」（`00-总控.md` 跨对话任务总控，源自实战项目）；③ 统一回收各项目的使用规范（验证结果、状态分层、防臆造、范围纪律、源文档核对等）；④ 补齐「缺项即停止」（§六）与「发布证据链字段」（§8.5）两节，其余回收项按「通用/项目私有」分流标注；⑤ 新增「总控查询输出格式规范」（§8.6；2.4 起扩展为六段结构 + phases 全量 + 强制自检），并统一任务状态词表（2.4 起扩展状态，见 §8.4.3）；⑥ 新增「总控防漂移」（§8.7：单一事实源 + 生成视图 + 提交/CI 门禁，含四个坑与两次演练）。

---

## 核心设计

**vault 是什么**：项目根目录下的 `.obsidian-vault/`，里面是按主题拆分的 markdown 文件，通过 `[[双向链接]]` 织成知识网络。AI 每次任务读取相关文件获取上下文，任务完成后更新状态。

**为什么不用一个大文件**：单个项目指令文件超过 200 行后 AI 难以快速定位。拆成 20-30 个小文件 + `[[链接]]` 导航，AI 只需读 2-3 个相关文件就能进入上下文。

**与 Obsidian 应用的关系**：vault 只是一堆 `.md` 文件，不需要安装 Obsidian。人类可选 Obsidian 打开看图视图和反向链接面板。

**给谁用的**：AI 编程助手是主要读者，人类通过 Obsidian 图视图鸟瞰项目全景。

**vault 与 Git 的关系**：分两种策略（详见 §七）——把 vault 正文纳入版本管理（忽略 Obsidian 本地状态），或整体不进 Git 当本地长期记忆（换机须额外复制）。搭建时先选定一种并写进 `.gitignore` 与决策记录。

## 各 AI 助手的接入方式

vault 是纯 markdown 文件目录，**任何 AI 助手都能用**——只要能读文件、写文件，就能操作 vault。

| AI 助手                    | 项目指令文件                      | 如何让 AI 发现 vault                     |
| -------------------------- | --------------------------------- | ---------------------------------------- |
| **Claude Code**            | `CLAUDE.md`                       | 写"详细上下文在 `.obsidian-vault/`"      |
| **Codex (OpenAI)**         | `.codex.md` 或 `AGENTS.md`        | 同上，在指令文件中指向 vault             |
| **Cursor**                 | `.cursorrules`                    | 在 rules 中指向 vault                    |
| **GitHub Copilot**         | `.github/copilot-instructions.md` | 在 instructions 中指向 vault             |
| **Windsurf**               | `.windsurfrules`                  | 在 rules 中指向 vault                    |
| **Aider**                  | `CONVENTIONS.md`                  | 在 conventions 中指向 vault              |
| **DeepSeek Harness (DSH)** | `AGENTS.md`（也认 `CLAUDE.md`）   | 自动加载项目根到工作目录的 `AGENTS.md`   |
| **通用**                   | `AGENTS.md`                       | 标准入口，任何支持项目级指令的助手都能读 |
| **非代码/资料项目**        | `README.md`                       | 资源/资料类项目可用 README 兼任指令入口  |

### 通用的"让 AI 发现 vault"引导语

在项目指令文件中（无论叫什么名字），加这一段（多个项目一致采用此语，且 `AGENTS.md` 与 `README.md` 双入口对齐）：

```markdown
> 📖 本文件为入口索引，详细架构知识在 `.obsidian-vault/`，从 `00-入口.md` 开始按 [[链接]] 按需加载。
>
> 每次任务结束前，必须遵守 `.obsidian-vault/00-使用与更新指南.md`，检查并更新 `.obsidian-vault/90-日志/变更日志.md`；状态、架构、接口、命令或决策变化时，同步更新对应笔记。
```

要点：既写「开始时读入口」，也写「结束时写日志」，形成双向闭环。

---

## 一、项目诊断（实施前必做）

1. **项目类型**：后端 API / 前端 SPA / 全栈 / CLI / 库 SDK / 移动端 / **非代码（资料整理、共读、资源/工作流管理、需求讨论）**
2. **技术栈**：语言、框架、数据库、部署方式
3. **文档状况**：项目指令文件 / `docs/` / 持久记忆 / 测试构建部署命令，对应提炼
4. **开发流程**：常用命令、测试方式、部署流程
5. **Git 现状**：仓库是否初始化？默认分支？是否已有远程？vault 是否入库（§七）？
6. **多机器/多对话**：是否需要跨电脑续作、是否多对话并行（决定是否建 `00-总控.md`、`交接文档.md`，§八）？

---

## 二、通用 Vault 模板

### 目录结构

```
.obsidian-vault/
├── 00-入口.md                     # 项目一句话 + 关键数字/已确认事项 + 按任务导航
├── 00-总控.md                     # 【v2】跨对话任务总控：开工先读、收尾必更新
├── 00-使用与更新指南.md           # AI 如何读/写此 vault
├── 00-入口/                       # 入口附属（可选）
│   └── 知识库地图.md              # vault ↔ docs/ 源码映射，何时回读源文档
├── 10-规划/
│   ├── 当前状态.md                # 进度：已完成/卡点/下一步 + 状态分层
│   ├── 路线图.md                  # 阶段/目标/状态/完成门槛
│   ├── 工作轨道.md                # 并行轨道状态表 + 依赖图（大型项目可选）
│   ├── 交接文档.md                # 接手先读 + 确认范围 + 下一步（跨会话/换机）
│   └── 问题台账.md                # 需求讨论期逐项确认台账（可选）
├── 20-架构/  └── 架构概览.md
├── 30-接口/  └── 接口总览.md
├── 40-决策记录/ └── 架构决策模板.md
├── 50-记忆/  ├── 用户偏好.md └── 项目约定.md
├── 60-命令速查/ ├── 常用命令.md（含 Git）└── 测试命令.md
└── 90-日志/  └── 变更日志.md
```

> 【v2】`00-总控.md` 是进度总控的核心（§八）；「工作轨道」是并行模块可选扩展；「问题台账」是需求未定期可选。

### 按项目类型适配

| 项目类型 | `20-架构/` 内容 | `30-接口/` 改名为 | 可省略 |
| -------- | --------------- | ----------------- | ------ |
| 后端 API | 数据层、中间件、认证 | `30-API/` | — |
| 前端 SPA | 组件树、状态管理、路由 | `30-路由/` | — |
| 全栈 | 前端 + 后端各 1-2 文件 | `30-API/` | — |
| CLI 工具 | 命令树、配置系统 | `30-命令/` | `60-命令速查/` 可合并 |
| 库 SDK | 公开 API、内部模块 | `30-公开API/` | — |
| 移动端 | 页面导航、状态管理 | `30-导航/` | — |
| 非代码/资料 | `资料组织/` | 省略 `30-接口/` | 测试命令、工作轨道 |
| 需求讨论 | `需求资料/` | 省略 `30-接口/` | 测试命令，用问题台账 |
| 【v2】量化/多仓 | `20-架构/` 外扩 `25-运行时`、`45-策略` 等 | 按领域重编号 | 目录按需扩展 |

> 非代码项目两条经验：① 用 `README.md` 兼任指令入口；② `00-入口.md` 的「关键数字」改为「已确认事项」，把"尚未核实/尚未配置"显式写出而非留空臆造。

### 文件规范

```markdown
---
tags: [标签]
updated: YYYY-MM-DD
# 持续演进的文档可加：
status: 讨论中 / 已确认 / 待确认 / 草稿
version: 0.5
---

# 标题

简短说明（1-2 句）。

## 核心内容

要点，用 `[[双向链接]]` 关联。

## 参考

- 源文档: `path/to/source`
- 相关: [[其他vault文件]]
```

规则：

- 一文件一主题，控制在 80-150 行（信息不足时保持简短，不为凑行数填充）
- frontmatter 必填 `tags` + `updated`；`status`/`version` 按需加
- `[[链接]]`：同目录用 `[[文件名]]`，跨目录用 `[[目录/文件名]]`；**指向笔记文件，不指向目录**，不带 `.md` 后缀
- 文件末尾标注源文档路径和相关文件链接
- **区分「已确认事实 / 建议 / 待确认项」**：不把推测写成已确认事实，未确定的技术栈/架构/接口标"待确认"

---

## 三、核心模板文件

### 00-入口.md

```markdown
---
tags: [入口, 概览]
updated: {{DATE}}
---

# {{PROJECT_NAME}}

{{ONE_LINE_DESCRIPTION}}

## 关键数字 / 已确认事项

| 指标 | 值 |
|------|-----|
| 当前版本 | {{VERSION}} |
| 技术栈 | {{TECH_STACK}} |
| 默认分支 | main |
| {{其他事实：仓库/CLI/环境}} | {{FACTS}} |

> 资料不确定阶段用「已确认事项」，把"尚未核实"显式写出；对外部 CLI/环境写"本次实际使用 X，新任务仍需重新核对"。

## 按任务类型查找

| 我要做什么   | 先看这里                        |
| ------------ | ------------------------------- |
| 了解项目全貌 | [[当前状态]] → [[路线图]]       |
| 修 Bug       | [[架构概览]] → [[接口总览]]     |
| 新增功能     | [[当前状态]] → [[40-决策记录/]] |
| 跑测试       | [[测试命令]]                    |
| 了解偏好     | [[50-记忆/用户偏好]]            |
| 查看最近变更 | [[90-日志/变更日志]]            |
| 新 agent 接手 | [[10-规划/交接文档]]           |
| 【v2】多对话对齐 | [[00-总控]]                  |

## 全局规则

{{HARD_RULES}}
```

### 【v2】00-总控.md（进度总控核心，源自实战项目）

面向「多对话共用本仓库 / 跨会话续作」的对齐页。**硬规则：开工先读总控，收尾必须更新总控，未更新总控就结束任务视为未收尾。**

```markdown
---
tags: [总控, 协作, 任务状态]
updated: {{DATE}}
---

# 跨对话任务总控

多对话共用本仓库时，用这里对齐「谁在做什么、做到哪、改了哪些文档」。本页只做导航和摘要，不替代详细原文。

## 固定动作（每个任务必做）

1. 开工前：读本页 + [[10-规划/当前状态]]；多对话项目运行 `project_state.py show`；发现重叠先认领再开工。
2. 收尾时：把本次结论写进「最近完成」（含数字、证据路径、遗留项）。
3. 未更新本页就结束任务，视为未收尾。
4. 向用户汇报总控时，按 §8.6 / `references/project-state-output-format.md` 六段结构：先汇总后明细、「进行中/阻塞/待处理」在前、有子阶段的全量列出、未知标 `?`、不贴 JSON。

## 当前任务状态（谁在做什么）

<!-- 二选一，不得并存（§8.7）：没有机器可读事实源 → 手写下表；已有事实源 → 删掉下表，改用 §8.7.3 的 PROJECT-STATE 标记块，由脚本生成。 -->

| 任务 | 负责会话/执行者 | 状态 | 依据(commit/release) | 证据 | 阻塞 | 下一步 | 更新时间 |
|------|----------------|------|---------------------|------|------|--------|---------|
| {{TASK}} | {{OWNER}} | 📋待处理/🔄进行中/⏳待确认/⛔受阻/📝待同步/✅已完成/➖已取代 | {{COMMIT}} | {{EVIDENCE_PATH}} | {{BLOCKER}} | {{NEXT}} | {{DATE}} |

## 最近完成（倒序）

### {{DATE}}：{{主题}}

- 结论、数字、证据路径、下一步/遗留。

## 项目当前阶段与规划

（当前阶段 + 阶段表 + 待决策项）

## 相关

[[10-规划/当前状态]] | [[10-规划/路线图]]
```

> 【v2】状态分层纪律（源自实战项目）：每条任务/状态必须区分「**已编码 / 已测试 / 已合并 / 已部署 / 当前健康 / 长期验收通过**」，不得压成一个笼统的「完成」；未核验或来源冲突显式标注，不按文档日期较新自动判真。

> 【v2】可选升级：重度多对话并发项目，用随 skill 发行的 `scripts/project_state.py`（§8.4、`references/project-state.md`：`claim` 认领 / `record` 更新 + token 与修订号乐观并发控制 / `document_sync` 文档基线 / `phases` 结构化阶段字段），把本页「当前任务状态」变成可脚本核验的事实。普通项目用上表 Markdown 即可，不必引入脚本。

> 【v2】一旦引入机器事实源，**不要同时手写上面这张表**：任务区改为 §8.7.3 的 `PROJECT-STATE` 标记块，由脚本渲染，并删除手工表（坑 1：第二事实源）。

### 00-使用与更新指南.md

```markdown
---
tags: [元, 规则]
updated: {{DATE}}
---

# Vault 使用与更新指南

本 Vault 是项目根目录下的模块化 Markdown 知识库，通过 [[双向链接]] 组织长期上下文。不要求安装 Obsidian，Obsidian 只是可选可视化工具。

## 每次任务开始

1. 先读根目录指令文件（AGENTS.md / CLAUDE.md / README.md 等），再读 [[00-入口]]（有 [[00-总控]] 也读）和本指南。
2. 根据任务读取 1-3 个相关文件，沿 [[链接]] 按需追踪；不要一次性全读。
3. 将笔记与实际文件、配置和 Git 状态核对；发现过期内容以可验证事实为准并修正。
4. 尚未确定的信息标为"待确认"，不臆造。

## 每次任务结束前必做

1. 在 [[90-日志/变更日志]] 追加一条：日期 + 摘要 + **验证结果** + **遗留项**（新日期在前）。
2. 无项目变更时，如实记录"无项目变更"及核查结果；不得虚构变更或验证通过的结论。
3. 根据下表更新受影响笔记，并把 frontmatter 的 `updated` 改为任务当天日期。
4. 核对新增/修改的双向链接能解析到真实文件（存在且唯一，不指向目录）。
5. 最终回复必须说明本次更新了哪些 vault 记录；受只读等限制未能更新时，说明待补内容。
6. 通过 Git 检查本次成果；提交时一并纳入相关 vault 更新（若 vault 入库，§七）。
7. 【v2】若有 [[00-总控]]：有机器事实源时，任务区由脚本重建（§8.7），**不手改标记块内内容**；没有事实源才手写，两种不得并存。「最近完成」仍手写；状态写清到"已编码/已测试/已合并/已部署/验收"层级，不笼统写"完成"。

以上是持续生效的任务结束检查，AI 应主动执行，无需用户再次提醒。无法写入时在最终回复说明原因及待补内容。

| 变了什么      | 更新什么                              |
| ------------- | ------------------------------------- |
| 进度/卡点/下一步 | `10-规划/当前状态.md`               |
| 阶段/范围/完成门槛 | `10-规划/路线图.md`               |
| 并行轨道状态   | `10-规划/工作轨道.md`                |
| 架构决策      | `40-决策记录/` 新增 + 更新 `20-架构/` |
| 接口/命令/配置 | `30-接口/` 或 `60-命令速查/`          |
| 用户偏好/约定 | `50-记忆/用户偏好`、`50-记忆/项目约定` |
| 项目入口或重大结构 | `00-入口.md`                       |

## 约束（不要做的事）

- 不删除/改写源文档（`docs/`、用户附件），除非用户明确要求；不把大段代码、完整 DDL、完整请求/响应正文复制进 vault。
- 不过度更新：小 Bug 修复只写变更日志，避免无意义地改写所有主题文件。
- 不把推测写成已确认事实；不写真实密钥、账户凭证或敏感配置值。
- 日期按用户时区（如 `Asia/Shanghai`）记录；与用户沟通、注释、文档、提交说明默认用中文。
- 【v2】源文档不变性：涉及源文件的任务，用 Git 对照确认源文件未被改动（重要资料可用 SHA-256 核验）。
- 【v2】缺项即停止：任务所需的关键信息缺失、互相冲突或无法核验时，先停下来问用户，不猜着往下做（细则见 §六「缺项即停止」）。

## 文件更新优先级

| 优先级  | 文件                         | 更新频率  |
| :-----: | ---------------------------- | :-------: |
| 🔴 每次 | `90-日志/变更日志.md`        | 每次任务  |
| 🔴 每次 | `00-总控.md`（若有）         | 每次任务  |
| 🟠 经常 | `10-规划/当前状态.md`        | 状态变化时 |
| 🟡 偶尔 | `00-入口.md`、`60-命令速查/` | 重大变化时 |
| 🟢 很少 | `20-架构/`、`40-决策记录/`   | 架构演进时 |

## 与人协作

- 人类用 Obsidian 打开 vault：看图视图、反链面板、搜索。
- AI 用 Read + [[链接]]：不依赖 GUI，纯文件操作。
- 两者互不干扰：AI 写的更新人类在 Obsidian 里能看到，反之亦然。

## 参考

- 源指南: `memory-playbook-guide.md`（本 skill）
- 相关: [[00-入口]]、[[90-日志/变更日志]]
```

### 00-入口/知识库地图.md（可选，大型项目推荐）

解决「vault 是 docs/ 提炼版，但 AI 不知何时回读源文档」的痛点。

```markdown
---
tags: [入口, 导航]
updated: {{DATE}}
---

# 知识库地图

vault 与源码/文档仓库的映射：vault 放"是什么、在哪、为什么"，源码和 docs/ 放"原文"。

## 主题 → 文档路径

| 主题 | vault 笔记 | 源码/原文路径 | 何时回读原文 |
|------|-----------|--------------|-------------|
| {{TOPIC}} | [[{{VAULT_FILE}}]] | `docs/.../{{src}}` | {{WHEN}} |

## 不在 vault 的信息

- 令牌/密钥 → 在密钥管理器/环境变量，不写入 vault。
- 大段代码/完整 DDL → 在源码仓库，vault 只放摘要与位置。
```

> 【v2】跨出 vault 读源文档可用 `file:///` 绝对链接（Obsidian 不允许普通相对链接跳出 vault）；项目目录移动后需重新生成索引链接。

### 10-规划/当前状态.md

```markdown
---
tags: [规划, 状态, 高频]
updated: {{DATE}}
---

# 当前状态

**版本**: {{VERSION}} | **分支**: {{BRANCH}}

## 项目目标 / 当前目标

{{GOAL}}

## 阶段完成度

| 阶段 | 进度 | 完成门槛 | 说明 |
|------|------|---------|------|
| {{PHASE}} | ✅/🟡/⬜ | {{EXIT_CRITERIA}} | {{NOTE}} |

## 已完成（倒序，每条带日期 + 证据 + 出处）

- **{{ITEM}}（{{DATE}}）**：{{WHAT}}，证据见 {{EVIDENCE_PATH}}，见 [[{{LINK}}]]

## 当前卡点

| # | 卡点 | 严重度 | 阻塞 | 处理 |
|---|------|--------|------|------|
| 1 | {{BLOCKER}} | 🟠/🟢 | {{BLOCKED_BY}} | {{ACTION}} |

## 本地 Git 风险（若有）

- 各仓库：提交数 / 是否有远端 / 工作树是否干净 / 未跟踪文件。
- 状态以实际 `git status`、`git log`、`git remote -v` 为准。

## 下一步

{{NEXT_STEPS}}

## 相关

[[路线图]] | [[00-总控]] | [[10-规划/交接文档]]
```

> 【v2】要点：倒序「首段优先」（最新结论放顶部，历史条目向下累积并标注 `（历史）`）；卡点带严重度/阻塞/处理；「已完成」状态写清到"已编码/已测试/已合并/已部署/验收"层级；结论附证据路径。

### 10-规划/路线图.md

```markdown
---
tags: [规划, 路线图]
updated: {{DATE}}
---

# 路线图

## 阶段

| 阶段 | 目标 | 状态 | 完成门槛 |
|------|------|------|---------|
| {{PHASE}} | {{GOAL}} | 已完成/进行中/延后 | {{EXIT_CRITERIA}} |

## 当前交付主线 / 后续方向

{{CURRENT_LINE}}

## 调整规则

路线发生实质变化时，在 [[40-决策记录/架构决策模板]] 基础上新增决策记录，并在 [[90-日志/变更日志]] 说明原因。

## 相关
```

> 【v2】「完成门槛」列（源自实战项目）把「到什么才算完成」显式化，避免"做了一堆但没到可交付"被误记为完成。

### 10-规划/交接文档.md

```markdown
---
tags: [交接, 项目概览]
updated: {{DATE}}
---

# 任务交接

## 任务概况

{{WHAT_IS_THIS_TASK}}

## 接手先读

1. 根目录 {{INSTRUCTION_FILE}}，遵循项目工作区及知识库更新要求。
2. [[00-入口]]、[[00-总控]]（若有）、[[00-使用与更新指南]]。
3. {{当前有效基线笔记}}（标注"已过时/仅供追溯"的文档不要当基线）。
4. [[10-规划/当前状态]] 和本交接文档。

## 当前确认范围

{{CONFIRMED_SCOPE}}

## 已整理文件

| 文件 | 当前用途与状态 |
|------|---------------|
| {{FILE}} | {{USE_AND_STATUS}}（标注过时项） |

## 下一步

{{NEXT_STEPS}}

## 工作区注意

- 接手时先运行 `git status --short --branch`，不得清理或覆盖无关改动；不用 `git reset --hard`/`git checkout --`/清理未跟踪目录。
- 不要把历史结论自动并入当前基线；冲突历史见对应决策记录。
- `.obsidian-vault/.obsidian/` 是本地 Obsidian 状态，不要误当成交接需求内容。
- 【v2】换机时：保留 `.git/` 与被忽略的 `.obsidian-vault/`，凭证在新机重新配置、不搬运旧机凭证。
```

### 10-规划/问题台账.md（需求讨论期，可选）

```markdown
---
tags: [规划, 台账]
updated: {{DATE}}
status: 确认中
---

# 问题台账

需求讨论的唯一问题台账。问题按编号逐个确认；每次确认后更新状态、用户原意、最终结论及其影响。

## 使用规则

- 每次只向用户确认一个主问题。
- 未经用户明确回答，不把建议写成已确认结论；回答有歧义时继续追问，不提前进入下一题。
- 新问题追加编号，不重排既有编号；被取代的结论保留变更痕迹。

## 状态说明

`待确认` / `确认中` / `已确认` / `暂缓` / `已取消`

## 当前进度

当前问题：{{CURRENT}} ｜ 已确认：{{N}} ｜ 待确认/确认中：{{N}} ｜ 暂缓：{{N}} ｜ 已取消：{{N}}

## 问题

### Q{{N}}

- 状态：{{STATUS}}
- 问题：{{QUESTION}}
- 用户原意：{{INTENT}}
- 最终结论：{{CONCLUSION}}
- 影响：{{IMPACT}}
```

### ADR 模板（40-决策记录/）

```markdown
---
tags: [决策, ADR]
updated: {{DATE}}
---

# ADR: {{TITLE}}

**决策**: {{ONE_LINE}}

**日期**: {{DATE}}

## 背景
{{WHY}}

## 决策理由
1. {{REASON_1}}
2. {{REASON_2}}

## 影响范围
{{WHAT_CHANGED}}

## 相关
{{LINKS}}
```

> 【v2】架构/决策变化时：**先写 ADR 记录决策，再更新 `20-架构/`**。搭建时的首个 ADR 建议记录「vault 是否纳入 Git 的策略」（§七）。

### 变更日志模板（90-日志/）

```markdown
---
tags: [日志]
updated: {{DATE}}
---

# 变更日志

倒序排列，每次任务完成后顶部追加。同一天新任务记录放在已有任务之前。

## {{DATE}} — {{摘要}}

- {{SUMMARY}}
  - 验证：{{HOW_VERIFIED + RESULT}}（无法验证写"未执行"，不虚构）
  - 遗留：{{TODO}}（无则省略）
  - 状态：已编码/已测试/已合并/已部署/已验收 中实际到达的层级
```

> 【v2】每条固定四要素：日期 + 摘要 + **验证结果** + **遗留项**；并写清状态层级（不笼统"完成"）。无项目变更也如实记录。

---

## 四、场景 A：全新项目

1. **诊断**：确认项目类型、技术栈、Git 现状、是否多机器/多对话（§一）。
2. **创建目录**：`mkdir -p .obsidian-vault/{00-入口,10-规划,20-架构,30-接口,40-决策记录,50-记忆,60-命令速查,90-日志}`
3. **填充核心文件**：
   - `00-入口.md`、`00-使用与更新指南.md`、`90-日志/变更日志.md`
   - `60-命令速查/常用命令.md`（含 Git 命令）、`60-命令速查/测试命令.md`
   - 【v2】多对话/跨会话加 `00-总控.md`、`10-规划/交接文档.md`；需求未定加 `10-规划/问题台账.md`
4. **占位其他文件**：内容少先写骨架，后续逐步填充。
5. **配置项目指令文件**：见 §六。
6. **初始化 Git**：`git init`（默认分支 `main`），选定 vault 入库策略（§7.1），配 `.gitignore`，首次提交。身份缺失时等用户提供真实姓名/邮箱，用 `git config --local` 设置，不虚构。
7. **告知用户**：vault 位置 + 可选 Obsidian 打开方式 + vault 是否入库。

## 五、场景 B：已有项目改造

1. **盘点现有文档**：`docs/`、指令文件、记忆文件。
2. **映射到 vault**：架构 → `20-架构/`，API → `30-接口/`，计划 → `10-规划/`，记忆 → `50-记忆/`，命令 → `60-命令速查/`。
3. **逐文件提炼**（不是复制）：每份源文档 → 1 个 vault 文件 80-150 行，末尾标注源文档路径，建立 `[[链接]]`。
4. **创建核心文件**：`00-入口.md`、`00-使用与更新指南.md`、`90-日志/变更日志.md`，【v2】加 `00-总控.md`、`交接文档.md`。
5. **精简项目指令文件**：见 §六。
6. **Git 处置**：选定 vault 入库策略（§七）。

### 内容提炼原则

| 进 vault               | 不进 vault          |
| ---------------------- | ------------------- |
| 核心设计决策、模块职责 | 完整 DDL、大段代码  |
| 端点清单、认证方式     | 请求/响应 JSON 正文 |
| Phase 进度、优先级     | 详细任务编号列表    |
| 用户偏好、项目约定     | 单次临时记录        |
| 可复用命令             | 一次性调试命令      |
| 已确认的结论           | 推测（标"待确认"）  |

---

## 六、各 AI 助手的项目指令文件模板

无论哪个 AI 助手，指令文件都应精简为入口索引（50-80 行），并补上：Git 约定 + 「每次任务开始/结束」两段流程 + 最终回复说明 vault 更新 + （可选）范围纪律。

### 通用（AGENTS.md — 适用于任何 agent）

```markdown
# AGENTS.md — {{PROJECT_NAME}}

> 📖 本文件为入口索引，详细架构知识在 `.obsidian-vault/`，从 `00-入口.md` 开始按 [[链接]] 按需加载。
> 每次任务结束前，必须遵守 `.obsidian-vault/00-使用与更新指南.md`，检查并更新 `.obsidian-vault/90-日志/变更日志.md`；状态、架构、接口、命令或决策变化时，同步更新对应笔记。

## 每次任务开始

1. 读 `.obsidian-vault/00-入口.md`、`00-使用与更新指南.md`（有 `00-总控.md` 也读）。
2. 按任务读取 1-3 个相关笔记，沿 [[链接]] 按需追踪。
3. 以代码、配置和用户已确认信息为准；未确定标"待确认"。

## 每次任务结束前必做

1. 更新 `.obsidian-vault/90-日志/变更日志.md`（日期 + 摘要 + 验证结果 + 遗留项）。
2. 状态/架构/接口/命令/决策/约定变化时同步对应笔记及 `updated` 日期。
3. 检查新增/修改的双向链接能定位到真实文件。
4. 最终回复说明本次更新了哪些 vault 记录；无需更新也要说明原因。
5. 通过 Git 检查变更；提交任务成果时一并纳入相关 vault 更新。

## Git 约定

- 项目与 vault Markdown 用 Git 管理，主分支 `main`（或按 §七策略 B 忽略 vault）。
- 提交前检查 `git status`/`git diff`，不覆盖已有改动；任务成果与 vault 更新一并提交。
- 不提交密钥/凭证/环境变量/依赖/缓存。

## Task → File Map

| Need to... | Read |
|-----------|------|
| Understand project | `.obsidian-vault/00-入口.md` |
| See current status | `.obsidian-vault/10-规划/当前状态.md` |
| Understand architecture | `.obsidian-vault/20-架构/架构概览.md` |
| Find API/interface docs | `.obsidian-vault/30-接口/接口总览.md` |
| Run tests | `.obsidian-vault/60-命令速查/测试命令.md` |

## Vault Update Rules

- **Every task**: append to `90-日志/变更日志.md`（含验证结果 + 遗留项）
- **Status changes**: update `10-规划/当前状态.md`
- **Architecture changes**: add ADR in `40-决策记录/` + update `20-架构/`
- **Don't**: delete source docs, copy code into vault, over-update for minor fixes, fabricate verification results
```

### Claude Code（CLAUDE.md）

```markdown
# {{PROJECT_NAME}}

> {{ONE_LINE}}
> **项目知识库在 `.obsidian-vault/`，按需读取。使用规则见 `.obsidian-vault/00-使用与更新指南.md`。**

## 每次任务开始
1. 先读 `.obsidian-vault/00-入口.md`。
2. 必须遵守 `.obsidian-vault/00-使用与更新指南.md`。
3. 按任务读取 1-3 个相关主题笔记，沿双向链接按需加载。

## 每次任务结束前必须执行
1. 更新 `.obsidian-vault/90-日志/变更日志.md`（日期 + 摘要 + 验证结果 + 遗留项）；无变更也如实记录。
2. 进度/架构/接口/命令/决策/约定变化时同步对应笔记及 `updated` 日期。
3. 检查新增或修改的 vault 链接能否定位到实际文件。
4. 最终回复说明本次更新了哪些 vault 记录；未能更新时说明待补内容。
5. 通过 Git 检查变更；提交任务成果时一并纳入相关 vault 更新。

## 项目约定
{{KEEP_HARD_RULES}}
- Git 管理项目与 vault Markdown；只忽略 Obsidian 本地界面状态与缓存（§七）。
- 不把推测写成已确认事实；不存密钥/凭证/环境变量值。

## 按任务类型查找
| 我要做什么 | 先读 |
|-----------|------|
| 了解项目 | `.obsidian-vault/00-入口.md` |
| 修 Bug | `.obsidian-vault/20-架构/架构概览.md` |
| 新功能 | `.obsidian-vault/10-规划/当前状态.md` |
| 跑测试 | `.obsidian-vault/60-命令速查/测试命令.md` |

## 核心原则
{{KEEP_PRINCIPLES}}

## 项目结构 · 技术栈
{{TOP_LEVEL_DIRS}} · {{TECH_STACK}}
```

### Codex / OpenAI（.codex.md 或 AGENTS.md）

```markdown
# {{PROJECT_NAME}} — AI Instructions

> **Knowledge base at `.obsidian-vault/`.**

## Task Routing
| Task | Read First |
|------|-----------|
| Understand project | `.obsidian-vault/00-入口.md` |
| Fix bugs | `.obsidian-vault/20-架构/架构概览.md` |
| New features | `.obsidian-vault/10-规划/当前状态.md` |
| Run tests | `.obsidian-vault/60-命令速查/测试命令.md` |

## After Every Task
- Append to `.obsidian-vault/90-日志/变更日志.md` (date + summary + verification).
- Sync affected notes; state which vault files were updated in your final reply.
- Include vault updates in your Git commit.

## Core Rules
{{HARD_RULES}}
```

### Cursor（.cursorrules）

```markdown
# {{PROJECT_NAME}}

Always check `.obsidian-vault/00-入口.md` for task routing.
After each task, update `.obsidian-vault/90-日志/变更日志.md` (with verification result) and say so in your reply.

## Knowledge Base
- Architecture: `.obsidian-vault/20-架构/`
- API reference: `.obsidian-vault/30-接口/`
- Decisions: `.obsidian-vault/40-决策记录/`
- Commands: `.obsidian-vault/60-命令速查/`

## Rules
{{HARD_RULES}}
```

### GitHub Copilot（.github/copilot-instructions.md）

```markdown
# {{PROJECT_NAME}}

Knowledge base at `.obsidian-vault/`. Read relevant files before implementing any task.
- Entry: `.obsidian-vault/00-入口.md`
- Status: `.obsidian-vault/10-规划/当前状态.md`
- After task: append to `.obsidian-vault/90-日志/变更日志.md` (summary + verification) and mention it in your reply.

## Rules
{{HARD_RULES}}
```

### 【v2】开发范围控制（可选，高风险/多仓库项目建议加入指令文件）

```markdown
## 开发范围控制与完成检查

- 每次开发前先明确本次范围：要做什么 + 明确不做什么。
- 严格遵守范围，不得自行扩大、缩小、替换或调整。
- 确需调整范围时，先说明原因、拟调整内容及影响，取得用户明确确认后再执行。
- 完成后逐项对照范围自检，交付时报告检查结果、验证结果及未完成项。
- 未经确认的范围外工作不得以"顺便优化/重构/修复"名义纳入本次变更。
```

### 【v2】缺项即停止（可选，资料不确定/涉及外部环境时建议加入）

> 源自实战项目的 stop conditions 与「已确认/建议/待确认」纪律。要解决的问题：AI 在信息缺失时倾向于"合理猜测并继续"，产生看似完整、实则虚构的产物。

```markdown
## 缺项即停止

遇到以下情况，先停下来问用户，不继续往下做：

- 需求的关键前提（目标、范围、验收标准）未确认，或用户两次表述互相矛盾。
- 技术栈/环境/账号/权限/接口形态未核实，只能靠猜。
- 需要的历史结论只存在于"已过时/仅供追溯"的文档里，且无当前基线可对照。
- 涉及生产、发布、数据删除、凭证，但未获得明确授权。
- 需要的源文档缺失或与 vault 记录冲突，无法判断以谁为准。

停止时按这个格式回报：缺什么 → 为什么必须知道 → 有哪几种可选答案 → 各自会带来什么后果。
不得用"通常情况""一般来说"补齐缺项，也不得把建议写成已确认结论。
```

> 与「开发范围控制」的区别：范围纪律管「做多做少」，缺项即停止管「该不该动手」。两者都建议写进根目录指令文件，形成「开工前定范围 → 缺信息就停 → 完成后按范围自检」的闭环。

---

## 七、Git 版本管理要求

> 本节整合 5 个项目的 Git 实战结论。

### 7.1 vault 是否入库：两种策略（搭建时二选一，写进 ADR 与 `.gitignore`）

| 策略 | 适用 | `.gitignore` | 代价 |
|------|------|-------------|------|
| **A. 版本化 vault 正文** | 跨机器/团队共享、要回溯知识历史 | 只忽略 `.obsidian-vault/.obsidian/`、`.trash/` | 无（知识随仓库走） |
| **B. vault 不进 Git（本地长期记忆）** | 单人单机、知识私有 | `/.obsidian-vault/` | **换机必须额外复制 vault**；远程 CI 看不见文档漂移 |

> 实战中两种都有：项目 A、B 选 A（把 v1 模板"忽略整个 vault"明确否决为"模板建议"）；项目 C、D、E 选 B（本地长期记忆）。**没有谁更对，取决于要不要跨机器/团队共享与回溯。** 选 B 的换机风险必须写进交接文档。

策略 A 的 `.gitignore`：

```gitignore
# Obsidian 本地工作区元数据，知识库正文仍由 Git 管理
.obsidian-vault/.obsidian/
.obsidian-vault/.trash/
```

策略 B 的 `.gitignore`：

```gitignore
# AI 项目知识库（本机长期记忆）
.obsidian-vault/
```

### 7.2 分支模型

- 默认分支 `main`（始终可测试、可发布）。
- 功能/修复用短分支：`codex/feature/<主题>`、`codex/fix/<主题>`；策略/大幅实验用 `codex/strategy/<策略>-<版本>`；紧急修复 `codex/hotfix/<版本>-<主题>`。
- 生产身份用**不可移动的 release tag**，不长期用 `release`/`production`/`live` 等分支，也不把环境当分支角色。
- 【v2】多 worktree：完成定义 = **合并回 `main` 并 push**，不能停在"push 到功能分支"；会话结束自查 `git branch --no-merged main`。清理 worktree 前后各跑 `git worktree list` + `git status --short --branch`。
- 【v2】`main` 与 release tag 禁止强推；远程合并走 PR 或等价审查，不能"本地合并但不推送"代替正式合并。

### 7.3 提交

- commit message：中文摘要 + 可选约定式前缀。统一推荐 `<type>(<scope>): <中文摘要>`（如 `feat(strategy-x): 新增止损模块`、`fix: 修复预下载`、`docs(vault): 记录导入`、`chore(gitignore): 收紧忽略`）。不写规范时至少"有意义的中文描述"。
- 一个主题一次提交；不混入多个无关改动。
- 提交前检查 `git status`、`git diff`、`git diff --check`，不覆盖/清理他人已有改动。
- 【v2】自动提交取向：两种都合理——「可安全隔离时自动提交，否则说明未提交原因」（项目 A、B），或「是否提交由用户/任务授权决定」（项目 C、D）。统一成：**任务完成后检查 Git 状态并判断，范围干净可隔离时自动提交，否则说明未提交原因**；生产/推送/合并仍需显式授权。

### 7.4 提交身份

- 不虚构身份。等用户提供真实姓名/邮箱，用 `git config --local user.name/email` 设仓库级身份。
- 自动化/代理无用户身份时，用单次覆盖 `git -c user.name=Codex -c user.email=codex@localhost`，不写进全局配置、不污染用户身份。

### 7.5 安全与敏感信息

- 不提交真实密钥、凭证、token、环境变量值、数据库/备份、用户数据、日志、依赖目录、构建产物、缓存。
- 提交前审查暂存清单与差异；推送前审查所有新增历史及敏感信息（`.env`、密钥、Cookie、真实生产标识）。
- 【v2】已推送敏感内容：先暂停发布，撤销/轮换凭据并按实际影响处理历史；事后删文件 ≠ 消除泄露。

### 7.6 回滚纪律（禁止整仓库回滚）

- 单策略/单功能回滚只恢复目标目录或文件，禁止整仓库 `git reset --hard`/`git checkout <old>`/`git restore --source=<commit> .`。
- 单文件回滚示例：`git restore --source=<commit_id> strategies/<name>/<file>`，再 `git commit -m "revert(...)"`。

### 7.7 常用命令

```bash
git status --short --branch              # 分支与工作区
git -c core.quotePath=false status -s    # 中文路径正常显示
git diff                                 # 未暂存变更
git diff --check                         # 空白错误检查（每次收尾跑）
git diff --cached --check
git add -- <实际文件路径>                # 指定文件暂存（不整仓 add -A 除非确认）
git commit -m "描述本次修改"
git log --oneline -10
git switch -c codex/feature/<主题>
git branch --no-merged main              # 自查孤儿分支
git remote -v
git ls-files .obsidian-vault             # 查看已跟踪的知识库文件
git check-ignore -v <路径>               # 检查是否被忽略
git worktree list                        # worktree 治理
```

### 7.8 核验依据

- 进度笔记里的"已完成/已提交/已发布"结论，以实际 `git status`、`git log`、`git remote -v` 为准，不把笔记自身当事实。
- 交接/换机：先 `git status --short --branch`，不得清理或覆盖无关改动；换机复制 `.git/` 与被忽略的 vault，凭证重新配置。

---

## 八、进度总控（`00-总控.md` + 状态分层）

> 源自实战项目的「跨对话任务总控」。核心一句话：**开工先读总控，收尾必须更新总控，未更新总控就结束任务视为未收尾。** 这条规则如何从"靠自觉"变成"有代价的硬动作"，见 §8.7「总控防漂移」。

### 8.1 什么时候用

| 规模 | 进度总控配置 |
|------|-------------|
| 单人单线 | 只用 `当前状态.md` |
| 多人/多对话并行 | `00-总控.md`（谁在做什么/做到哪/改了哪些文档） |
| 跨会话/换机续作 | `00-总控.md` + `交接文档.md` |
| 大型并行模块 | 上述 + `工作轨道.md`（轨道状态表 + 依赖图） |
| 需求未定逐项确认 | 上述 + `问题台账.md` |

### 8.2 三件套职责

1. **`00-总控.md`**（对齐页）：固定动作（开工读/收尾写）+ 当前任务状态表 + 最近完成（倒序）。只做导航摘要，不替代详情。
2. **`10-规划/当前状态.md`**（事实页）：阶段完成度 + 已完成 + 卡点 + 下一步，倒序首段优先。
3. **`10-规划/交接文档.md`**（交接快照）：接手先读 + 确认范围 + 已整理文件 + 下一步 + 工作区注意。

### 8.3 状态分层纪律（重要）

- 每条任务/状态写清实际层级：`已编码 / 已测试 / 已合并 / 已部署 / 当前健康 / 长期验收通过`，**不得压成一个「完成」**。
- 未核验或来源冲突显式标注；不按文档日期较新自动判真，历史证据不等于当前服务状态。
- 「文件就绪」≠「人工确认通过」，是两个状态。

### 8.4 机器可读状态协议（同一仓库多对话并行时推荐）

> 仅当「多个 AI 对话会在同一台机器、同一个仓库并行写」时引入；单人或单对话的项目用 §三的 Markdown 总控即可。
> 完整协议、schema、CLI、校验规则与迁移步骤见 `references/project-state.md`；随包附零依赖参考实现 `scripts/project_state.py` 与 `tests/test_project_state.py`。

**核心一句话**：开工先 `show`，动手先 `claim`，更新带 token + expected revision，收尾按门禁 `record` 关闭。

#### 8.4.1 解决什么问题

Markdown 无锁，多个对话同时写会互相覆盖。此协议用「任务登记 + 认领租约 + 乐观锁修订号」把并发写变成明确冲突，并用 `affected_docs` 基线、`phases` 与关闭门禁防止「做完了但状态没变」。

#### 8.4.2 存储位置与范围

- 权威状态：`<git-common-dir>/project-state-coordinator/project_status.json`（同仓库 linked worktree 共享；**不同 clone / 不同机器不共享**）。
- 锁：同目录 `state.lock`（`flock` 串行）；写入用临时文件 + 原子替换。
- 快照：`publish` 导出到 `<repo>/.project-state/project_status.json`，`claims` 置空、不含 token；供 §8.7 生成视图与 CI 使用。
- 项目配置：可选 `<repo>/.project-state.json`，可配 `schema` / `schema_version` / `task_id_pattern` / `deployment_envs` / `components`。默认 `schema=project_status_v1`；换项目只改配置，不改脚本（去项目化出口）。

#### 8.4.3 任务记录字段（摘要）

完整 schema 见 reference。主要字段：

| 字段 | 含义 |
|------|------|
| `id` / `title` / `phase` / `scope` | 任务编号、标题、所属阶段、范围；`phase` 不在 record 白名单 |
| `state` | `planned / in_progress / blocked / awaiting_confirmation / pending_sync / closed / superseded`（另兼容旧值 `not_applicable`） |
| `revision` | 任务修订号，`record` 成功后 +1；`claim` / `release` 不改它 |
| `blocker` / `next_step` | 阻塞项与下一步 |
| `implementation` / `tests` / `merge` / `runtime` / `acceptance` | fact 对象：`status` + `evidence` + `observed_at_utc`；`passed/failed` 必须有证据与时间 |
| `deployments` | 环境 → 组件 → fact；环境/组件名可配置，未配置时为自由 key |
| `affected_docs[]` | 必需文档、同步状态与 SHA-256 基线；`updated` 必须相对基线真的变化，`not_applicable` 必须写 reason |
| `code_context` | `branch / head / worktree / dirty_paths`；写入时若提供必须与实际 git 状态一致 |
| `phases[]` | `{name, state, note?}`，`state ∈ pending/in_progress/done/blocked/not_applicable`；`record` 整体替换 |
| `evidence[]` / `history[]` | 证据数组与修改历史 |

`record` 可改字段白名单：`state / blocker / next_step / implementation / tests / merge / deployments / runtime / acceptance / evidence / document_sync / code_context / phases`；未知字段拒绝。

#### 8.4.4 CLI 命令

```bash
python3 scripts/project_state.py init
python3 scripts/project_state.py validate
python3 scripts/project_state.py show [--task-id ID]
python3 scripts/project_state.py add --data <JSON> --actor A
python3 scripts/project_state.py claim --task-id ID --expected-task-revision K --actor A
python3 scripts/project_state.py record --task-id ID --token T \
  --expected-task-revision K --data <JSON> --actor A
python3 scripts/project_state.py release --task-id ID --token T --actor A
python3 scripts/project_state.py publish
```

- 全局 `--repo`（默认 cwd）、`--config`、`--actor`（可用环境变量 `PROJECT_STATE_ACTOR`）；放在子命令前后均可。
- `init` 拒绝覆盖已有注册表；已有数据不要重跑。`claim` 必须带 `expected-task-revision`，TTL 默认 30 分钟（1–1440）；活跃租约拒绝，过期可接管且旧 token 失效。
- `record` 必须带 token、actor、worktree、expected revision；成功时延租 30 分钟、任务 `revision` +1；进入终态自动释放认领。
- `show` 输出含 token 的权威状态 JSON（仅本机）；对外分享用 `publish` 快照。
- 文档同步用 `record --data '{"document_sync": [...]}'`，只能更新 `affected_docs` 中已有路径；路径拒绝绝对路径、`..` 和符号链接。

#### 8.4.5 使用流程（每个任务）

1. **开工**：`show` 全量看现有任务 → 有重叠先核对 → `claim` 记下 token 与 revision。
2. **更新**：`record` 带 token + expected revision；改过的源文档进 `document_sync`；阶段变化用 `phases` 整体替换。
3. **收尾**：必需文档不能 pending、验收必须 passed/not_applicable、phases 必须全 done/not_applicable，三者满足才能 `closed`。
4. **冲突**：报修订冲突 / token 无效 / worktree 不匹配 = 另一对话已更新或占用；先 `show` 读最新再合并，不覆盖。
5. **规则 A/B**：`acceptance=passed` 必须同时 `state=closed`；`state=planned` 不得有 done/in_progress 阶段。违规写入被拒绝。
6. **核验**：收尾运行 `validate` 退出 0；`publish` 刷新快照。

#### 8.4.6 状态分层（不可压成"完成"）

`state=closed` 前，`implementation/tests/merge/deployments/runtime/acceptance` 各环节必须写清实际层级；「已编码 / 已测试 / 已合并 / 已部署 / 当前健康 / 长期验收通过」不得压成一个「完成」。未核验或来源冲突显式标注。

#### 8.4.7 与 `00-总控.md` 的关系

- `project_state.py` 是机器可读的**唯一事实源**；`00-总控.md` 的任务区是 `publish` 快照经 §8.7 渲染的生成视图，**不再手写第二份任务表**。
- 收尾动作：按协议 `record`（含 `document_sync`）关闭登记；「最近完成」这类叙述性内容仍手写，但任务状态不再手抄。
- `publish` 快照不含 token，供人查阅/归档/CI 渲染；权威注册表不要提交。
- 向用户汇报时不要贴 JSON：按 §8.6 / `references/project-state-output-format.md` 的六段结构输出。
- §8.4 管并发写入不互相覆盖；§8.7 管视图不漂移。两者是同一套机制的两个面，必须同批落地。

> 接入/迁移：把脚本复制到项目、按需写 `.project-state.json`、`init`、`validate`，把 `templates/AGENTS.project-state.md` 贴进 AGENTS.md，可选装 `templates/pre-commit-project-state`。已有数据迁移时**不重跑 init**，用配置兼容旧 schema，详见 `references/project-state.md` §9/§11。

### 8.5 发布证据链字段（可选，有部署/交付动作的项目建议加）

> 源自实战项目的私有发布记录格式与「发布前五项确认闸门」。要解决的问题：日志里写"已发布"，但查不到发的是哪个版本、谁确认的、怎么回滚。

发布记录建议单列一节或 `发布记录.md`，每条至少含：

| 字段 | 含义 |
|------|------|
| `version` / `tag` | 版本号与不可移动的 tag 名（同一 tag 不覆盖、不先部署后补号） |
| `commit` | 该 tag 指向的提交 |
| `built_at` / `deployed_at` | 构建与部署时间（用户时区） |
| `target` | 部署目标（环境/机器/账号，不写凭证） |
| `evidence` | 证据路径（产物清单、部署日志、健康检查输出） |
| `verified_by` | 谁在什么时间确认（人工确认与自动检查分开写） |
| `rollback` | 回滚到哪个 tag/commit，以及回滚命令 |
| `status` | 部署成功 ≠ 验收通过：分别写「已部署」「已验收」 |

发布前五项确认（缺一项就不发）：
1. 版本号与 tag 已定且未被占用；2. 目标环境正确；3. 回滚路径可用；4. 证据可产出；5. 授权边界内（谁批准的发布）。

> 「文件就绪」≠「人工确认通过」，是两个状态，不得合并。

### 8.6 总控查询输出格式规范（任务登记类项目必用）

适用于使用「任务登记工具」（如 `scripts/project_state.py`，§8.4）的项目。当用户请求「输出总控 / 看总控 / 项目状态 / 有哪些任务在进行」时，必须按本规范输出。

> 完整规范（字段契约、正反例、移植说明）见 `references/project-state-output-format.md`；以下是不可违反的硬约束摘要。

- **固定六段**：① 头部（总控 revision + 任务总数）② 汇总（X 已完成 / Y 进行中 / Z 阻塞 / W 待处理）③ 进行中（逐条展开、含全部 phases）④ 阻塞 / 待处理（逐条展开、含已有 phases）⑤ 已完成（紧凑表格，含状态与阶段进度）⑥ 自检提示。
- **归类**：已完成 = `closed / superseded / not_applicable`；进行中 = `in_progress / pending_sync`；阻塞 = `blocked`；待处理 = `planned / awaiting_confirmation`。
- **图标**：任务 `closed` ✅ / `in_progress` 🔄 / `awaiting_confirmation` ⏳ / `planned` 📋 / `blocked` ⛔；扩展 `pending_sync` 📝 / `superseded` ➖；阶段 `done` ✔ / `in_progress` 🔄 / `pending` ⏳ / `blocked` ⛔ / `not_applicable` ➖。
- **阶段不可省**：进行中/阻塞/待处理任务只要有 `phases` 就必须逐条列出；已完成任务表格至少给出阶段进度。禁止只给「状态 + 标题」。
- **未知标 `?`**；不输出原始 JSON（除非用户明确要求「原文 / raw / json」）。
- **输出后自检五类**：跨任务事实矛盾；closed 仍挂未完成阶段；长期停滞的 in_progress（距上次更新天数）；`acceptance=passed` 但 state 不是 closed；`state=planned` 但已有阶段开工。

### 8.7 总控防漂移：单一事实源 + 生成视图 + 门禁

> 解决「文档里写了规则、但没人/没有机器强制执行」的退化：总控写着"收尾必须更新"，审计却发现 27 个任务里 17 个从未出现，每次追问原因都是"忘了"。答案不是提醒得更勤，而是把它从"靠自觉"改成"有代价的硬动作"。

#### 8.7.1 先判断是不是同类问题

症状三连：

1. 规则里写着"每次任务收尾必须更新总控/索引页"；
2. 审计发现大量任务从未出现在总控；
3. 每次问"为什么没更新"，答案都是"忘了"。

根因（三条，都不是记性问题）：

| 根因 | 表现 |
|------|------|
| **它不是门禁** | 提交前检查有文档一致性、契约校验，却没有"总控是否最新"；不更新没有任何代价 |
| **触发点错位** | 更新总控发生在任务末尾（正在写总结、准备交接，最容易被跳过）；提交发生在过程中，是唯一能被机器拦住的位置 |
| **两个事实源** | 权威状态在机器状态文件里，总控是手工摘要；同一事实手工维护两处，必然漂移 |

命中三条中的任意两条，就按本节整改；只命中第三条，至少做 L2 + L3。

#### 8.7.2 三层，缺一层就退化

| 层 | 做什么 | 缺了会怎样 |
|---|---|---|
| **L1 单一事实源** | 任务状态只存一份，机器可读（§8.4 的 `project_state.py`，或等价 JSON / YAML / 数据库） | 无源可渲染，只能继续手抄 |
| **L2 生成视图** | 总控任务区由脚本从事实源渲染，固定在标记块内 | 手写摘要悄悄过期 |
| **L3 强制触发** | `--apply` + `--check` 进提交钩子，`--check` 进 CI | 脚本没人跑，等于没改（坑 3） |

#### 8.7.3 L2：标记块与生成内容

在 `00-总控.md` 里放一对标记，标记之间**只允许机器写**：

```markdown
<!-- PROJECT-STATE:BEGIN 由脚本生成，手改会被覆盖 -->
（脚本生成的内容）
<!-- PROJECT-STATE:END -->
```

块内建议长这样（所有数字由脚本计算，示例仅示形态）：

```markdown
<!-- PROJECT-STATE:BEGIN 由脚本生成，手改会被覆盖 -->
共 5 个任务：未关闭 2，已关闭 3

## 未关闭任务

| 任务 ID | 状态 | 验收状态 | 阶段进度 | 下一步摘要 |
|---|---|---|---|---|
| TASK-A-001 | 🔄 进行中 | 待确认 | 3/4 | 过滤条件滚动验证 |
| TASK-B-001 | ⏳ 待确认 | 未开始 | 2/3 | 等待批准执行 |

## 已关闭任务（全部列出）

| 任务 ID | 状态 | 验收状态 | 阶段进度 | 关闭摘要 |
|---|---|---|---|---|
| TASK-C-001 | ✅ 已完成 | 通过 | 4/4 | 已合并、已部署 |
| TASK-C-002 | ✅ 已完成 | 通过 | 2/2 | 文档补齐 |
| TASK-C-003 | ➖ 不适用 | — | 0/0 | 需求取消 |
<!-- PROJECT-STATE:END -->
```

生成块至少包含：

1. **首行计数**：`共 N 个任务：未关闭 a，已关闭 b` —— 让人一眼看出有没有漏。
2. **未关闭任务表**：任务 ID / 状态 / 验收状态 / 阶段进度（x/y）/ 下一步摘要。
3. **已关闭任务清单**：**全部列出**，不截断。确需截断时必须显式打印"另有 X 条"，且 X 由脚本计算（坑 2）。

硬要求：

- **幂等**：同一事实源重复 `--apply`，结果逐字节一致。
- **只改标记之间**：标记外的手写内容（背景、规则、日志）一律不动。
- **失败关闭**：标记缺失、重复或顺序颠倒 → 直接报错退出 1，绝不"猜一个位置写入"。
- **删除同义视图**：引入生成块时，必须删掉总控里原来的手工任务表；两张表并存 = 第二事实源（坑 1）。

#### 8.7.4 脚本契约（`--apply` / `--check`）

```bash
python scripts/sync_control_board.py --apply   # 重建并写回，幂等
python scripts/sync_control_board.py --check   # 与生成结果比对，漂移则退出 1
```

| 模式 | 行为 | 退出码 |
|---|---|---|
| `--apply` | 读事实源 → 渲染 → 替换标记之间内容 | 0 成功；1 结构异常（缺标记等） |
| `--check` | 渲染到内存，与文件现有块比对，**不写文件** | 0 一致；1 漂移或结构异常 |

实现要点：

- 事实源路径、目标文件路径用参数传入，不写死；默认值可指向项目惯例位置。
- 比对前统一换行符（`\n`），避免不同工作副本误报。
- `--check` 只读、无写副作用 —— 它要能安全地进 CI。
- 错误信息指名道姓：缺哪个标记、期望位置、当前文件状态。

配套测试至少 4 项（与脚本同批提交，不留"以后补"）：

1. 渲染结果同时包含未关闭与已关闭任务，计数正确；
2. 幂等：连续 `--apply` 两次，文件逐字节不变；
3. 漂移检出：手改块内一行，`--check` 退出 1；
4. 缺标记失败关闭：删掉 BEGIN/END 后 `--apply` / `--check` 都退出 1，且不写文件。

#### 8.7.5 L3：提交钩子 + CI 门禁

pre-commit 两步，**顺序不能反**：

```bash
# .git/hooks/pre-commit（或 husky / pre-commit 框架，二选一）
python scripts/sync_control_board.py --apply || exit 1   # A. 自动重建（幂等）
python scripts/sync_control_board.py --check || exit 1   # B. 仍不一致就阻止提交
git add .obsidian-vault/00-总控.md                        # 把重建结果纳入本次提交
```

A 把"忘记更新"变成"提交时自动更新"；B 把"改坏结构"变成"提交被阻止"。

可直接用随包模板 `templates/pre-commit`（已含「vault 不入库时跳过 `git add`」的处理）：放到 `.githooks/pre-commit`，`chmod +x`，再 `git config core.hooksPath .githooks`。钩子放进 `.githooks/` 而不是 `.git/hooks/`，是为了让钩子本身能进 Git、可审查、可同步。

CI 再加一步 `--check`（只检查不改），兜底这些绕过路径：`git commit --no-verify`、新 clone 没装钩子、别的 agent/机器没跑钩子。

**残余风险要写进项目文档，别宣称"根治"**：

- `--no-verify` 可绕过钩子；
- 未安装钩子的工作副本不受约束；
- 既不提交也不跑门禁的会话完全不受检查。

门禁层是必要的兜底，不是重复劳动。

#### 8.7.6 迁移到一个新项目的最小步骤

1. **确认事实源**：任务是 JSON / YAML 还是数据库？没有就先把任务状态抽成机器可读文件（L1）。
2. **改总控**：插入 BEGIN/END 标记，**删掉原来的手工任务表**（坑 1）。
3. **写渲染脚本**（或直接用随 skill 发行的 `scripts/sync_control_board.py`，见 §8.7.11）：读事实源 → 生成块 → 只替换标记之间；提供 `--apply` / `--check`。
4. **写 3~4 个测试**：渲染、幂等、漂移检出、缺标记失败关闭。
5. **接钩子**（apply + check）**与 CI**（check）。
6. **演练两次并留存输出**（8.7.7），再宣布方案生效。

#### 8.7.7 两次必做演练（证明"真拦得住"）

| 演练 | 操作 | 期望 | 失败信号 |
|---|---|---|---|
| **A 漂移** | 在标记之间人为改一行 | `--check` 退出 1 → 钩子 `--apply` 自动重建 → 残留为 0、提交放行 | 钩子静默通过 / 改动没被重建 |
| **B 缺标记** | 删除 BEGIN/END | 钩子退出 1 且打印明确原因（如"缺少状态块标记"） | 静默跳过、退出 0（最常见的假门禁） |

两次输出（命令 + 退出码 + 关键日志）贴进 `90-日志/变更日志.md` 或整改记录。没有失败路径的演练证据，不算接好（坑 4）。

#### 8.7.8 四个真实踩过的坑

1. **留下第二事实源**：生成块上线后没删旧手工表，两张表并存；检查只认标记内那张，手工那张悄悄过期，又回到"看起来更新了、其实是旧的"。规则：引入生成视图时删除所有同义手工视图，只留一个。
2. **已关闭任务只列最近 N 条**：只列最近 15 条，27 个任务仍有 7 个不可见 —— 换了形式的漏记。规则：全列，或显式打印"另有 X 条"且 X 由脚本计算。
3. **把"生成"当"触发"**：只加脚本、没接钩子/门禁，一切照旧。规则：L2 与 L3 同批上线，否则等于没改。
4. **钩子改了但没验证**：以为加了 pre-commit 就有效，演练后才发现"缺标记时钩子会静默跳过"之类的边界。规则：钩子必须有失败路径的演练证据。

#### 8.7.9 什么时候不该照搬

- **任务量很小**（< 10 条）且只有一个维护者：直接手写更省事，跳过本节。
- **事实源不稳定**（任务在聊天里、没有结构化落盘）：先做事实源，再谈视图。
- **合规/审计要求人工签署**：可以让机器生成草稿，但把 `--check` 改成"必须有人确认的差异报告"，而不是自动 `--apply`。

#### 8.7.10 与 §8.4 / §8.6 的关系

- `project_state.py`（§8.4）就是 L1 的事实源；它的 `publish` 快照 `.project-state/project_status.json` 喂给 `sync_control_board.py`（默认优先读它，找不到再回退 `.project-state/tasks.json`），替代手工同步。
- 生成块是**文件里的视图**，不是给用户的对话输出格式；向用户汇报仍按 §8.6 / `references/project-state-output-format.md` 六段结构。
- 没有 `project_state.py` 的项目，可以先用一个最小 JSON/YAML 事实源，同样套本节。

#### 8.7.11 参考实现（随 skill 发行，可直接用）

本仓库附带零依赖（Python 3 标准库）参考实现，免去每个项目从零写脚本；其中 `scripts/`、`references/` 与 `templates/` 随 skill 包发行，`tests/` 留在仓库用于升级回归：

| 文件 | 作用 |
|---|---|
| `scripts/project_state.py` | L1 状态总控：`init` / `validate` / `show` / `add` / `claim` / `record` / `release` / `publish`（§8.4） |
| `tests/test_project_state.py` | 21 项测试：worktree 共享、并发认领、过期接管、修订/actor/token/worktree、document_sync、路径安全、关闭门禁、规则 A/B、phases、快照去 token、配置通用化、legacy schema 迁移 |
| `scripts/sync_control_board.py` | L2 生成视图：`--init` / `--apply` / `--check`；默认读 `.project-state/project_status.json`，回退 `.project-state/tasks.json` |
| `tests/test_sync_control_board.py` | 11 项测试：渲染、幂等、漂移、缺标记、标记残缺、重复标记、init、非法事实源、CRLF 保留、project_state 快照字段、默认事实源优先/回退 |
| `templates/pre-commit` | 提交钩子模板（apply → check → 按需 `git add`） |
| `templates/pre-commit-project-state` | 可选：提交前跑 `project_state.py validate` |
| `templates/control-board-ci.yml` | GitHub Actions 兜底模板 |
| `templates/AGENTS.project-state.md` | AGENTS.md 协议片段（协议 + 任务收尾第 5 步 + 优先阅读） |
| `references/project-state.md`、`references/project-state-output-format.md` | §8.4 协议完整说明与 §8.6 输出规范 |

事实源最小契约（JSON）：

- **有 `project_state.py` 的项目**：运行 `publish`，产物 `.project-state/project_status.json` 就是 registry 形状的快照（`claims` 已清空、不含 token、`tasks[].acceptance` 是 fact 对象）。`sync_control_board.py` 可直接读；若要 CI 检查，把这份快照纳入版本库。
- **无 `project_state.py` 的项目**：可沿用旧的最小格式 `.project-state/tasks.json`：

```json
{
  "tasks": [
    {
      "id": "TASK-A-001",
      "title": "示例任务",
      "state": "in_progress",
      "acceptance": "待确认",
      "phases": [
        {"name": "设计", "state": "done"},
        {"name": "实现", "state": "in_progress"}
      ],
      "next_step": "补测试",
      "closed_at": "2026-12-10"
    }
  ]
}
```

- `state` 取 §8.4.3 的新词表（含 `pending_sync` / `superseded`）；`not_applicable` 归入「已关闭」计数；旧 `pending` 自动视同 `planned`。
- `acceptance` 可以是字符串，也可以是 `{status: ...}` fact 对象（显示为中文标签；缺省/未知显示 `?`）。
- 阶段 `state` 取 `pending / in_progress / done / blocked / not_applicable`；`completed` 视同 `done`。
- `acceptance`、`next_step`、`closed_at`、`phases` 可省略；未知字段忽略；id 重复或枚举非法直接退出 1。
- 默认事实源优先 `.project-state/project_status.json`，不存在回退 `.project-state/tasks.json`；也可用 `--source` 指定。`--check` 永不写文件。

接入步骤：

```bash
python3 scripts/sync_control_board.py --init     # 插标记（幂等；检测到手工表会告警）
python3 scripts/sync_control_board.py --apply    # 生成
python3 scripts/sync_control_board.py --check    # 断言；返回 0 再接钩子

mkdir -p .githooks
cp templates/pre-commit .githooks/pre-commit
chmod +x .githooks/pre-commit
git config core.hooksPath .githooks              # 每个 clone 执行一次

cp templates/control-board-ci.yml .github/workflows/control-board.yml
```

边界说明：

- `--init` 只负责把标记放进去，**不会替你删手工表**——工具判断不了哪张是旧视图；检测到「当前任务状态」小节或 `| 任务 |` 表会告警，仍需人工删除（坑 1）。
- CI 只有在事实源随仓库提交时才读得到。权威注册表只在 common-dir 时，CI 会因找不到文件而失败；用 `project_state.py` 的项目应 `publish` 后把 `.project-state/project_status.json` 纳入版本库再开 CI `--check`。若连快照也不提交，则**不加 CI 的 `--check` 步骤**，只依赖提交钩子，并把这个例外写进变更日志。
- 参考实现按 JSON 契约工作；项目事实源是 YAML/数据库时，写一个薄适配层输出同样的 JSON 即可，不要改脚本里的渲染逻辑。

**实测效果（供参考，不作为承诺）**：任务可见性从 10/27（17 个从未出现）提升到 27/27；提交时自动重建 + 断言；结构被改坏时提交被阻止；CI 门禁可发现绕过钩子的情况。

---

## 九、实施检查清单

- [ ] `.obsidian-vault/` 目录已创建，至少 6 个文件
- [ ] `00-入口.md` 含项目定位 + 按任务导航 + （多对话）`00-总控` 导航
- [ ] 【v2】多对话/跨会话已建 `00-总控.md`、`10-规划/交接文档.md`
- [ ] 指令文件（或 `00-使用与更新指南.md`）已写入「缺项即停止」的停止条件（§六）
- [ ] 有部署/交付动作的项目已建发布证据链字段（§8.5）；无则显式说明不需要
- [ ] 多对话并行项目已接 §8.4（`scripts/project_state.py`、`.project-state.json` 配置：`init` / `validate` 通过，收尾按 `claim` / `record`）；不接的项目已说明理由
- [ ] `templates/AGENTS.project-state.md` 的协议、任务收尾第 5 步与优先阅读条目已接入项目指令文件
- [ ] `project_state.py validate` 已进提交钩子（或说明为何不接）；已演练一次规则/门禁失败路径并留档
- [ ] 若用 §8.7 或 CI：已 `publish` 快照 `.project-state/project_status.json` 并纳入版本库；权威注册表（含 token）未入库
- [ ] 有任务登记工具的项目已验证「总控查询输出」符合 §8.6：六段结构、先汇总后明细、进行中/阻塞/待处理在前、`phases` 全量、未知标 `?`
- [ ] 有机器可读任务源的项目已接 §8.7：总控内为 `PROJECT-STATE` 标记块，旧手工任务表已删除（不得两张表并存）
- [ ] `--apply` + `--check` 已进提交钩子，`--check` 已进 CI；缺标记时失败关闭（exit 1）
- [ ] 已演练「块内漂移」与「删除标记」两条失败路径，输出已留档
- [ ] 任务少/单维护者等不适用场景已显式说明「不接 §8.7」及理由
- [ ] `00-使用与更新指南.md` 含「开始/结束」两段 + 验证结果 + 遗留项 + 最终回复说明
- [ ] `90-日志/变更日志.md` 已写初始条目（四要素 + 状态层级）
- [ ] 项目指令文件已配置（指向 vault，含 Git 约定）
- [ ] 已选定 vault 入库策略（§7.1）并写进 `.gitignore` 与 ADR
- [ ] Git 已初始化，默认分支 `main`，已完成首次提交（身份真实，不虚构）
- [ ] `[[链接]]` 指向的文件确实存在（且唯一，不指向目录）
- [ ] `{{占位符}}` 已全部替换
- [ ] 源文档未被修改或删除
- [ ] 用户已知 vault 位置、可选 Obsidian 打开方式、vault 是否入库、换机注意事项
