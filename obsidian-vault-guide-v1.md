> 📖 本文件为入口索引，详细架构知识在 `.obsidian-vault/`，从 `00-入口.md` 开始按 [[链接]] 按需加载。
>
> 每次任务结束前，必须检查并更新 `.obsidian-vault/90-日志/变更日志.md`；若状态、架构、接口、命令或决策变化，也要同步更新对应笔记。

# Obsidian Vault — AI 项目知识库搭建指南

> 在任何项目中使用 Obsidian 双向链接 `[[link]]` + frontmatter + 模块化 markdown，为 AI 编程助手搭建结构化的项目长期记忆。
>
> 适配 Claude Code / Codex / Cursor / Copilot / Windsurf / Aider / 通用 agent。

---

## 核心设计

**vault 是什么**：项目根目录下的 `.obsidian-vault/`，里面是按主题拆分的 markdown 文件，通过 `[[双向链接]]` 织成知识网络。AI 编程助手每次任务时读取相关文件获取上下文，任务完成后更新状态。

**为什么不用一个大文件**：单个项目指令文件超过 200 行后 AI 难以快速定位。拆成 20-30 个小文件 + `[[链接]]` 导航，AI 只需读 2-3 个相关文件就能进入上下文。

**与 Obsidian 应用的关系**：vault 只是一堆 `.md` 文件，不需要安装 Obsidian。人类可选 Obsidian 打开看图视图和反向链接面板。

**给谁用的**：AI 编程助手是主要读者。人类通过 Obsidian 图视图鸟瞰项目全景。

## 各 AI 助手的接入方式

vault 是纯 markdown 文件目录，**任何 AI 助手都能用**——只要能读文件、写文件，就能操作 vault。

| AI 助手            | 项目指令文件                      | 如何让 AI 发现 vault                     |
| ------------------ | --------------------------------- | ---------------------------------------- |
| **Claude Code**    | `CLAUDE.md`                       | 写"详细上下文在 `.obsidian-vault/`"      |
| **Codex (OpenAI)** | `.codex.md` 或 `AGENTS.md`        | 同上，在指令文件中指向 vault             |
| **Cursor**         | `.cursorrules`                    | 在 rules 中指向 vault                    |
| **GitHub Copilot** | `.github/copilot-instructions.md` | 在 instructions 中指向 vault             |
| **Windsurf**       | `.windsurfrules`                  | 在 rules 中指向 vault                    |
| **Aider**          | `CONVENTIONS.md`                  | 在 conventions 中指向 vault              |
| **通用**           | `AGENTS.md`                       | 标准入口，任何支持项目级指令的助手都能读 |

### 通用的"让 AI 发现 vault"引导语

在项目指令文件中（无论叫什么名字），加这一段：

```markdown
> 📖 **项目知识库在 `.obsidian-vault/`**——按主题拆分的 markdown 文件，通过 [[链接]] 关联。
> 每次任务时：先读 `00-入口.md` 确定任务类型 → 读 1-3 个相关文件 → 沿 [[链接]] 按需追踪。
> 每次任务后：更新 `90-日志/变更日志.md`，状态变化时更新对应文件。
```

---

## 一、项目诊断（实施前必做）

搭建 vault 之前，分析以下内容：

1. **项目类型**：后端 API / 前端 SPA / 全栈 / CLI 工具 / 库 SDK / 移动端
2. **技术栈**：语言、框架、数据库、部署方式
3. **文档状况**：
   - 有项目指令文件吗？（CLAUDE.md / `.cursorrules` / `AGENTS.md` 等）→ 精简为入口索引
   - 有 `docs/` 吗？→ 提炼到 vault，源文档不动
   - 有持久记忆系统吗？→ 迁移到 vault 的 `50-记忆/`
   - 有测试/构建/部署命令吗？→ 收入 `60-命令速查/`
4. **开发流程**：常用命令、测试方式、部署流程

---

## 二、通用 Vault 模板

### 目录结构

```
.obsidian-vault/
├── 00-入口.md                     # 项目一句话 + 关键数字 + 按任务导航
├── 00-使用与更新指南.md           # AI 如何读/写此 vault
├── 10-规划/
│   ├── 当前状态.md                # Phase 进度 + 卡点 + 下一步
│   ├── 路线图.md                  # 版本/Phase 规划
│   └── 工作轨道.md                # 并行任务轨道（大型项目可选）
├── 20-架构/                       # 按实际模块调整
│   └── 架构概览.md
├── 30-接口/                       # API/CLI/库接口
│   └── 接口总览.md
├── 40-决策记录/                   # 架构决策记录 (ADR)
│   └── 架构决策模板.md
├── 50-记忆/                       # 用户偏好 + 项目约定
│   ├── 用户偏好.md
│   └── 项目约定.md
├── 60-命令速查/
│   ├── 常用命令.md
│   └── 测试命令.md
└── 90-日志/
    └── 变更日志.md
```

### 按项目类型适配

