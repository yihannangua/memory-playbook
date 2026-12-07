# Memory Playbook · AI 项目记忆库

给 AI 编程助手用的**项目长期记忆规范**：在项目根目录建一个 `.obsidian-vault/`，把项目知识拆成 20–30 个小 markdown 文件，用 `[[双向链接]]` 连成网络。AI 每次任务只读 2–3 个相关文件就能进入上下文，干完活再写回——新对话不用你重新讲一遍项目。

纯文档型规范：不需要安装 Obsidian，任何能读写文件的 AI 助手（Claude Code / Codex / Cursor / Copilot / 通用 agent）都能用。

## 它解决什么

- 每次新开会话，AI 都要你从头交代背景、架构、进度、坑 → 现在读 vault 即可。
- 项目文档一大坨，AI 定位不到重点 → 拆成小文件 + 入口路由，按需加载。
- 任务"做完了"但说不清做到哪一步 → 状态分层（已编码/已测试/已合并/已部署/已验收）。
- 多对话、换电脑后接不上 → `00-总控.md` + 交接文档。

## 30 秒上手

把本仓库放到任意位置，然后在你自己的项目里对 AI 说：

> 用 `/path/to/这个仓库` 的 memory-playbook skill 初始化本项目。

它会按 [memory-playbook-guide.md](memory-playbook-guide.md) 建 `.obsidian-vault/`、写入口文件、配 Git 约定、跑检查清单。给人看的说明在 [使用指南.md](使用指南.md)。

## 文件

| 文件 | 用途 |
|------|------|
| [SKILL.md](SKILL.md) | 技能入口：触发条件、执行顺序、硬约束 |
| [memory-playbook-guide.md](memory-playbook-guide.md) | 完整规范（近千行），AI 的执行依据 |
| [使用指南.md](使用指南.md) | 给人看的 5 步上手 |
| [CHANGELOG.md](CHANGELOG.md) | 版本变更，老项目据此判断要不要升级 |
| [回收提示词.md](回收提示词.md) | 跨机器回收各项目本地化改进的提示词 |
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
