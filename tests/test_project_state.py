# -*- coding: utf-8 -*-
"""project_state.py 测试集（memory-playbook §8.4）。

运行：python3 -m unittest discover -s tests -v

覆盖：init、linked worktree 共享、并发认领、过期租约接管、修订/actor/token/
worktree 校验、document_sync 基线、路径安全、快照去 token、phases 与关闭门禁、
规则 A/B、可配置 schema/env/components/task-id、legacy schema 迁移。
"""

from __future__ import annotations

import contextlib
import copy
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "project_state", ROOT / "scripts" / "project_state.py"
)
assert SPEC and SPEC.loader
ps = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ps)

SCRIPT = ROOT / "scripts" / "project_state.py"


class ProjectStateTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name).resolve()
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "Test")
        self.write("docs/guide.md", "# guide\n")
        self.git("add", ".")
        self.git("commit", "-qm", "initial")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    # ---- 基础工具 ----

    def git(self, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
        proc = subprocess.run(
            ["git", "-C", str(cwd or self.repo), *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if proc.returncode != 0:
            self.fail(f"git {' '.join(args)} 失败：{proc.stderr}")
        return proc

    def write(self, rel: str, content: str) -> None:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def add_worktree(self, name: str = "wt2") -> Path:
        path = self.base / name
        self.git("worktree", "add", "-q", "-b", name, str(path))
        return path

    def cli(
        self, *args: str, repo: Path | None = None
    ) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ps.main([*args, "--repo", str(repo or self.repo)])
        return code, out.getvalue(), err.getvalue()

    def cli_json(self, *args: str, repo: Path | None = None) -> dict:
        code, out, err = self.cli(*args, repo=repo)
        if code != 0:
            self.fail(f"命令失败（{code}）：{args}\n{err}\n{out}")
        return json.loads(out)

    def state_path(self) -> Path:
        _, common = ps.resolve_repo(str(self.repo))
        return common / ps.STATE_DIR_NAME / ps.STATE_FILE_NAME

    def read_registry(self) -> dict:
        return json.loads(self.state_path().read_text(encoding="utf-8"))

    def write_registry(self, registry: dict) -> None:
        self.state_path().write_text(
            json.dumps(registry, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    def task_data(self, task_id: str = "TASK-001", **overrides: object) -> dict:
        data = {
            "id": task_id,
            "title": "测试任务",
            "phase": "阶段一",
            "scope": "只验证协议",
            "state": "in_progress",
            "next_step": "继续",
            "affected_docs": ["docs/guide.md"],
        }
        data.update(overrides)
        return data

    def add_task(self, task_id: str = "TASK-001", **overrides: object) -> dict:
        return self.cli_json(
            "add",
            "--data",
            json.dumps(self.task_data(task_id, **overrides), ensure_ascii=False),
            "--actor",
            "alice",
        )

    def claim(
        self,
        task_id: str = "TASK-001",
        actor: str = "alice",
        revision: int = 1,
        repo: Path | None = None,
    ) -> dict:
        return self.cli_json(
            "claim",
            "--task-id",
            task_id,
            "--ttl-minutes",
            "30",
            "--expected-task-revision",
            str(revision),
            "--actor",
            actor,
            repo=repo,
        )

    def record(
        self,
        token: str,
        data: dict,
        *,
        task_id: str = "TASK-001",
        actor: str = "alice",
        revision: int = 1,
        repo: Path | None = None,
        expect_ok: bool = True,
    ) -> tuple[int, str, str]:
        code, out, err = self.cli(
            "record",
            "--task-id",
            task_id,
            "--token",
            token,
            "--expected-task-revision",
            str(revision),
            "--data",
            json.dumps(data, ensure_ascii=False),
            "--actor",
            actor,
            repo=repo,
        )
        if expect_ok and code != 0:
            self.fail(f"record 失败：{err}")
        return code, out, err

    def expire_claim(self, task_id: str = "TASK-001") -> None:
        registry = self.read_registry()
        claims = registry.get("claims", {})
        self.assertIn(task_id, claims)
        claims[task_id]["claimed_at_utc"] = "1999-12-31T23:00:00Z"
        claims[task_id]["expires_at_utc"] = "2000-01-01T00:00:00Z"
        self.write_registry(registry)

    # ---- 基础生命周期 ----

    def test_init_is_idempotent_and_refuses_overwrite(self) -> None:
        # 全局选项放在子命令之前也应可用
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ps.main(["--repo", str(self.repo), "init"])
        self.assertEqual(code, 0, err.getvalue())
        before = self.state_path().read_bytes()
        # 重复 init：不改变任何内容（幂等），并明确报错拒绝覆盖。
        code2, _, err2 = self.cli("init")
        self.assertEqual(code2, 1)
        self.assertIn("拒绝覆盖", err2)
        self.assertEqual(self.state_path().read_bytes(), before)
        result = self.cli_json("validate")
        self.assertEqual(result["task_count"], 0)
        self.assertEqual(result["registry_revision"], 0)
        self.assertEqual(self.read_registry()["schema"], "project_status_v1")

    def test_full_lifecycle_and_close_gate_success(self) -> None:
        self.cli_json("init")
        self.add_task(
            phases=[
                {"name": "设计", "state": "done"},
                {"name": "实现", "state": "in_progress"},
            ]
        )
        claim = self.claim()
        token = claim["token"]
        self.assertEqual(claim["task_revision"], 1)

        # 关闭前必须是必需文档 pending，先同步
        self.write("docs/guide.md", "# guide\nchanged\n")
        result = self.cli_json(
            "record",
            "--task-id",
            "TASK-001",
            "--token",
            token,
            "--expected-task-revision",
            "1",
            "--actor",
            "alice",
            "--data",
            json.dumps(
                {
                    "document_sync": [
                        {"path": "docs/guide.md", "sync_state": "updated"}
                    ],
                },
                ensure_ascii=False,
            ),
        )
        self.assertEqual(result["task_revision"], 2)
        result = self.cli_json(
            "record",
            "--task-id",
            "TASK-001",
            "--token",
            token,
            "--expected-task-revision",
            "2",
            "--actor",
            "alice",
            "--data",
            json.dumps(
                {
                    "state": "closed",
                    "acceptance": {
                        "status": "passed",
                        "evidence": ["docs/guide.md"],
                        "observed_at_utc": "2026-12-17T00:00:00Z",
                    },
                    "phases": [
                        {"name": "设计", "state": "done"},
                        {"name": "实现", "state": "done"},
                    ],
                },
                ensure_ascii=False,
            ),
        )
        self.assertEqual(result["state"], "closed")
        self.assertTrue(result["claim_released"])
        self.assertIsNone(result["lease_expires_at_utc"])
        validated = self.cli_json("validate")
        self.assertEqual(validated["task_count"], 1)
        self.assertEqual(validated["registry_revision"], 4)
        # 终态不可再 claim
        code, _, err = self.cli(
            "claim",
            "--task-id",
            "TASK-001",
            "--ttl-minutes",
            "30",
            "--expected-task-revision",
            "3",
            "--actor",
            "alice",
        )
        self.assertEqual(code, 1)
        self.assertIn("终态", err)

    # ---- 并发、租约、修订与身份 ----

    def test_linked_worktree_shares_state_and_expired_claim_takeover(self) -> None:
        self.cli_json("init")
        self.add_task()
        first = self.claim(actor="alice")
        wt2 = self.add_worktree()

        # 同一个 common-dir：第二个 worktree 看到的仍是已认领状态
        code, _, err = self.cli(
            "claim",
            "--task-id",
            "TASK-001",
            "--ttl-minutes",
            "30",
            "--expected-task-revision",
            "1",
            "--actor",
            "bob",
            repo=wt2,
        )
        self.assertEqual(code, 1)
        self.assertIn("已被", err)

        self.expire_claim()
        # 过期租约可被接管，任务修订号不变
        second = self.claim(actor="bob", repo=wt2)
        self.assertEqual(second["task_revision"], 1)
        self.assertTrue(second["took_over_expired_claim"])
        self.assertNotEqual(first["token"], second["token"])

        # 旧 token 失效
        code, _, err = self.record(
            first["token"], {"blocker": "legacy"}, expect_ok=False
        )
        self.assertEqual(code, 1)
        self.assertIn("token 无效", err)

        # 新 token 在别的 worktree 使用会被 worktree 校验拦住
        code, _, err = self.record(
            second["token"], {"blocker": "x"}, actor="bob", expect_ok=False
        )
        self.assertEqual(code, 1)
        self.assertIn("worktree 与认领不匹配", err)

        # 在认领所在 worktree 可更新
        code, out, err = self.record(
            second["token"],
            {"blocker": "x"},
            repo=wt2,
            actor="bob",
            expect_ok=False,
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["task_revision"], 2)
        self.assertEqual(self.cli_json("validate")["task_count"], 1)

    def test_concurrent_claim_only_one_succeeds(self) -> None:
        self.cli_json("init")
        self.add_task()
        wt2 = self.add_worktree()
        commands = [
            [
                sys.executable,
                str(SCRIPT),
                "claim",
                "--task-id",
                "TASK-001",
                "--ttl-minutes",
                "30",
                "--expected-task-revision",
                "1",
                "--actor",
                actor,
                "--repo",
                str(repo),
            ]
            for actor, repo in (("alice", self.repo), ("bob", wt2))
        ]
        procs = [
            subprocess.Popen(
                cmd,
                cwd=str(self.repo),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for cmd in commands
        ]
        results = [proc.communicate() for proc in procs]
        codes = [proc.returncode for proc in procs]
        self.assertEqual(sorted(codes), [0, 1], results)
        combined_err = "".join(stderr for _, stderr in results)
        self.assertIn("已被", combined_err)
        # 只有一个 claim 生效
        self.assertEqual(len(self.read_registry()["claims"]), 1)
        self.cli_json("validate")

    def test_old_revision_wrong_actor_and_wrong_token_rejected(self) -> None:
        self.cli_json("init")
        self.add_task()
        token = self.claim()["token"]

        code, _, err = self.record(
            token, {"blocker": "x"}, revision=9, expect_ok=False
        )
        self.assertEqual(code, 1)
        self.assertIn("修订冲突", err)

        code, _, err = self.record(
            token, {"blocker": "x"}, actor="bob", expect_ok=False
        )
        self.assertEqual(code, 1)
        self.assertIn("actor 与认领不匹配", err)

        code, _, err = self.record(
            "not-the-token", {"blocker": "x"}, expect_ok=False
        )
        self.assertEqual(code, 1)
        self.assertIn("token 无效", err)

        self.record(token, {"blocker": "ok"})
        # 旧修订号不能覆盖新修订号
        code, _, err = self.record(
            token, {"blocker": "stale"}, revision=1, expect_ok=False
        )
        self.assertEqual(code, 1)
        self.assertIn("修订冲突", err)

    def test_release_checks_token_and_actor(self) -> None:
        self.cli_json("init")
        self.add_task()
        token = self.claim()["token"]

        for args in (
            ("--token", token, "--actor", "bob"),
            ("--token", "bad", "--actor", "alice"),
        ):
            code, _, err = self.cli(
                "release", "--task-id", "TASK-001", *args
            )
            self.assertEqual(code, 1, args)
        code, _, _ = self.cli(
            "release", "--task-id", "TASK-001", "--token", token, "--actor", "alice"
        )
        self.assertEqual(code, 0)
        self.assertNotIn("TASK-001", self.read_registry()["claims"])
        code, _, err = self.record(token, {"blocker": "x"}, expect_ok=False)
        self.assertEqual(code, 1)
        self.assertIn("没有有效认领", err)

    def test_record_requires_active_lease(self) -> None:
        self.cli_json("init")
        self.add_task()
        token = self.claim()["token"]
        self.expire_claim()
        code, _, err = self.record(token, {"blocker": "x"}, expect_ok=False)
        self.assertEqual(code, 1)
        self.assertIn("租约已过期", err)

    # ---- 文档同步与关闭门禁 ----

    def test_document_sync_checks_paths_baseline_and_reason(self) -> None:
        self.cli_json("init")
        self.add_task()
        token = self.claim()["token"]

        code, _, err = self.record(
            token,
            {
                "document_sync": [
                    {"path": "docs/not-in-task.md", "sync_state": "updated"}
                ]
            },
            expect_ok=False,
        )
        self.assertEqual(code, 1)
        self.assertIn("只能更新 affected_docs", err)

        code, _, err = self.record(
            token,
            {
                "document_sync": [
                    {"path": "docs/guide.md", "sync_state": "updated"}
                ]
            },
            expect_ok=False,
        )
        self.assertEqual(code, 1)
        self.assertIn("内容未变化", err)

        code, _, err = self.record(
            token,
            {
                "document_sync": [
                    {"path": "docs/guide.md", "sync_state": "not_applicable"}
                ]
            },
            expect_ok=False,
        )
        self.assertEqual(code, 1)
        self.assertIn("必须提供 reason", err)

        # 文档真改了才能标 updated；标记 not_applicable 可以带 reason 通过
        self.write("docs/guide.md", "# guide\nchanged\n")
        result = self.cli_json(
            "record",
            "--task-id",
            "TASK-001",
            "--token",
            token,
            "--expected-task-revision",
            "1",
            "--actor",
            "alice",
            "--data",
            json.dumps(
                {
                    "document_sync": [
                        {"path": "docs/guide.md", "sync_state": "not_applicable", "reason": "只读说明"}
                    ]
                },
                ensure_ascii=False,
            ),
        )
        self.assertEqual(result["task_revision"], 2)
        # not_applicable 也满足必需文档门禁
        self.cli_json(
            "record",
            "--task-id",
            "TASK-001",
            "--token",
            token,
            "--expected-task-revision",
            "2",
            "--actor",
            "alice",
            "--data",
            json.dumps(
                {
                    "state": "closed",
                    "acceptance": {
                        "status": "passed",
                        "evidence": ["docs/guide.md"],
                        "observed_at_utc": "2026-12-17T00:00:00Z",
                    },
                },
                ensure_ascii=False,
            ),
        )
        validated = self.cli_json("validate")
        self.assertEqual(validated["task_count"], 1)

    def test_close_gate_rejects_pending_required_doc_and_bad_acceptance(self) -> None:
        self.cli_json("init")
        self.add_task()
        token = self.claim()["token"]
        code, _, err = self.record(
            token,
            {
                "state": "closed",
                "acceptance": {
                    "status": "passed",
                    "evidence": ["x"],
                    "observed_at_utc": "2026-12-17T00:00:00Z",
                },
            },
            expect_ok=False,
        )
        self.assertEqual(code, 1)
        self.assertIn("必需文档仍为 pending", err)

        # 非必需文档 pending 不阻止关闭
        self.add_task(
            task_id="TASK-002",
            affected_docs=[{"path": "docs/guide.md", "required": False}],
        )
        second_token = self.claim(task_id="TASK-002")["token"]
        code, out, err = self.record(
            second_token,
            {"state": "closed", "acceptance": {"status": "not_applicable"}},
            task_id="TASK-002",
            expect_ok=False,
        )
        self.assertEqual(code, 0, err)

    def test_close_gate_rejects_unfinished_phases(self) -> None:
        self.cli_json("init")
        self.add_task(
            affected_docs=[{"path": "docs/guide.md", "required": False}],
            phases=[{"name": "实现", "state": "in_progress"}],
        )
        token = self.claim()["token"]
        code, _, err = self.record(
            token,
            {
                "state": "closed",
                "acceptance": {"status": "not_applicable"},
            },
            expect_ok=False,
        )
        self.assertEqual(code, 1)
        self.assertIn("phases 仍有未完成项", err)
        # 全部 done 后可关
        code, _, err = self.record(
            token,
            {
                "state": "closed",
                "acceptance": {"status": "not_applicable"},
                "phases": [{"name": "实现", "state": "done"}],
            },
            expect_ok=False,
        )
        self.assertEqual(code, 0, err)

    # ---- 规则 A / B ----

    def test_rule_a_acceptance_passed_requires_closed(self) -> None:
        self.cli_json("init")
        self.add_task()
        token = self.claim()["token"]
        code, _, err = self.record(
            token,
            {
                "acceptance": {
                    "status": "passed",
                    "evidence": ["x"],
                    "observed_at_utc": "2026-12-17T00:00:00Z",
                }
            },
            expect_ok=False,
        )
        self.assertEqual(code, 1)
        self.assertIn("规则 A", err)
        # 直接篡改 registry 后 validate 也能发现
        registry = self.read_registry()
        registry["tasks"][0]["acceptance"] = {
            "status": "passed",
            "evidence": ["x"],
            "observed_at_utc": "2026-12-17T00:00:00Z",
        }
        self.write_registry(registry)
        code, _, err = self.cli("validate")
        self.assertEqual(code, 1)
        self.assertIn("规则 A", err)

    def test_rule_b_planned_task_cannot_have_started_phases(self) -> None:
        self.cli_json("init")
        code, _, err = self.cli(
            "add",
            "--data",
            json.dumps(
                self.task_data(
                    state="planned",
                    phases=[{"name": "实现", "state": "in_progress"}],
                ),
                ensure_ascii=False,
            ),
            "--actor",
            "alice",
        )
        self.assertEqual(code, 1)
        self.assertIn("规则 B", err)

        self.add_task(phases=[{"name": "设计", "state": "pending"}])
        token = self.claim()["token"]
        code, _, err = self.record(
            token,
            {
                "state": "planned",
                "phases": [
                    {"name": "设计", "state": "done"},
                    {"name": "实现", "state": "pending"},
                ],
            },
            expect_ok=False,
        )
        self.assertEqual(code, 1)
        self.assertIn("规则 B", err)

    # ---- phases 与 schema 校验 ----

    def test_phase_validation_and_replacement(self) -> None:
        self.cli_json("init")
        invalid_cases = [
            [{"name": "", "state": "pending"}],
            [{"name": "a", "state": "bogus"}],
            [{"name": "a"}],
            [{"name": "a", "state": "pending"}, {"name": "a", "state": "done"}],
            [{"name": "a", "state": "pending", "note": 1}],
        ]
        for phases in invalid_cases:
            code, _, err = self.cli(
                "add",
                "--data",
                json.dumps(
                    self.task_data(phases=phases), ensure_ascii=False
                ),
                "--actor",
                "alice",
            )
            self.assertEqual(code, 1, phases)
            self.assertIn("phases", err)

        self.add_task(
            phases=[
                {"name": "设计", "state": "done"},
                {"name": "实现", "state": "in_progress"},
            ]
        )
        token = self.claim()["token"]
        self.record(
            token,
            {"phases": [{"name": "只剩一个", "state": "in_progress"}]},
        )
        task = self.cli_json("show", "--task-id", "TASK-001")
        self.assertEqual(task["phases"], [{"name": "只剩一个", "state": "in_progress"}])

    def test_validate_schema_constraints(self) -> None:
        self.cli_json("init")
        self.add_task()
        config = ps.load_config(self.repo, None)
        valid = self.read_registry()

        def errors_for(mutator):
            registry = copy.deepcopy(valid)
            mutator(registry)
            return ps.validate_registry(registry, config, self.repo)

        cases = []
        cases.append(
            (
                "id",
                errors_for(
                    lambda r: r["tasks"][0].update({"id": "bad-id"})
                ),
            )
        )
        cases.append(
            (
                "state",
                errors_for(lambda r: r["tasks"][0].update({"state": "bogus"})),
            )
        )
        cases.append(
            (
                "revision",
                errors_for(lambda r: r["tasks"][0].update({"revision": 0})),
            )
        )
        cases.append(
            (
                "title",
                errors_for(lambda r: r["tasks"][0].update({"title": ""})),
            )
        )
        cases.append(
            (
                "code_context.head",
                errors_for(
                    lambda r: r["tasks"][0]["code_context"].update(
                        {"head": "xyz"}
                    )
                ),
            )
        )
        cases.append(
            (
                "affected_docs",
                errors_for(
                    lambda r: r["tasks"][0].update({"affected_docs": []})
                ),
            )
        )
        cases.append(
            (
                "updated",
                errors_for(
                    lambda r: (
                        r["tasks"][0]["affected_docs"][0].update(
                            {"sync_state": "updated"}
                        ),
                        r["tasks"][0]["affected_docs"][0].pop(
                            "baseline_sha256", None
                        ),
                        r["tasks"][0]["affected_docs"][0].pop("sha256", None),
                    )
                ),
            )
        )
        cases.append(
            (
                "not_applicable",
                errors_for(
                    lambda r: r["tasks"][0]["affected_docs"][0].update(
                        {"sync_state": "not_applicable"}
                    )
                ),
            )
        )
        cases.append(
            (
                "evidence",
                errors_for(
                    lambda r: r["tasks"][0].update(
                        {"tests": {"status": "passed"}}
                    )
                ),
            )
        )
        cases.append(
            (
                "重复",
                errors_for(
                    lambda r: r["tasks"][0]["phases"].extend(
                        [
                            {"name": "p", "state": "pending"},
                            {"name": "p", "state": "done"},
                        ]
                    )
                ),
            )
        )
        cases.append(
            (
                "history",
                errors_for(lambda r: r["tasks"][0].update({"history": "x"})),
            )
        )
        cases.append(
            (
                "schema",
                errors_for(lambda r: r.update({"schema": "other_schema"})),
            )
        )

        expected = {
            "id": "id 不合法",
            "state": "state 非法",
            "revision": "revision 必须是 >= 1",
            "title": "title 必须是非空字符串",
            "code_context.head": "head 必须是 40–64 位 hex",
            "affected_docs": "affected_docs 必须是非空数组",
            "updated": "updated 时必须带 64 位 sha",
            "not_applicable": "not_applicable 时必须写非空 reason",
            "evidence": "passed 时必须提供非空 evidence",
            "重复": "name 重复",
            "history": "history 必须是数组",
            "schema": "schema 不匹配",
        }
        for name, errors in cases:
            joined = "\n".join(errors)
            self.assertIn(expected[name], joined, name)

        # 非法 claim：token/actor/worktree 字段缺失或指向不存在任务
        registry = copy.deepcopy(valid)
        registry["claims"]["NOPE-1"] = {
            "token": "t",
            "actor": "a",
            "worktree": "/tmp",
            "claimed_at_utc": "2026-12-17T00:00:00Z",
            "expires_at_utc": "2026-12-17T00:30:00Z",
        }
        registry["claims"]["TASK-001"] = {
            "token": "",
            "actor": "a",
            "worktree": "/tmp",
            "claimed_at_utc": "bad",
            "expires_at_utc": "bad",
        }
        joined = "\n".join(ps.validate_registry(registry, config, self.repo))
        self.assertIn("指向不存在的任务", joined)
        self.assertIn("token 必须是非空字符串", joined)
        self.assertIn("claimed_at_utc 必须是合法 UTC 时间", joined)

    # ---- 路径安全、代码上下文与快照 ----

    def test_path_safety_rejects_absolute_parent_and_symlink(self) -> None:
        self.cli_json("init")
        outside = self.base / "outside.md"
        outside.write_text("outside\n", encoding="utf-8")
        os.symlink(self.repo / "docs" / "guide.md", self.repo / "docs" / "linked.md")
        bad_paths = [
            str(self.repo / "docs" / "guide.md"),
            "../outside.md",
            "docs/../../outside.md",
            "docs/linked.md",
        ]
        for index, path in enumerate(bad_paths):
            code, _, err = self.cli(
                "add",
                "--data",
                json.dumps(
                    self.task_data(
                        task_id=f"BAD-00{index}",
                        affected_docs=[path],
                    ),
                    ensure_ascii=False,
                ),
                "--actor",
                "alice",
            )
            self.assertEqual(code, 1, path)
            self.assertTrue(
                ("相对路径" in err) or ("不得包含" in err) or ("符号链接" in err) or ("不存在" in err),
                err,
            )
        # 未被污染
        self.assertEqual(self.cli_json("validate")["task_count"], 0)

    def test_code_context_is_verified_against_git(self) -> None:
        self.cli_json("init")
        self.add_task()
        token = self.claim()["token"]
        actual = ps.actual_code_context(self.repo)
        bad = copy.deepcopy(actual)
        bad["head"] = "0" * len(actual["head"])
        code, _, err = self.record(
            token, {"code_context": bad}, expect_ok=False
        )
        self.assertEqual(code, 1)
        self.assertIn("code_context", err)
        code, _, err = self.record(token, {"code_context": actual}, expect_ok=False)
        self.assertEqual(code, 0, err)
        task = self.cli_json("show", "--task-id", "TASK-001")
        self.assertEqual(task["code_context"]["head"], actual["head"])

    def test_record_unknown_field_rejected(self) -> None:
        self.cli_json("init")
        self.add_task()
        token = self.claim()["token"]
        code, _, err = self.record(
            token, {"phase": "不能改", "unknown": 1}, expect_ok=False
        )
        self.assertEqual(code, 1)
        self.assertIn("不允许的字段", err)

    def test_publish_snapshot_has_no_token(self) -> None:
        self.cli_json("init")
        self.add_task()
        token = self.claim()["token"]
        self.assertIn(token, self.state_path().read_text(encoding="utf-8"))
        result = self.cli_json("publish")
        snapshot_path = Path(result["snapshot_path"])
        self.assertEqual(snapshot_path, (self.repo / ".project-state" / "project_status.json").resolve())
        snapshot_text = snapshot_path.read_text(encoding="utf-8")
        self.assertNotIn(token, snapshot_text)
        snapshot = json.loads(snapshot_text)
        self.assertEqual(snapshot["claims"], {})
        self.assertEqual(snapshot["tasks"][0]["id"], "TASK-001")
        self.assertEqual(snapshot["tasks"][0]["revision"], 1)
        # 快照是合法 registry（claims 为空），应能通过校验
        config = ps.load_config(self.repo, None)
        self.assertEqual(ps.validate_registry(snapshot, config, self.repo), [])

    # ---- 可配置项 ----

    def test_config_genericizes_schema_task_id_env_components(self) -> None:
        self.write(
            ".project-state.json",
            json.dumps(
                {
                    "schema": "custom_project_status_v1",
                    "schema_version": 1,
                    "task_id_pattern": r"^[a-z][a-z0-9_]{2,31}$",
                    "deployment_envs": ["staging"],
                    "components": ["api"],
                }
            ),
        )
        self.cli_json("init")
        self.assertEqual(self.read_registry()["schema"], "custom_project_status_v1")
        self.add_task(
            task_id="job_001",
            deployments={
                "staging": {
                    "api": {
                        "status": "passed",
                        "evidence": ["ok"],
                        "observed_at_utc": "2026-12-17T00:00:00Z",
                    }
                }
            },
        )
        self.cli_json("validate")
        # 任务 ID 正则生效
        code, _, err = self.cli(
            "add",
            "--data",
            json.dumps(self.task_data(task_id="TASK-001"), ensure_ascii=False),
            "--actor",
            "alice",
        )
        self.assertEqual(code, 1)
        self.assertIn("id 不合法", err)
        # 环境/组件白名单生效
        for deployments, expected in (
            (
                {
                    "prod": {
                        "api": {
                            "status": "unknown",
                        }
                    }
                },
                "未配置的环境",
            ),
            (
                {
                    "staging": {
                        "web": {
                            "status": "unknown",
                        }
                    }
                },
                "未配置的组件",
            ),
        ):
            code, _, err = self.cli(
                "add",
                "--data",
                json.dumps(
                    self.task_data(task_id="job_002", deployments=deployments),
                    ensure_ascii=False,
                ),
                "--actor",
                "alice",
            )
            self.assertEqual(code, 1)
            self.assertIn(expected, err)
        # 不配置 deployment_envs / components 时，env/component 是自由 key
        self.write(
            ".project-state.json",
            json.dumps(
                {
                    "schema": "custom_project_status_v1",
                    "task_id_pattern": r"^[a-z][a-z0-9_]{2,31}$",
                }
            ),
        )
        self.write("docs/other.md", "# other\n")
        self.git("add", "docs/other.md")
        self.git("commit", "-qm", "other")
        self.add_task(
            task_id="job_003",
            affected_docs=["docs/other.md"],
            deployments={
                "my-env": {
                    "my-component": {
                        "status": "in_progress",
                    }
                }
            },
        )
        self.cli_json("validate")

    def test_actor_env_variable(self) -> None:
        self.cli_json("init")
        with mock.patch.dict(os.environ, {"PROJECT_STATE_ACTOR": "envactor"}):
            code, out, err = self.cli(
                "add",
                "--data",
                json.dumps(self.task_data(), ensure_ascii=False),
            )
            self.assertEqual(code, 0, err)
            self.assertEqual(
                self.read_registry()["tasks"][0]["history"][-1]["actor"], "envactor"
            )

    # ---- 迁移 ----

    def test_legacy_schema_migration_preserves_registry(self) -> None:
        root, common = ps.resolve_repo(str(self.repo))
        state_path = common / ps.STATE_DIR_NAME / ps.STATE_FILE_NAME
        state_path.parent.mkdir(parents=True, exist_ok=True)
        actual = ps.actual_code_context(root)
        legacy_task = {
            "id": "TASK-001",
            "title": "历史任务",
            "phase": "历史阶段",
            "scope": "历史范围",
            "state": "in_progress",
            "revision": 1,
            "blocker": "",
            "next_step": "继续历史工作",
            "affected_docs": [
                {
                    "path": "docs/guide.md",
                    "required": True,
                    "sync_state": "pending",
                    "baseline_sha256": ps.doc_sha256(root, "docs/guide.md"),
                    "sha256": ps.doc_sha256(root, "docs/guide.md"),
                }
            ],
            "code_context": actual,
            "implementation": {"status": "in_progress"},
            "tests": {"status": "unknown"},
            "merge": {"status": "unknown"},
            "deployments": {},
            "runtime": {"status": "unknown"},
            "acceptance": {"status": "unknown"},
            "evidence": ["legacy-evidence"],
            "phases": [{"name": "历史阶段", "state": "in_progress"}],
            "history": [
                {
                    "at_utc": "2026-11-01T00:00:00Z",
                    "actor": "legacy-session",
                    "action": "add",
                    "revision": 1,
                }
            ],
            # 历史数据里的未知字段不应丢失
            "owner": "legacy-session",
        }
        legacy = {
            "schema": "legacy_project_status_v1",
            "schema_version": 1,
            "revision": 7,
            "updated_at_utc": "2026-11-01T00:00:00Z",
            "tasks": [legacy_task],
            "claims": {},
            "audit": [{"at_utc": "2026-11-01T00:00:00Z", "action": "legacy"}],
        }
        state_path.write_text(
            json.dumps(legacy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

        # 默认配置（通用 schema）会拒绝，提示配置历史 schema
        code, _, err = self.cli("validate")
        self.assertEqual(code, 1)
        self.assertIn("schema 不匹配", err)
        self.assertIn("project-state.json", err)

        self.write(
            ".project-state.json",
            json.dumps({"schema": "legacy_project_status_v1"}),
        )
        validated = self.cli_json("validate")
        self.assertEqual(validated["registry_revision"], 7)
        task = self.cli_json("show", "--task-id", "TASK-001")
        self.assertEqual(task["owner"], "legacy-session")
        self.assertEqual(task["history"][0]["actor"], "legacy-session")

        # 不重新 init，直接继续使用并写回；历史字段与修订保留
        token = self.claim()["token"]
        code, _, err = self.record(
            token, {"blocker": "迁移后继续"}, expect_ok=False
        )
        self.assertEqual(code, 0, err)
        registry = self.read_registry()
        self.assertEqual(registry["revision"], 9)
        self.assertEqual(registry["schema"], "legacy_project_status_v1")
        migrated = registry["tasks"][0]
        self.assertEqual(migrated["owner"], "legacy-session")
        self.assertEqual(migrated["revision"], 2)
        self.assertEqual(len(migrated["history"]), 2)
        self.assertEqual(registry["audit"][0]["action"], "legacy")


if __name__ == "__main__":
    unittest.main(verbosity=2)
