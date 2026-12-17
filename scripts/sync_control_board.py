#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sync_control_board.py — 让 00-总控.md 的任务区由事实源生成（memory-playbook §8.7）。

只改 `<!-- PROJECT-STATE:BEGIN -->` 与 `<!-- PROJECT-STATE:END -->` 之间的内容，
标记外的手写内容一律不动。标记缺失/重复/顺序颠倒时失败关闭（退出 1），绝不猜位置写入。

用法：
  python scripts/sync_control_board.py --init    # 首次接入：确保标记块存在（幂等）
  python scripts/sync_control_board.py --apply   # 读事实源，重建并写回（幂等）
  python scripts/sync_control_board.py --check   # 只比对不写，漂移则退出 1

默认路径：事实源 .project-state/project_status.json（project_state.py 的发布快照），
找不到时回退到 .project-state/tasks.json；目标 .obsidian-vault/00-总控.md。
只依赖 Python 3 标准库；退出码 0 成功，1 结构错误 / 事实源非法 / 漂移。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

BEGIN_TEXT = "<!-- PROJECT-STATE:BEGIN 由脚本生成，手改会被覆盖 -->"
END_TEXT = "<!-- PROJECT-STATE:END -->"
DEFAULT_SOURCE = ".project-state/project_status.json"
LEGACY_SOURCE = ".project-state/tasks.json"
DEFAULT_TARGET = ".obsidian-vault/00-总控.md"

BEGIN_RE = re.compile(r"^\s*<!--\s*PROJECT-STATE:BEGIN\b.*-->\s*$")
END_RE = re.compile(r"^\s*<!--\s*PROJECT-STATE:END\s*-->\s*$")

STATE_META = {
    "in_progress": ("🔄", "进行中"),
    "pending_sync": ("📝", "待同步"),
    "awaiting_confirmation": ("⏳", "待确认"),
    "blocked": ("⛔", "受阻"),
    "planned": ("📋", "待处理"),
    "closed": ("✅", "已完成"),
    "superseded": ("➖", "已取代"),
    "not_applicable": ("➖", "不适用"),
}
OPEN_ORDER = {
    "in_progress": 0,
    "pending_sync": 1,
    "awaiting_confirmation": 2,
    "blocked": 3,
    "planned": 4,
}
CLOSED_STATES = ("closed", "superseded", "not_applicable")

PHASE_META = {
    "done": ("✔", "完成"),
    "in_progress": ("🔄", "进行中"),
    "pending": ("⏳", "待开始"),
    "blocked": ("⛔", "受阻"),
    "not_applicable": ("➖", "不适用"),
}
STATE_ALIASES = {"pending": "planned"}
PHASE_ALIASES = {"completed": "done", "todo": "pending"}
ACCEPTANCE_LABELS = {
    "unknown": "?",
    "planned": "计划中",
    "in_progress": "进行中",
    "passed": "通过",
    "failed": "未通过",
    "blocked": "受阻",
    "not_applicable": "不适用",
    "stale": "过期",
}


class BoardError(Exception):
    """可预期的失败：打印原因后以退出码 1 结束。"""


def _cell(value: object) -> str:
    text = "" if value is None else str(value)
    text = " ".join(text.split())
    text = text.replace("|", "\\|")
    return text or "—"


def _progress(task: dict) -> str:
    relevant = [p for p in task["phases"] if p["state"] != "not_applicable"]
    if not relevant:
        return "—"
    done = sum(1 for p in relevant if p["state"] == "done")
    return f"{done}/{len(relevant)}"


def _acceptance_text(task: dict) -> str:
    """同时兼容旧版字符串 acceptance 与 project_state.py 的 fact 对象。"""
    value = task.get("acceptance")
    if isinstance(value, dict):
        status = str(value.get("status") or "").strip()
        return ACCEPTANCE_LABELS.get(status, status or "?")
    if value is None:
        return "?"
    text = str(value).strip()
    return text or "?"


