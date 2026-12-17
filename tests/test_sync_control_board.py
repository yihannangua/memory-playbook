# -*- coding: utf-8 -*-
"""sync_control_board.py 的最小测试集（memory-playbook §8.7.4 的四项 + 五项加固）。

运行：python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "sync_control_board", ROOT / "scripts" / "sync_control_board.py"
)
assert SPEC and SPEC.loader
scb = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(scb)

BEGIN = scb.BEGIN_TEXT
END = scb.END_TEXT


def tasks_fixture() -> list[dict]:
    return [
        {
            "id": "TASK-B-002",
            "title": "待处理任务",
            "state": "planned",
            "acceptance": "未开始",
            "phases": [{"name": "调研", "state": "pending"}],
            "next_step": "等待排期",
        },
        {
            "id": "TASK-A-001",
            "title": "进行中任务",
            "state": "in_progress",
            "acceptance": "待确认",
            "phases": [
                {"name": "设计", "state": "done"},
                {"name": "实现", "state": "in_progress"},
                {"name": "验收", "state": "pending"},
            ],
            "next_step": "补测试",
        },
        {
            "id": "TASK-C-002",
            "title": "已关闭任务二",
            "state": "closed",
            "acceptance": "通过",
            "closed_at": "2026-12-02",
        },
        {
            "id": "TASK-C-001",
            "title": "已关闭任务一",
            "state": "closed",
            "acceptance": "通过",
            "closed_at": "2026-12-01",
        },
        {
            "id": "TASK-D-001",
            "title": "不适用任务",
            "state": "not_applicable",
            "acceptance": "—",
            "closed_at": "2026-11-30",
        },
    ]


class BoardTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.source = self.dir / ".project-state" / "tasks.json"
        self.target = self.dir / ".obsidian-vault" / "00-总控.md"
        self.write_source(tasks_fixture())

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write_source(self, tasks: list[dict]) -> None:
        self.source.parent.mkdir(parents=True, exist_ok=True)
        self.source.write_text(json.dumps({"tasks": tasks}, ensure_ascii=False), encoding="utf-8")

    def write_target(self, text: str) -> None:
        self.target.parent.mkdir(parents=True, exist_ok=True)
        self.target.write_text(text, encoding="utf-8")

    def target_with_block(self) -> None:
        self.write_target(
            "# 总控\n\n手写背景，不动。\n\n"
            + BEGIN
            + "\n旧内容\n"
            + END
            + "\n\n手写日志，不动。\n"
        )

    def run_cli(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = scb.main(
                [*args, "--source", str(self.source), "--target", str(self.target)]
            )
        return code, out.getvalue(), err.getvalue()

    # 1. 渲染：未关闭与已关闭都在，计数正确，已关闭全列
    def test_render_includes_open_and_all_closed(self) -> None:
        self.target_with_block()
        code, _, _ = self.run_cli("--apply")
        self.assertEqual(code, 0)
        text = self.target.read_text(encoding="utf-8")
        self.assertIn("共 5 个任务：未关闭 2，已关闭 3", text)
        for task_id in ("TASK-A-001", "TASK-B-002", "TASK-C-001", "TASK-C-002", "TASK-D-001"):
            self.assertIn(task_id, text)
        self.assertIn("1/3", text)  # TASK-A-001 的阶段进度
        # 已关闭按 closed_at 倒序：C-002 在 C-001 之前
        self.assertLess(text.index("TASK-C-002"), text.index("TASK-C-001"))

    # 2. 幂等：连续 apply 两次，文件逐字节不变
    def test_apply_is_idempotent(self) -> None:
        self.target_with_block()
        self.assertEqual(self.run_cli("--apply")[0], 0)
        first = self.target.read_bytes()
        self.assertEqual(self.run_cli("--apply")[0], 0)
        self.assertEqual(self.target.read_bytes(), first)

    # 3. 漂移检出：块内改一行，--check 退出 1 且不写文件
    def test_check_detects_drift_without_writing(self) -> None:
        self.target_with_block()
        self.assertEqual(self.run_cli("--apply")[0], 0)
        drifted = self.target.read_text(encoding="utf-8").replace("进行中任务", "被手改的任务")
        self.write_target(drifted)
        before = self.target.read_bytes()
        code, _, err = self.run_cli("--check")
        self.assertEqual(code, 1)
        self.assertIn("漂移", err)
        self.assertEqual(self.target.read_bytes(), before)

    # 4. 缺标记失败关闭：apply / check 都退出 1，且不写文件
    def test_missing_marker_fails_closed(self) -> None:
        self.write_target("# 总控\n\n没有标记。\n")
        before = self.target.read_bytes()
        for flag in ("--apply", "--check"):
            code, _, err = self.run_cli(flag)
            self.assertEqual(code, 1, flag)
            self.assertIn("缺少状态块标记", err, flag)
            self.assertEqual(self.target.read_bytes(), before, flag)

    # 5. 标记重复同样失败关闭
    def test_duplicate_marker_fails_closed(self) -> None:
        self.write_target(f"{BEGIN}\nA\n{END}\n{BEGIN}\nB\n{END}\n")
        code, _, err = self.run_cli("--apply")
        self.assertEqual(code, 1)
        self.assertIn("BEGIN 出现 2 次", err)

    # 6. 标记残缺（只剩 BEGIN）失败关闭，错误信息点名缺哪个
    def test_incomplete_marker_fails_closed(self) -> None:
        self.write_target(f"{BEGIN}\nA\n")
        before = self.target.read_bytes()
        code, _, err = self.run_cli("--apply")
        self.assertEqual(code, 1)
        self.assertIn("缺少 END", err)
        self.assertEqual(self.target.read_bytes(), before)

    # 7. init：建标记、保留手写内容、可重复执行
    def test_init_inserts_markers_and_is_idempotent(self) -> None:
        self.write_target("# 总控\n\n手写背景。\n")
        self.assertEqual(self.run_cli("--init")[0], 0)
        text = self.target.read_text(encoding="utf-8")
        self.assertEqual(text.count(BEGIN), 1)
        self.assertEqual(text.count(END), 1)
        self.assertIn("手写背景。", text)
        self.assertIn("共 5 个任务：未关闭 2，已关闭 3", text)
        first = self.target.read_bytes()
        self.assertEqual(self.run_cli("--init")[0], 0)
        self.assertEqual(self.target.read_bytes(), first)

    # 8. 事实源非法：失败关闭，不污染目标文件
    def test_invalid_source_fails_closed(self) -> None:
        self.target_with_block()
        before = self.target.read_bytes()
        self.write_source([{"id": "TASK-X", "state": "unknown"}])
        code, _, err = self.run_cli("--apply")
        self.assertEqual(code, 1)
        self.assertIn("state 非法", err)
        self.assertEqual(self.target.read_bytes(), before)


    # 9. CRLF 文件：换行符不被归一化，重复 apply 仍幂等
    def test_crlf_preserved(self) -> None:
        self.write_target(
            "# 总控\r\n\r\n手写\r\n\r\n" + BEGIN + "\r\n旧内容\r\n" + END + "\r\n"
        )
        self.assertEqual(self.run_cli("--apply")[0], 0)
        data = self.target.read_bytes()
        self.assertIn(b"\r\n", data)
        self.assertNotIn(b"\n", data.replace(b"\r\n", b""))
        first = data
        self.assertEqual(self.run_cli("--apply")[0], 0)
        self.assertEqual(self.target.read_bytes(), first)
        self.assertIn(b"\xe6\x89\x8b\xe5\x86\x99", self.target.read_bytes())  # 「手写」仍在

    # 10. project_state.py 的发布快照：acceptance 是 fact 对象，且含新增状态
    def test_project_state_snapshot_acceptance_object_and_states(self) -> None:
        self.target_with_block()
        registry = {
            "schema": "project_status_v1",
            "schema_version": 1,
            "revision": 3,
            "updated_at_utc": "2026-12-17T00:00:00Z",
            "claims": {},
            "tasks": [
                {
                    "id": "TASK-A-001",
                    "title": "进行中任务",
                    "state": "in_progress",
                    "acceptance": {"status": "in_progress"},
                    "phases": [
                        {"name": "设计", "state": "done"},
                        {"name": "实现", "state": "in_progress"},
                    ],
                },
                {
                    "id": "TASK-B-001",
                    "title": "待同步任务",
                    "state": "pending_sync",
                    "acceptance": {"status": "unknown"},
                    "phases": [{"name": "实现", "state": "done"}],
                },
                {
                    "id": "TASK-C-001",
                    "title": "已完成任务",
                    "state": "closed",
                    "acceptance": {"status": "passed"},
                    "closed_at": "2026-12-10",
                    "phases": [{"name": "实现", "state": "done"}],
                },
                {
                    "id": "TASK-C-002",
                    "title": "已取代任务",
                    "state": "superseded",
                    "acceptance": {"status": "not_applicable"},
                    "closed_at": "2026-12-09",
                },
            ],
            "audit": [],
        }
        self.source.write_text(
            json.dumps(registry, ensure_ascii=False), encoding="utf-8"
        )
        code, _, err = self.run_cli("--apply")
        self.assertEqual(code, 0, err)
        text = self.target.read_text(encoding="utf-8")
        self.assertIn("共 4 个任务：未关闭 2，已关闭 2", text)
        self.assertIn("📝 待同步", text)
        self.assertIn("➖ 已取代", text)
        self.assertIn("通过", text)
        self.assertIn("1/2", text)
        # 任务标题照常输出
        self.assertIn("待同步任务", text)

    # 11. 默认事实源优先 .project-state/project_status.json，缺失时回退 tasks.json
    def test_default_source_prefers_project_state_snapshot(self) -> None:
        self.source = self.dir / ".project-state" / "project_status.json"
        self.write_source(tasks_fixture())
        self.target_with_block()
        old_cwd = os.getcwd()
        try:
            os.chdir(self.dir)
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = scb.main(["--apply"])
        finally:
            os.chdir(old_cwd)
        self.assertEqual(code, 0, err.getvalue())
        self.assertIn("共 5 个任务：未关闭 2，已关闭 3", self.target.read_text(encoding="utf-8"))

        self.source = self.dir / ".project-state" / "tasks.json"
        self.write_source(tasks_fixture()[:1])
        (self.dir / ".project-state" / "project_status.json").unlink()
        try:
            os.chdir(self.dir)
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = scb.main(["--apply"])
        finally:
            os.chdir(old_cwd)
        self.assertEqual(code, 0, err.getvalue())
        self.assertIn("共 1 个任务：未关闭 1，已关闭 0", self.target.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