| 项目类型 | `20-架构/` 内容        | `30-接口/` 改名为 | 可省略的目录          |
| -------- | ---------------------- | ----------------- | --------------------- |
| 后端 API | 数据层、中间件、认证   | `30-API/`         | —                     |
| 前端 SPA | 组件树、状态管理、路由 | `30-路由/`        | —                     |
| 全栈     | 前端 + 后端各 1-2 文件 | `30-API/`         | —                     |
| CLI 工具 | 命令树、配置系统       | `30-命令/`        | `60-命令速查/` 可合并 |
| 库 SDK   | 公开 API、内部模块     | `30-公开API/`     | —                     |
| 移动端   | 页面导航、状态管理     | `30-导航/`        | —                     |

### 文件规范

每个文件遵循统一结构：

```markdown
---
tags: [标签]
updated: YYYY-MM-DD
---

# 标题

简短说明（1-2 句）。

## 核心内容

要点，用 `[[双向链接]]` 关联相关概念。

## 参考

- 源文档: `path/to/source`
- 相关: [[其他vault文件]]
```

规则：

- 一文件一主题，控制在 80-150 行
- frontmatter 中 `tags` 和 `updated` 必填
- `[[链接]]`：同目录用 `[[文件名]]`，跨目录用 `[[目录/文件名]]`
- 文件末尾标注源文档路径和相关文件链接

---

## 三、核心模板文件

### 00-入口.md

```markdown
---
tags: [入口, 概览]
updated: { { DATE } }
---

# {{PROJECT_NAME}}

{{ONE_LINE_DESCRIPTION}}

## 关键数字

| 指标     | 值             |
| -------- | -------------- |
| 当前版本 | {{VERSION}}    |
| 技术栈   | {{TECH_STACK}} |

## 按任务类型查找

| 我要做什么   | 先看这里                        |
| ------------ | ------------------------------- |
| 了解项目全貌 | [[当前状态]] → [[路线图]]       |
| 修 Bug       | [[架构概览]] → [[接口总览]]     |
| 新增功能     | [[当前状态]] → [[40-决策记录/]] |
| 跑测试       | [[测试命令]]                    |
| 了解偏好     | [[50-记忆/用户偏好]]            |

## 全局规则

{{HARD_RULES}}
```

### 00-使用与更新指南.md

```markdown
---
tags: [元, 规则]
updated: { { DATE } }
---

# Vault 使用与更新指南

## AI 使用规则

### 每次任务开始时

1. 先读项目指令文件（CLAUDE.md / AGENTS.md / .cursorrules 等）
2. 从中找到 vault 入口（"按任务类型查找"表）
3. 读取 1-3 个 vault 文件，沿 [[链接]] 按需追更多
4. 不要一次性全读——按任务范围按需加载

### 典型路径

修 Bug: 入口 → [[架构概览]] → [[接口总览]] → 对应模块
新增功能: 入口 → [[当前状态]] → [[40-决策记录/]] → 涉及模块
跑测试: 入口 → [[测试命令]]

## AI 更新规则

### 每次任务完成后必做

**`90-日志/变更日志.md`** — 追加一条（日期 + 变更摘要）

### 状态变化时

| 变了什么      | 更新什么                              |
| ------------- | ------------------------------------- |
| 卡点/进度     | `10-规划/当前状态.md`                 |
| 架构决策      | `40-决策记录/` 新增 + 更新 `20-架构/` |
| 接口/命令变化 | `30-接口/` 或 `60-命令速查/`          |
| Phase 切换    | `路线图.md`                           |

### 约束

- 不删源文档
- 不复制大段代码到 vault（vault 放"是什么、在哪、为什么"）
- 不过度更新（小 Bug 修复只写变更日志）

## 文件更新优先级

| 优先级  | 文件                         |  更新频率  |
| :-----: | ---------------------------- | :--------: |
| 🔴 每次 | `90-日志/变更日志.md`        |  每次任务  |
| 🟠 经常 | `10-规划/当前状态.md`        | 状态变化时 |
| 🟡 偶尔 | `00-入口.md`、`60-命令速查/` | 重大变化时 |
| 🟢 很少 | `20-架构/`、`40-决策记录/`   | 架构演进时 |
```

### ADR 模板（40-决策记录/）

```markdown
---
tags: [决策, ADR]
updated: { { DATE } }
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

### 变更日志模板（90-日志/）

```markdown
---
tags: [日志]
updated: { { DATE } }
---

# 变更日志

倒序排列，每次 AI 任务完成后追加。

## {{DATE}}