def load_tasks(source: Path) -> list[dict]:
    """读取并校验事实源；任何非法数据都失败关闭，不做猜测性修补。"""
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise BoardError(f"事实源不存在：{source}") from None
    except json.JSONDecodeError as exc:
        raise BoardError(
            f"事实源不是合法 JSON：{source}（第 {exc.lineno} 行：{exc.msg}）"
        ) from None

    if isinstance(raw, dict):
        tasks = raw.get("tasks")
    elif isinstance(raw, list):
        tasks = raw
    else:
        raise BoardError("事实源顶层必须是对象（含 tasks 数组）或数组")

    if not isinstance(tasks, list):
        raise BoardError("事实源缺少 tasks 数组")

    normalized: list[dict] = []
    seen: set[str] = set()
    for index, item in enumerate(tasks, start=1):
        if not isinstance(item, dict):
            raise BoardError(f"第 {index} 条任务不是对象")

        task_id = str(item.get("id") or "").strip()
        if not task_id:
            raise BoardError(f"第 {index} 条任务缺少 id")
        if task_id in seen:
            raise BoardError(f"任务 id 重复：{task_id}")
        seen.add(task_id)

        state = str(item.get("state") or "").strip()
        state = STATE_ALIASES.get(state, state)
        if state not in STATE_META:
            raise BoardError(
                f"任务 {task_id} 的 state 非法：{state!r}（允许：{', '.join(STATE_META)}）"
            )

        raw_phases = item.get("phases") or []
        if not isinstance(raw_phases, list):
            raise BoardError(f"任务 {task_id} 的 phases 必须是数组")
        phases: list[dict] = []
        for p_index, phase in enumerate(raw_phases, start=1):
            if not isinstance(phase, dict):
                raise BoardError(f"任务 {task_id} 第 {p_index} 个阶段不是对象")
            name = str(phase.get("name") or "").strip()
            if not name:
                raise BoardError(f"任务 {task_id} 第 {p_index} 个阶段缺少 name")
            p_state = str(phase.get("state") or "pending").strip()
            p_state = PHASE_ALIASES.get(p_state, p_state)
            if p_state not in PHASE_META:
                raise BoardError(
                    f"任务 {task_id} 阶段 {name!r} 的 state 非法：{p_state!r}"
                    f"（允许：{', '.join(PHASE_META)}）"
                )
            phases.append({"name": name, "state": p_state})

        normalized.append(
            {
                "id": task_id,
                "title": str(item.get("title") or task_id).strip(),
                "state": state,
                "acceptance": _acceptance_text(item),
                "phases": phases,
                "next_step": str(item.get("next_step") or "").strip(),
                "closed_at": str(item.get("closed_at") or "").strip(),
            }
        )
    return normalized


def render(tasks: list[dict]) -> str:
    """把任务渲染成总控块内容；输出确定，保证 --apply 幂等。"""
    open_tasks = sorted(
        (t for t in tasks if t["state"] not in CLOSED_STATES),
        key=lambda t: (OPEN_ORDER.get(t["state"], 9), t["id"]),
    )
    closed_tasks = sorted(
        (t for t in tasks if t["state"] in CLOSED_STATES),
        key=lambda t: t["id"],
    )
    closed_tasks = sorted(closed_tasks, key=lambda t: t["closed_at"], reverse=True)

    lines: list[str] = []
    lines.append(
        f"共 {len(tasks)} 个任务：未关闭 {len(open_tasks)}，已关闭 {len(closed_tasks)}"
    )
    lines.append("")

    lines.append("## 未关闭任务")
    lines.append("")
    if open_tasks:
        lines.append("| 任务 ID | 标题 | 状态 | 验收状态 | 阶段进度 | 下一步摘要 |")
        lines.append("|---|---|---|---|---|---|")
        for task in open_tasks:
            icon, label = STATE_META[task["state"]]
            lines.append(
                f"| {_cell(task['id'])} | {_cell(task['title'])} | {icon} {label} "
                f"| {_cell(task['acceptance'])} | {_cell(_progress(task))} "
                f"| {_cell(task['next_step'])} |"
            )
    else:
        lines.append("（无）")
    lines.append("")

    lines.append("## 已关闭任务（全部列出）")
    lines.append("")
    if closed_tasks:
        lines.append("| 任务 ID | 标题 | 状态 | 验收状态 | 阶段进度 |")
        lines.append("|---|---|---|---|---|")
        for task in closed_tasks:
            icon, label = STATE_META[task["state"]]
            lines.append(
                f"| {_cell(task['id'])} | {_cell(task['title'])} | {icon} {label} "
                f"| {_cell(task['acceptance'])} | {_cell(_progress(task))} |"
            )
    else:
        lines.append("（无）")

    return "\n".join(lines) + "\n"


def _newline(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def _read_text(path: Path) -> str:
    """按原样读取，不做换行符归一化（保留 CRLF，避免整文件 diff）。"""
    with path.open("r", encoding="utf-8", newline="") as handle:
        return handle.read()


def _split_block(text: str) -> tuple[int, int, list[str]] | None:
    """定位标记行；没有标记返回 None，结构异常直接失败关闭。"""
    lines = text.splitlines(keepends=True)
    begins = [i for i, line in enumerate(lines) if BEGIN_RE.match(line.rstrip("\r\n"))]
    ends = [i for i, line in enumerate(lines) if END_RE.match(line.rstrip("\r\n"))]

    if not begins and not ends:
        return None
    if len(begins) == 1 and not ends:
        raise BoardError("状态块标记不完整：缺少 END 标记")
    if not begins and len(ends) == 1:
        raise BoardError("状态块标记不完整：缺少 BEGIN 标记")
    if len(begins) != 1:
        raise BoardError(f"状态块标记异常：BEGIN 出现 {len(begins)} 次，应恰好 1 次")
    if len(ends) != 1:
        raise BoardError(f"状态块标记异常：END 出现 {len(ends)} 次，应恰好 1 次")
    if ends[0] < begins[0]:
        raise BoardError("状态块标记顺序颠倒：END 出现在 BEGIN 之前")
    return begins[0], ends[0], lines


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".control-board-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _has_manual_table(text: str) -> bool:
    for line in text.splitlines():
        if re.match(r"^\s*\|\s*任务\s*\|", line):
            return True
        if re.match(r"^#{1,6}\s*当前任务状态", line):
            return True
    return False


def cmd_apply(source: Path, target: Path) -> int:
    tasks = load_tasks(source)
    try:
        text = _read_text(target)
    except FileNotFoundError:
        raise BoardError(f"目标文件不存在：{target}（先运行 --init）") from None

    block = _split_block(text)
    if block is None:
        raise BoardError(f"缺少状态块标记：{target}（先运行 --init）")
    begin, end, lines = block

    content = render(tasks).replace("\n", _newline(text))
    new_text = "".join(lines[: begin + 1]) + content + "".join(lines[end:])
    if new_text == text:
        print(f"已是最新：{target}")
        return 0
    _atomic_write(target, new_text)
    print(f"已重建：{target}")
    return 0


def cmd_check(source: Path, target: Path) -> int:
    tasks = load_tasks(source)
    try:
        text = _read_text(target)
    except FileNotFoundError:
        raise BoardError(f"目标文件不存在：{target}（先运行 --init）") from None

    block = _split_block(text)
    if block is None:
        raise BoardError(f"缺少状态块标记：{target}（先运行 --init）")
    begin, end, lines = block

    expected = render(tasks).replace("\n", _newline(text))
    actual = "".join(lines[begin + 1 : end])
    if actual == expected:
        print(f"一致：{target}")
        return 0

    print(f"漂移：{target} 的状态块与事实源不一致，请运行 --apply 重建", file=sys.stderr)
    return 1


def cmd_init(source: Path, target: Path) -> int:
    tasks = load_tasks(source)
    nl = "\n"

    if target.exists():
        text = _read_text(target)
        nl = _newline(text)
        block = _split_block(text)
        if block is not None:
            begin, end, lines = block
            content = render(tasks).replace("\n", nl)
            new_text = "".join(lines[: begin + 1]) + content + "".join(lines[end:])
            if new_text != text:
                _atomic_write(target, new_text)
                print(f"标记块已存在，已按事实源重建：{target}")
            else:
                print(f"标记块已存在且内容最新：{target}")
            return 0
        manual = _has_manual_table(text)
    else:
        text = (
            "# 跨对话任务总控\n\n"
            "多对话 / 跨会话对齐用。任务状态由脚本生成，不要手改标记块内的内容。\n\n"
        )
        manual = False

    if manual:
        print(
            f"警告：{target} 里检测到手工任务表或「当前任务状态」小节，"
            "请删除，只保留生成块（§8.7 坑 1：第二事实源）",
            file=sys.stderr,
        )

    if not text.endswith(nl):
        text += nl
    if not text.endswith(nl + nl):
        text += nl

    content = render(tasks).replace("\n", nl)
    addition = (
        "## 任务状态（自动生成）" + nl
        + nl
        + BEGIN_TEXT + nl
        + content
        + END_TEXT + nl
    )
    _atomic_write(target, text + addition)
    print(f"已接入：{target}（已插入 PROJECT-STATE 标记块）")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="让 00-总控.md 的任务区由机器事实源生成（memory-playbook §8.7）。"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--init", action="store_true", help="首次接入：确保标记块存在（幂等）")
    group.add_argument("--apply", action="store_true", help="重建并写回标记块（幂等）")
    group.add_argument("--check", action="store_true", help="只比对不写，漂移则退出 1")
    parser.add_argument(
        "--source",
        default=None,
        help=(
            f"事实源路径（默认 {DEFAULT_SOURCE}；"
            f"不存在时回退到 {LEGACY_SOURCE}）"
        ),
    )
    parser.add_argument("--target", default=DEFAULT_TARGET, help=f"总控路径（默认 {DEFAULT_TARGET}）")
    args = parser.parse_args(argv)

    if args.source:
        source = Path(args.source).expanduser()
    elif Path(DEFAULT_SOURCE).is_file():
        source = Path(DEFAULT_SOURCE)
    elif Path(LEGACY_SOURCE).is_file():
        source = Path(LEGACY_SOURCE)
    else:
        source = Path(DEFAULT_SOURCE)
    target = Path(args.target).expanduser()
    try:
        if args.init:
            return cmd_init(source, target)
        if args.apply:
            return cmd_apply(source, target)
        return cmd_check(source, target)
    except BoardError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