- **{{SUMMARY}}**
```

---

## 四、场景 A：全新项目

1. **诊断**：确认项目类型和技术栈，决定目录适配（参考 §二适配规则表）
2. **创建目录**：`mkdir -p .obsidian-vault/{10-规划,20-架构,30-接口,40-决策记录,50-记忆,60-命令速查,90-日志}`
3. **填充核心文件**：
   - `00-入口.md` — 从 README/project 配置提取
   - `00-使用与更新指南.md` — 用通用模板
   - `60-命令速查/常用命令.md` — 从 package.json/Makefile/CI 提取
   - `60-命令速查/测试命令.md` — 从测试配置提取
   - `90-日志/变更日志.md` — 初始条目
4. **占位其他文件**：内容少时先写骨架，后续任务逐步填充
5. **配置项目指令文件**：见 §六，让 AI 发现 vault
6. **加 `.gitignore`**：添加 `.obsidian-vault/`
7. **告知用户**：vault 位置 + 可选 Obsidian 打开

---

## 五、场景 B：已有项目改造

1. **盘点现有文档**：列出所有 `docs/`、指令文件、记忆文件
2. **映射到 vault**：架构文档 → `20-架构/`，API 规格 → `30-接口/`，计划 → `10-规划/`，记忆 → `50-记忆/`，命令 → `60-命令速查/`
3. **逐文件提炼**（不是复制粘贴）：
   - 每份源文档 → 1 个 vault 文件，80-150 行
   - 末尾标注源文档路径
   - 在相关概念间建立 `[[链接]]`
4. **创建核心文件**：`00-入口.md`、`00-使用与更新指南.md`、`90-日志/变更日志.md`
5. **精简项目指令文件**：见 §六
6. **加 `.gitignore`**

### 内容提炼原则

| 进 vault               | 不进 vault          |
| ---------------------- | ------------------- |
| 核心设计决策、模块职责 | 完整 DDL、大段代码  |
| 端点清单、认证方式     | 请求/响应 JSON 正文 |
| Phase 进度、优先级     | 详细任务编号列表    |
| 用户偏好、项目约定     | 单次临时记录        |
| 可复用命令             | 一次性调试命令      |

---

## 六、各 AI 助手的项目指令文件模板

无论哪个 AI 助手，项目指令文件都应精简为入口索引（50-80 行）。

### Claude Code（CLAUDE.md）

```markdown
# {{PROJECT_NAME}}

> {{ONE_LINE}}
>
> **项目知识库在 `.obsidian-vault/`，按需读取。使用规则见 `.obsidian-vault/00-使用与更新指南.md`。**

## 工具调用规则

{{KEEP_HARD_RULES}}

## 按任务类型查找

| 我要做什么 | 先读                                      |
| ---------- | ----------------------------------------- |
| 了解项目   | `.obsidian-vault/00-入口.md`              |
| 修 Bug     | `.obsidian-vault/20-架构/架构概览.md`     |
| 新功能     | `.obsidian-vault/10-规划/当前状态.md`     |
| 跑测试     | `.obsidian-vault/60-命令速查/测试命令.md` |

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

| Task               | Read First                                |
| ------------------ | ----------------------------------------- |
| Understand project | `.obsidian-vault/00-入口.md`              |
| Fix bugs           | `.obsidian-vault/20-架构/架构概览.md`     |
| New features       | `.obsidian-vault/10-规划/当前状态.md`     |
| Run tests          | `.obsidian-vault/60-命令速查/测试命令.md` |

## Core Rules

{{HARD_RULES}}
```

### Cursor（.cursorrules）

```markdown
# {{PROJECT_NAME}}

Always check `.obsidian-vault/00-入口.md` for task routing.
After each task, update `.obsidian-vault/90-日志/变更日志.md`.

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
- After task: append to `.obsidian-vault/90-日志/变更日志.md`

## Rules

{{HARD_RULES}}
```

### 通用（AGENTS.md — 适用于任何 agent）

```markdown
# AGENTS.md — {{PROJECT_NAME}}

> 📖 **Knowledge base**: `.obsidian-vault/` — markdown files with `[[wiki-links]]`.
> Read `00-入口.md` first. After each task, update `90-日志/变更日志.md`.

## Task → File Map

| Need to...              | Read                                      |
| ----------------------- | ----------------------------------------- |
| Understand project      | `.obsidian-vault/00-入口.md`              |
| See current status      | `.obsidian-vault/10-规划/当前状态.md`     |
| Understand architecture | `.obsidian-vault/20-架构/架构概览.md`     |
| Find API/interface docs | `.obsidian-vault/30-接口/接口总览.md`     |
| Run tests               | `.obsidian-vault/60-命令速查/测试命令.md` |

## Vault Update Rules

- **Every task**: append to `90-日志/变更日志.md`
- **Status changes**: update `10-规划/当前状态.md`
- **Architecture changes**: add ADR in `40-决策记录/` + update `20-架构/`
- **Don't**: delete source docs, copy code into vault, over-update for minor fixes
```

---

## 七、实施检查清单

- [ ] `.obsidian-vault/` 目录已创建，至少 6 个文件
- [ ] `00-入口.md` 包含项目定位 + 按任务类型导航
- [ ] `00-使用与更新指南.md` 已就位
- [ ] `90-日志/变更日志.md` 已写入初始条目
- [ ] 项目指令文件已配置（指向 vault）
- [ ] `.gitignore` 已添加 `.obsidian-vault/`
- [ ] `[[链接]]` 指向的文件确实存在
- [ ] `{{占位符}}` 已全部替换
- [ ] 源文档未被修改或删除
- [ ] 用户已知 vault 位置和可选 Obsidian 打开方式
