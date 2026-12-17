#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""project_state.py — 多对话项目状态总控（memory-playbook §8.4）。

权威状态存 Git common-dir：
  <common-dir>/project-state-coordinator/project_status.json
同一仓库的 linked worktree 共享；不同 clone 不共享。

核心语义：
  * 写入用锁文件 state.lock + flock 串行，临时文件 + 原子替换落盘；
  * 任务用 claim/租约 + token + 修订号做乐观并发控制；
  * record 必须携带 token、actor、worktree 与 expected-task-revision；
  * affected_docs 在 add 时记录 SHA-256 基线，updated 必须真的改过文件；
  * closed 必须通过文档、验收、phases 三项门禁；
  * 规则 A：acceptance=passed 但 state!=closed 非法；
  * 规则 B：state=planned 但存在 done/in_progress 阶段非法。

用法：
  python3 scripts/project_state.py init
  python3 scripts/project_state.py validate
  python3 scripts/project_state.py show [--task-id ID]
  python3 scripts/project_state.py add --data <JSON> --actor A
  python3 scripts/project_state.py claim --task-id ID --expected-task-revision K --actor A
  python3 scripts/project_state.py record --task-id ID --token T \
      --expected-task-revision K --data <JSON> --actor A
  python3 scripts/project_state.py release --task-id ID --token T --actor A
  python3 scripts/project_state.py publish

全局选项（放在子命令前后均可）：
  --repo PATH     仓库/工作树路径（默认 cwd）
  --config PATH   配置文件（默认 <repo>/.project-state.json）
  --actor NAME    操作者（也可用环境变量 PROJECT_STATE_ACTOR）

默认 schema 为 project_status_v1；项目可在 .project-state.json 中配置
schema、schema_version、task_id_pattern、deployment_envs、components。
零第三方依赖，支持 Python 3.9+。
"""

from __future__ import annotations

import argparse
import copy
import datetime as _dt
import hashlib
import hmac
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

try:  # POSIX
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:  # Windows
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None


SCHEMA_DEFAULT = "project_status_v1"
SCHEMA_VERSION_DEFAULT = 1
TASK_ID_PATTERN_DEFAULT = r"^[A-Z][A-Z0-9-]{2,47}$"
CONFIG_FILE_NAME = ".project-state.json"
STATE_DIR_NAME = "project-state-coordinator"
STATE_FILE_NAME = "project_status.json"
LOCK_FILE_NAME = "state.lock"
SNAPSHOT_RELPATH = Path(".project-state") / "project_status.json"

DEFAULT_TTL_MINUTES = 30
LEASE_EXTENSION_MINUTES = 30

TASK_STATES = (
    "planned",
    "in_progress",
    "blocked",
    "awaiting_confirmation",
    "pending_sync",
    "closed",
    "superseded",
    # 兼容旧版 memory-playbook 的收尾状态；新任务建议用 closed / superseded。
    "not_applicable",
)
TERMINAL_TASK_STATES = frozenset({"closed", "superseded", "not_applicable"})

FACT_STATUSES = (
    "unknown",
    "planned",
    "in_progress",
    "passed",
    "failed",
    "blocked",
    "not_applicable",
    "stale",
)
PHASE_STATES = ("pending", "in_progress", "done", "blocked", "not_applicable")
SYNC_STATES = ("pending", "updated", "not_applicable")
DELIVERY_FIELDS = ("implementation", "tests", "merge", "runtime", "acceptance")

DEFAULT_CONFIG = {
    "schema": SCHEMA_DEFAULT,
    "schema_version": SCHEMA_VERSION_DEFAULT,
    "task_id_pattern": TASK_ID_PATTERN_DEFAULT,
    # None = 不限制；配置为字符串数组时只允许列出的 key。
    "deployment_envs": None,
    "components": None,
}

ALLOWED_ADD_FIELDS = frozenset(
    {
        "id",
        "title",
        "phase",
        "scope",
        "state",
        "blocker",
        "next_step",
        "affected_docs",
        "code_context",
        "implementation",
        "tests",
        "merge",
        "deployments",
        "runtime",
        "acceptance",
        "evidence",
        "phases",
    }
)
ALLOWED_RECORD_FIELDS = frozenset(
    {
        "state",
        "blocker",
        "next_step",
        "implementation",
        "tests",
        "merge",
        "deployments",
        "runtime",
        "acceptance",
        "evidence",
        "document_sync",
        "code_context",
        "phases",
    }
)
ADD_REQUIRED_FIELDS = ("id", "title", "phase", "scope", "next_step", "affected_docs")

_HEX64_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_HEAD_RE = re.compile(r"^[0-9a-fA-F]{40,64}$")
_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_EVIDENCE_SHA_FIELDS = ("baseline_sha256", "sha256", "sha")


class StateError(Exception):
    """可预期的失败：打印原因后以退出码 1 结束。"""


# ---------------------------------------------------------------------------
# 时间、JSON 与文件基础工具
# ---------------------------------------------------------------------------


def now_utc() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0)


def format_utc(value: _dt.datetime) -> str:
    return value.astimezone(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc(value: object) -> _dt.datetime | None:
    """只接受带 UTC 时区的 ISO-8601 时间；非法返回 None。"""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = _dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    if parsed.utcoffset() != _dt.timedelta(0):
        return None
    return parsed.astimezone(_dt.timezone.utc)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _nonempty_str(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _dump_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def _emit(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def _load_json_file(path: Path, label: str) -> object:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise StateError(f"{label}不存在：{path}") from None
    except OSError as exc:
        raise StateError(f"无法读取{label}：{path}（{exc}）") from None
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise StateError(
            f"{label}不是合法 JSON：{path}（第 {exc.lineno} 行：{exc.msg}）"
        ) from None


def _atomic_write(path: Path, text: str, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(
        dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class FileLock:
    """跨进程互斥；优先 fcntl.flock，Windows 退化为 msvcrt.locking。"""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._handle = None

    def __enter__(self) -> "FileLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = open(self.path, "a+b")
        try:
            if fcntl is not None:
                fcntl.flock(self._handle.fileno(), fcntl.LOCK_EX)
            elif msvcrt is not None:  # pragma: no cover - Windows
                self._handle.seek(0, os.SEEK_END)
                if self._handle.tell() == 0:
                    self._handle.write(b"\0")
                    self._handle.flush()
                self._handle.seek(0)
                msvcrt.locking(self._handle.fileno(), msvcrt.LK_LOCK, 1)
            else:  # pragma: no cover
                raise StateError("当前平台没有可用的文件锁实现")
        except BaseException:
            self._handle.close()
            self._handle = None
            raise
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        handle = self._handle
        self._handle = None
        if handle is None:
            return False
        try:
            if fcntl is not None:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            elif msvcrt is not None:  # pragma: no cover - Windows
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        finally:
            handle.close()
        return False


# ---------------------------------------------------------------------------
# Git 与仓库路径
# ---------------------------------------------------------------------------


def _run_git(repo: Path, args: list[str]) -> subprocess.CompletedProcess:
    cmd = ["git", "-C", str(repo), *args]
    try:
        return subprocess.run(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False
        )
    except FileNotFoundError:
        raise StateError("未找到 git 命令，无法定位权威状态或读取代码上下文") from None


def _git_message(proc: subprocess.CompletedProcess) -> str:
    return proc.stderr.decode("utf-8", errors="replace").strip()


def resolve_repo(repo_arg: str | None) -> tuple[Path, Path]:
    """返回 (worktree 根目录真实路径, git common-dir 真实路径)。"""
    start = Path(repo_arg or os.getcwd()).expanduser()
    if not start.exists():
        raise StateError(f"仓库路径不存在：{start}")
    if not start.is_dir():
        raise StateError(f"--repo 必须是目录：{start}")
    proc = _run_git(start, ["rev-parse", "--show-toplevel"])
    if proc.returncode != 0:
        detail = _git_message(proc)
        raise StateError(f"不是 Git 工作树：{start}" + (f"（{detail}）" if detail else ""))
    root_text = os.fsdecode(proc.stdout).rstrip("\r\n")
    if not root_text:
        raise StateError(f"无法解析 Git 工作树根目录：{start}")
    root = Path(os.path.realpath(root_text))

    proc = _run_git(root, ["rev-parse", "--git-common-dir"])
    if proc.returncode != 0:
        detail = _git_message(proc)
        raise StateError(f"无法定位 git common-dir：{root}" + (f"（{detail}）" if detail else ""))
    common_text = os.fsdecode(proc.stdout).rstrip("\r\n")
    common = Path(common_text)
    if not common.is_absolute():
        common = root / common
    common = Path(os.path.realpath(common))
    return root, common


def _state_paths(common: Path) -> dict[str, Path]:
    state_dir = common / STATE_DIR_NAME
    return {
        "dir": state_dir,
        "file": state_dir / STATE_FILE_NAME,
        "lock": state_dir / LOCK_FILE_NAME,
    }


def _git_branch(root: Path) -> str:
    proc = _run_git(root, ["symbolic-ref", "--short", "-q", "HEAD"])
    if proc.returncode == 0:
        return os.fsdecode(proc.stdout).strip()
    return "HEAD"


def _git_head(root: Path) -> str:
    proc = _run_git(root, ["rev-parse", "HEAD"])
    if proc.returncode != 0:
        raise StateError("无法读取 HEAD（仓库可能还没有提交；请先创建至少一个提交）")
    return os.fsdecode(proc.stdout).strip().lower()


def _git_dirty_paths(root: Path) -> list[str]:
    proc = _run_git(root, ["status", "--porcelain=v1", "-z", "--untracked-files=all"])
    if proc.returncode != 0:
        raise StateError(f"git status 失败：{_git_message(proc)}")
    tokens = proc.stdout.split(b"\0")
    paths: set[str] = set()
    index = 0
    while index < len(tokens):
        token = tokens[index]
        index += 1
        if not token:
            continue
        text = os.fsdecode(token)
        xy = text[:2]
        if len(text) > 3 and text[2] == " ":
            path = text[3:]
        else:
            path = text[2:].lstrip(" ")
        if path:
            paths.add(path)
        # rename/copy 的下一段是原路径；两边都算 dirty。
        if ("R" in xy or "C" in xy) and index < len(tokens):
            other = os.fsdecode(tokens[index])
            index += 1
            if other:
                paths.add(other)
    return sorted(paths)


def actual_code_context(root: Path) -> dict:
    return {
        "branch": _git_branch(root),
        "head": _git_head(root),
        "worktree": str(root),
        "dirty_paths": _git_dirty_paths(root),
    }


# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------


def load_config(root: Path, explicit: str | None) -> dict:
    path: Path | None
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_absolute():
            path = Path.cwd() / path
        if not path.is_file():
            raise StateError(f"配置文件不存在：{path}")
    else:
        candidate = root / CONFIG_FILE_NAME
        path = candidate if candidate.is_file() else None

    config = dict(DEFAULT_CONFIG)
    if path is not None:
        data = _load_json_file(path, "配置文件")
        if not isinstance(data, dict):
            raise StateError(f"配置文件顶层必须是对象：{path}")
        unknown = sorted(set(data) - set(DEFAULT_CONFIG))
        if unknown:
            raise StateError(
                "配置文件包含未知字段：%s（允许：%s）"
                % (", ".join(unknown), ", ".join(sorted(DEFAULT_CONFIG)))
            )
        config.update(data)

    if not _nonempty_str(config.get("schema")):
        raise StateError("配置项 schema 必须是非空字符串")
    if not _is_int(config.get("schema_version")) or config["schema_version"] < 1:
        raise StateError("配置项 schema_version 必须是正整数")
    pattern = config.get("task_id_pattern")
    if not isinstance(pattern, str) or not pattern:
        raise StateError("配置项 task_id_pattern 必须是非空正则字符串")
    try:
        compiled = re.compile(pattern)
    except re.error as exc:
        raise StateError(f"配置项 task_id_pattern 非法：{exc}") from None
    config["_task_id_re"] = compiled

    for key in ("deployment_envs", "components"):
        value = config.get(key)
        if value is None:
            continue
        if not isinstance(value, list) or not all(_nonempty_str(item) for item in value):
            raise StateError(f"配置项 {key} 必须是 null 或非空字符串数组")
    return config


# ---------------------------------------------------------------------------
# 路径安全与文档指纹
# ---------------------------------------------------------------------------


def check_repo_relpath(raw: str, root: Path, *, require_file: bool) -> str:
    """校验并规范化仓库内相对路径。拒绝绝对路径、..、符号链接与越界路径。"""
    if not isinstance(raw, str) or not raw.strip():
        raise StateError("文档路径必须是非空字符串")
    if "\x00" in raw:
        raise StateError("文档路径不能包含 NUL 字符")
    text = raw.replace("\\", "/")
    if text.startswith("/") or _DRIVE_RE.match(text) or text.startswith("~"):
        raise StateError(f"文档路径必须是仓库内相对路径（不能是绝对路径）：{raw!r}")
    parts: list[str] = []
    for piece in text.split("/"):
        if piece in ("", "."):
            continue
        if piece == "..":
            raise StateError(f"文档路径不得包含 `..`：{raw!r}")
        parts.append(piece)
    if not parts:
        raise StateError(f"文档路径无效：{raw!r}")
    canonical = "/".join(parts)

    current = root
    missing = False
    for part in parts:
        current = current / part
        if os.path.islink(current):
            raise StateError(f"文档路径包含符号链接，拒绝：{canonical}")
        if not current.exists():
            missing = True
            break

    target = root.joinpath(*parts)
    real_target = os.path.realpath(target)
    try:
        shared = os.path.commonpath([str(root), real_target])
    except ValueError:
        raise StateError(f"文档路径越出仓库：{canonical}") from None
    if shared != str(root):
        raise StateError(f"文档路径越出仓库：{canonical}")
    if require_file and (missing or not target.is_file()):
        raise StateError(f"文档不存在或不是文件：{canonical}")
    return canonical


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def doc_sha256(root: Path, canonical: str) -> str:
    path = root.joinpath(*canonical.split("/"))
    try:
        return sha256_file(path)
    except OSError as exc:
        raise StateError(f"无法读取文档 {canonical}：{exc}") from None


# ---------------------------------------------------------------------------
# fact / phases / affected_docs 等结构
# ---------------------------------------------------------------------------


def new_fact() -> dict:
    return {"status": "unknown", "evidence": [], "observed_at_utc": "", "note": ""}


def _has_evidence(value: object) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        for item in value:
            if isinstance(item, str):
                if item.strip():
                    return True
            elif item is not None:
                return True
        return False
    return False


def _evidence_shape_ok(value: object) -> bool:
    return isinstance(value, (str, list))


def _validate_fact(value: object, label: str, errors: list[str]) -> None:
    if not isinstance(value, dict):
        errors.append(f"{label} 必须是对象")
        return
    status = value.get("status")
    if status not in FACT_STATUSES:
        errors.append(
            f"{label}.status 非法：{status!r}（允许：{'/'.join(FACT_STATUSES)}）"
        )
    if "evidence" in value and not _evidence_shape_ok(value.get("evidence")):
        errors.append(f"{label}.evidence 必须是字符串或数组")
    if status in ("passed", "failed"):
        if not _has_evidence(value.get("evidence")):
            errors.append(f"{label} 为 {status} 时必须提供非空 evidence")
        if parse_utc(value.get("observed_at_utc")) is None:
            errors.append(f"{label} 为 {status} 时必须提供合法 UTC observed_at_utc")
    observed = value.get("observed_at_utc")
    if observed not in (None, "") and parse_utc(observed) is None:
        errors.append(f"{label}.observed_at_utc 不是合法 UTC 时间：{observed!r}")
    if "note" in value and not isinstance(value.get("note"), str):
        errors.append(f"{label}.note 必须是字符串")


def _normalize_fact_for_write(value: object, label: str) -> dict:
    if isinstance(value, str):
        value = {"status": value}
    if not isinstance(value, dict):
        raise StateError(f"{label} 必须是对象或 status 字符串")
    allowed = {"status", "evidence", "observed_at_utc", "note"}
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise StateError(f"{label} 包含未知字段：{', '.join(unknown)}")
    if "status" not in value:
        raise StateError(f"{label} 缺少 status")
    evidence = value.get("evidence", [])
    if evidence is None:
        evidence = []
    elif isinstance(evidence, str):
        evidence = [evidence] if evidence.strip() else []
    if not isinstance(evidence, list):
        raise StateError(f"{label}.evidence 必须是字符串或数组")
    observed = value.get("observed_at_utc", "")
    if observed is None:
        observed = ""
    if not isinstance(observed, str):
        raise StateError(f"{label}.observed_at_utc 必须是字符串")
    note = value.get("note", "")
    if note is None:
        note = ""
    if not isinstance(note, str):
        raise StateError(f"{label}.note 必须是字符串")
    return {
        "status": value.get("status"),
        "evidence": evidence,
        "observed_at_utc": observed,
        "note": note,
    }


def _normalize_deployments_for_write(value: object) -> dict:
    if not isinstance(value, dict):
        raise StateError("deployments 必须是对象")
    result: dict = {}
    for env, env_value in value.items():
        if not _nonempty_str(env):
            raise StateError("deployments 的环境名必须是非空字符串")
        if not isinstance(env_value, dict):
            raise StateError(f"deployments.{env} 必须是对象")
        if "status" in env_value:
            result[env] = _normalize_fact_for_write(env_value, f"deployments.{env}")
            continue
        components: dict = {}
        for component, fact in env_value.items():
            if not _nonempty_str(component):
                raise StateError(f"deployments.{env} 的组件名必须是非空字符串")
            components[component] = _normalize_fact_for_write(
                fact, f"deployments.{env}.{component}"
            )
        result[env] = components
    return result


def _normalize_phases_for_write(value: object) -> list[dict]:
    if not isinstance(value, list):
        raise StateError("phases 必须是数组")
    phases: list[dict] = []
    for index, item in enumerate(value, start=1):
        if not isinstance(item, dict):
            raise StateError(f"phases 第 {index} 项必须是对象")
        unknown = sorted(set(item) - {"name", "state", "note"})
        if unknown:
            raise StateError(
                f"phases 第 {index} 项包含未知字段：{', '.join(unknown)}"
            )
        name = item.get("name")
        if not _nonempty_str(name):
            raise StateError(f"phases 第 {index} 项缺少非空 name")
        state = item.get("state")
        if state not in PHASE_STATES:
            raise StateError(
                f"phases 第 {index} 项 state 非法：{state!r}"
                f"（允许：{'/'.join(PHASE_STATES)}）"
            )
        phase = {"name": name, "state": state}
        if "note" in item and item["note"] not in (None, ""):
            if not isinstance(item["note"], str):
                raise StateError(f"phases 第 {index} 项 note 必须是字符串")
            phase["note"] = item["note"]
        phases.append(phase)
    return phases


def _normalize_evidence_for_write(value: object) -> list:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return value
    raise StateError("evidence 必须是字符串或数组")


def _normalize_affected_docs_for_add(value: object, root: Path) -> list[dict]:
    if not isinstance(value, list) or not value:
        raise StateError("affected_docs 必须是非空数组")
    docs: list[dict] = []
    seen: set[str] = set()
    for index, item in enumerate(value, start=1):
        if isinstance(item, str):
            raw_path = item
            required = True
        elif isinstance(item, dict):
            unknown = sorted(set(item) - {"path", "required", "sync_state"})
            if unknown:
                raise StateError(
                    f"affected_docs 第 {index} 项包含未知字段：{', '.join(unknown)}"
                )
            raw_path = item.get("path")
            required = item.get("required", True)
            if not isinstance(required, bool):
                raise StateError(f"affected_docs 第 {index} 项 required 必须是 bool")
            if "sync_state" in item and item.get("sync_state") != "pending":
                raise StateError(
                    f"affected_docs 第 {index} 项在 add 时只能为 pending；"
                    "同步状态请用 record 的 document_sync 更新"
                )
        else:
            raise StateError(f"affected_docs 第 {index} 项必须是路径字符串或对象")
        canonical = check_repo_relpath(raw_path, root, require_file=True)
        if canonical in seen:
            raise StateError(f"affected_docs 路径重复：{canonical}")
        seen.add(canonical)
        digest = doc_sha256(root, canonical)
        docs.append(
            {
                "path": canonical,
                "required": required,
                "sync_state": "pending",
                "baseline_sha256": digest,
                "sha256": digest,
            }
        )
    return docs


def _first_sha(doc: dict) -> str | None:
    for key in _EVIDENCE_SHA_FIELDS:
        value = doc.get(key)
        if isinstance(value, str) and _HEX64_RE.fullmatch(value):
            return value.lower()
    return None


def _parse_document_sync(value: object) -> list[tuple[str, str, str]]:
    """把 document_sync 的多种输入形态统一成 [(path, state, reason)]。"""
    entries: list[object]
    if isinstance(value, dict):
        if "path" in value and ("sync_state" in value or "state" in value):
            entries = [value]
        else:
            entries = []
            for path, spec in value.items():
                if isinstance(spec, str):
                    entries.append({"path": path, "sync_state": spec})
                elif isinstance(spec, dict):
                    item = dict(spec)
                    item["path"] = path
                    entries.append(item)
                else:
                    raise StateError(
                        f"document_sync[{path}] 必须是状态字符串或对象"
                    )
    elif isinstance(value, list):
        entries = value
    else:
        raise StateError("document_sync 必须是数组或对象")

    updates: list[tuple[str, str, str]] = []
    for index, item in enumerate(entries, start=1):
        if isinstance(item, str):
            item = {"path": item, "sync_state": "updated"}
        if not isinstance(item, dict):
            raise StateError(f"document_sync 第 {index} 项必须是路径字符串或对象")
        unknown = sorted(
            set(item) - {"path", "sync_state", "state", "reason"}
        )
        if unknown:
            raise StateError(
                f"document_sync 第 {index} 项包含未知字段：{', '.join(unknown)}"
            )
        path = item.get("path")
        if not _nonempty_str(path):
            raise StateError(f"document_sync 第 {index} 项缺少 path")
        state = item.get("sync_state", item.get("state"))
        if state not in ("updated", "not_applicable"):
            raise StateError(
                f"document_sync 第 {index} 项 sync_state 非法：{state!r}"
                "（只允许 updated / not_applicable）"
            )
        reason = item.get("reason", "")
        if reason is None:
            reason = ""
        if not isinstance(reason, str):
            raise StateError(f"document_sync 第 {index} 项 reason 必须是字符串")
        if state == "not_applicable" and not reason.strip():
            raise StateError(
                f"document_sync 第 {index} 项 not_applicable 必须提供 reason"
            )
        updates.append((path, state, reason.strip()))
    return updates


def _code_context_shape_errors(value: object) -> list[str]:
    errors: list[str] = []
    if not isinstance(value, dict):
        return ["code_context 必须是对象"]
    branch = value.get("branch")
    if not _nonempty_str(branch):
        errors.append("code_context.branch 必须是非空字符串")
    head = value.get("head")
    if not isinstance(head, str) or not _HEAD_RE.fullmatch(head):
        errors.append("code_context.head 必须是 40–64 位 hex")
    if not _nonempty_str(value.get("worktree")):
        errors.append("code_context.worktree 必须是非空字符串")
    dirty = value.get("dirty_paths")
    if not isinstance(dirty, list) or not all(isinstance(item, str) for item in dirty):
        errors.append("code_context.dirty_paths 必须是字符串数组")
    return errors


def _code_context_consistency_errors(
    value: dict, actual: dict, root: Path
) -> list[str]:
    errors = _code_context_shape_errors(value)
    if errors:
        return errors
    if value.get("branch") != actual["branch"]:
        errors.append(
            f"code_context.branch 不一致：期望 {actual['branch']!r}，提供 {value.get('branch')!r}"
        )
    if str(value.get("head", "")).lower() != actual["head"].lower():
        errors.append(
            f"code_context.head 不一致：实际 {actual['head']}，提供 {value.get('head')}"
        )
    provided_worktree = Path(str(value.get("worktree"))).expanduser()
    if not provided_worktree.is_absolute():
        provided_worktree = root / provided_worktree
    if os.path.realpath(provided_worktree) != actual["worktree"]:
        errors.append(
            f"code_context.worktree 不一致：实际 {actual['worktree']}，"
            f"提供 {value.get('worktree')}"
        )
    provided_dirty = value.get("dirty_paths")
    if isinstance(provided_dirty, list) and all(
        isinstance(item, str) for item in provided_dirty
    ):
        if sorted(set(provided_dirty)) != actual["dirty_paths"]:
            missing = sorted(set(actual["dirty_paths"]) - set(provided_dirty))
            extra = sorted(set(provided_dirty) - set(actual["dirty_paths"]))
            errors.append(
                "code_context.dirty_paths 不一致："
                f"缺少 {missing[:5]}，多出 {extra[:5]}"
            )
    return errors


def _prepare_code_context(value: object, root: Path) -> dict:
    actual = actual_code_context(root)
    errors = _code_context_consistency_errors(value, actual, root)
    if errors:
        raise StateError("code_context 与仓库实际 git 状态不一致：\n" + "\n".join(
            f"- {item}" for item in errors
        ))
    return actual


def _apply_document_sync(task: dict, value: object, root: Path) -> None:
    updates = _parse_document_sync(value)
    docs = task.get("affected_docs")
    if not isinstance(docs, list):
        raise StateError("任务缺少 affected_docs，无法执行 document_sync")
    by_path: dict[str, dict] = {}
    for doc in docs:
        if not isinstance(doc, dict) or not _nonempty_str(doc.get("path")):
            raise StateError("affected_docs 中存在结构异常的条目")
        canonical = check_repo_relpath(doc["path"], root, require_file=False)
        by_path[canonical] = doc

    seen: set[str] = set()
    for raw_path, state, reason in updates:
        canonical = check_repo_relpath(raw_path, root, require_file=False)
        if canonical in seen:
            raise StateError(f"document_sync 中路径重复：{canonical}")
        seen.add(canonical)
        doc = by_path.get(canonical)
        if doc is None:
            raise StateError(f"document_sync 只能更新 affected_docs 中的路径：{canonical}")
        if state == "updated":
            canonical = check_repo_relpath(canonical, root, require_file=True)
            baseline = _first_sha(doc)
            if baseline is None:
                raise StateError(
                    f"文档 {canonical} 缺少 64 位 SHA-256 基线，无法验证是否已更新"
                )
            current = doc_sha256(root, canonical)
            if current == baseline:
                raise StateError(
                    f"文档 {canonical} 当前 SHA 与基线相同，不能标记 updated（内容未变化）"
                )
            doc["sync_state"] = "updated"
            doc["sha256"] = current
            doc.setdefault("baseline_sha256", baseline)
            doc.pop("reason", None)
        else:
            doc["sync_state"] = "not_applicable"
            doc["reason"] = reason


# ---------------------------------------------------------------------------
# 校验
# ---------------------------------------------------------------------------


def _validate_registry_header(reg: object, config: dict) -> list[str]:
    errors: list[str] = []
    if not isinstance(reg, dict):
        return ["权威状态顶层必须是对象"]
    if reg.get("schema") != config["schema"]:
        errors.append(
            "schema 不匹配：registry=%r，当前配置=%r。"
            "若是历史数据，请在 .project-state.json 里把 schema 配成与历史数据一致"
            % (reg.get("schema"), config["schema"])
        )
    if (
        not _is_int(reg.get("schema_version"))
        or reg.get("schema_version") != config["schema_version"]
    ):
        errors.append(
            "schema_version 不匹配：registry=%r，当前配置=%r"
            % (reg.get("schema_version"), config["schema_version"])
        )
    revision = reg.get("revision")
    if not _is_int(revision) or revision < 0:
        errors.append("revision 必须是非负整数")
    if parse_utc(reg.get("updated_at_utc")) is None:
        errors.append("updated_at_utc 必须是合法 UTC 时间")
    if not isinstance(reg.get("tasks"), list):
        errors.append("tasks 必须是数组")
    if not isinstance(reg.get("claims"), dict):
        errors.append("claims 必须是对象")
    if not isinstance(reg.get("audit"), list):
        errors.append("audit 必须是数组")
    return errors


def _validate_affected_docs(
    docs: object, root: Path, label: str, errors: list[str]
) -> None:
    if not isinstance(docs, list) or not docs:
        errors.append(f"{label}.affected_docs 必须是非空数组")
        return
    seen: set[str] = set()
    for index, doc in enumerate(docs, start=1):
        doc_label = f"{label}.affected_docs[{index}]"
        if not isinstance(doc, dict):
            errors.append(f"{doc_label} 必须是对象")
            continue
        path = doc.get("path")
        if not _nonempty_str(path):
            errors.append(f"{doc_label}.path 必须是非空字符串")
        else:
            try:
                canonical = check_repo_relpath(path, root, require_file=False)
            except StateError as exc:
                errors.append(f"{doc_label}.path 不安全：{exc}")
            else:
                if canonical in seen:
                    errors.append(f"{doc_label}.path 重复：{canonical}")
                seen.add(canonical)
        if not isinstance(doc.get("required"), bool):
            errors.append(f"{doc_label}.required 必须是 bool")
        sync_state = doc.get("sync_state")
        if sync_state not in SYNC_STATES:
            errors.append(
                f"{doc_label}.sync_state 非法：{sync_state!r}"
                f"（允许：{'/'.join(SYNC_STATES)}）"
            )
        if sync_state == "not_applicable" and not _nonempty_str(doc.get("reason")):
            errors.append(f"{doc_label} 为 not_applicable 时必须写非空 reason")
        for key in _EVIDENCE_SHA_FIELDS:
            value = doc.get(key)
            if value is not None and (
                not isinstance(value, str) or not _HEX64_RE.fullmatch(value)
            ):
                errors.append(f"{doc_label}.{key} 必须是 64 位 hex SHA-256")
        if sync_state == "updated" and not any(
            isinstance(doc.get(key), str)
            and _HEX64_RE.fullmatch(str(doc.get(key)))
            for key in _EVIDENCE_SHA_FIELDS
        ):
            errors.append(f"{doc_label} 为 updated 时必须带 64 位 sha")


def _validate_deployments(
    value: object, config: dict, label: str, errors: list[str]
) -> None:
    if not isinstance(value, dict):
        errors.append(f"{label}.deployments 必须是对象")
        return
    envs = config.get("deployment_envs")
    components = config.get("components")
    for env, env_value in value.items():
        env_label = f"{label}.deployments.{env}"
        if not _nonempty_str(env):
            errors.append(f"{label}.deployments 的环境名必须是非空字符串")
        if isinstance(envs, list) and env not in envs:
            errors.append(
                f"{label}.deployments 使用了未配置的环境：{env!r}（允许：{envs}）"
            )
        if not isinstance(env_value, dict):
            errors.append(f"{env_label} 必须是对象")
            continue
        if "status" in env_value:
            _validate_fact(env_value, env_label, errors)
            continue
        for component, fact in env_value.items():
            if not _nonempty_str(component):
                errors.append(f"{env_label} 的组件名必须是非空字符串")
            if isinstance(components, list) and component not in components:
                errors.append(
                    f"{env_label} 使用了未配置的组件：{component!r}（允许：{components}）"
                )
            _validate_fact(fact, f"{env_label}.{component}", errors)


def _validate_phases(value: object, label: str, errors: list[str]) -> None:
    if not isinstance(value, list):
        errors.append(f"{label}.phases 必须是数组")
        return
    seen: set[str] = set()
    for index, phase in enumerate(value, start=1):
        phase_label = f"{label}.phases[{index}]"
        if not isinstance(phase, dict):
            errors.append(f"{phase_label} 必须是对象")
            continue
        name = phase.get("name")
        if not _nonempty_str(name):
            errors.append(f"{phase_label}.name 必须是非空字符串")
        else:
            if name in seen:
                errors.append(f"{phase_label}.name 重复：{name!r}")
            seen.add(name)
        state = phase.get("state")
        if state not in PHASE_STATES:
            errors.append(
                f"{phase_label}.state 非法：{state!r}"
                f"（允许：{'/'.join(PHASE_STATES)}）"
            )
        if "note" in phase and not isinstance(phase.get("note"), str):
            errors.append(f"{phase_label}.note 必须是字符串")


def _validate_task(task: object, config: dict, root: Path, errors: list[str]) -> None:
    if not isinstance(task, dict):
        errors.append("任务必须是对象")
        return
    task_id = task.get("id")
    label = f"任务 {task_id}" if _nonempty_str(task_id) else "任务"

    if not isinstance(task_id, str) or not config["_task_id_re"].fullmatch(task_id):
        errors.append(
            f"{label} 的 id 不合法：{task_id!r}"
            f"（正则：{config['task_id_pattern']}）"
        )
    for field in ("title", "phase", "scope", "next_step"):
        if not _nonempty_str(task.get(field)):
            errors.append(f"{label}.{field} 必须是非空字符串")
    if not isinstance(task.get("blocker"), str):
        errors.append(f"{label}.blocker 必须是字符串")
    revision = task.get("revision")
    if not _is_int(revision) or revision < 1:
        errors.append(f"{label}.revision 必须是 >= 1 的整数")
    state = task.get("state")
    if state not in TASK_STATES:
        errors.append(
            f"{label}.state 非法：{state!r}（允许：{'/'.join(TASK_STATES)}）"
        )
    _validate_affected_docs(task.get("affected_docs"), root, label, errors)

    code_context = task.get("code_context")
    for item in _code_context_shape_errors(code_context):
        errors.append(f"{label}.{item}")

    for field in DELIVERY_FIELDS:
        _validate_fact(task.get(field), f"{label}.{field}", errors)
    _validate_deployments(task.get("deployments"), config, label, errors)
    if not isinstance(task.get("evidence"), list):
        errors.append(f"{label}.evidence 必须是数组")
    _validate_phases(task.get("phases"), label, errors)
    if not isinstance(task.get("history"), list):
        errors.append(f"{label}.history 必须是数组")

    phases = task.get("phases")
    if state == "planned" and isinstance(phases, list):
        started = [
            phase.get("name", "?")
            for phase in phases
            if isinstance(phase, dict) and phase.get("state") in ("done", "in_progress")
        ]
        if started:
            errors.append(
                f"{label} 规则 B 违规：state=planned，但阶段已开工/完成：{started}"
            )

    acceptance = task.get("acceptance")
    acceptance_status = acceptance.get("status") if isinstance(acceptance, dict) else None
    if acceptance_status == "passed" and state != "closed":
        errors.append(
            f"{label} 规则 A 违规：acceptance.status=passed，但 state={state!r}（必须为 closed）"
        )

    if state == "closed":
        docs = task.get("affected_docs")
        if isinstance(docs, list):
            for doc in docs:
                if (
                    isinstance(doc, dict)
                    and doc.get("required") is True
                    and doc.get("sync_state") == "pending"
                ):
                    errors.append(
                        f"{label} 关闭门禁失败：必需文档仍为 pending：{doc.get('path')}"
                    )
        if acceptance_status not in ("passed", "not_applicable"):
            errors.append(
                f"{label} 关闭门禁失败：acceptance.status 必须为 passed 或 not_applicable，"
                f"当前 {acceptance_status!r}"
            )
        if isinstance(phases, list):
            unfinished = [
                phase.get("name", "?")
                for phase in phases
                if not isinstance(phase, dict)
                or phase.get("state") not in ("done", "not_applicable")
            ]
            if unfinished:
                errors.append(
                    f"{label} 关闭门禁失败：phases 仍有未完成项：{unfinished}"
                )


def _validate_claims(reg: dict, task_ids: set[str], errors: list[str]) -> None:
    claims = reg.get("claims")
    if not isinstance(claims, dict):
        return
    for task_id, claim in claims.items():
        label = f"claims[{task_id!r}]"
        if task_id not in task_ids:
            errors.append(f"{label} 指向不存在的任务")
        if not isinstance(claim, dict):
            errors.append(f"{label} 必须是对象")
            continue
        for field in ("token", "actor", "worktree"):
            if not _nonempty_str(claim.get(field)):
                errors.append(f"{label}.{field} 必须是非空字符串")
        claimed_at = parse_utc(claim.get("claimed_at_utc"))
        expires_at = parse_utc(claim.get("expires_at_utc"))
        if claimed_at is None:
            errors.append(f"{label}.claimed_at_utc 必须是合法 UTC 时间")
        if expires_at is None:
            errors.append(f"{label}.expires_at_utc 必须是合法 UTC 时间")
        if claimed_at is not None and expires_at is not None and expires_at <= claimed_at:
            errors.append(f"{label}.expires_at_utc 必须晚于 claimed_at_utc")


def validate_registry(reg: object, config: dict, root: Path) -> list[str]:
    errors = _validate_registry_header(reg, config)
    if not isinstance(reg, dict):
        return errors

    task_ids: set[str] = set()
    tasks = reg.get("tasks")
    if isinstance(tasks, list):
        for index, task in enumerate(tasks, start=1):
            if not isinstance(task, dict):
                errors.append(f"第 {index} 条任务必须是对象")
                continue
            task_id = task.get("id")
            before = len(errors)
            _validate_task(task, config, root, errors)
            if isinstance(task_id, str) and task_id:
                if task_id in task_ids:
                    errors.insert(before, f"任务 id 重复：{task_id}")
                else:
                    task_ids.add(task_id)
    _validate_claims(reg, task_ids, errors)
    return errors


def _ensure_operable(reg: object, config: dict) -> None:
    errors = _validate_registry_header(reg, config)
    if errors:
        raise StateError(
            "权威状态结构异常，先运行 validate：\n"
            + "\n".join(f"- {item}" for item in errors)
        )


# ---------------------------------------------------------------------------
# 状态读写
# ---------------------------------------------------------------------------


def _load_registry(paths: dict[str, Path]) -> object:
    if not paths["file"].exists():
        raise StateError(
            f"权威状态不存在：{paths['file']}（先运行 init）"
        )
    return _load_json_file(paths["file"], "权威状态")


def _find_task(reg: dict, task_id: str) -> dict:
    tasks = reg.get("tasks")
    if isinstance(tasks, list):
        for task in tasks:
            if isinstance(task, dict) and task.get("id") == task_id:
                return task
    raise StateError(f"任务不存在：{task_id}")


def _task_ids(reg: dict) -> set[str]:
    tasks = reg.get("tasks")
    ids: set[str] = set()
    if isinstance(tasks, list):
        for task in tasks:
            if isinstance(task, dict) and isinstance(task.get("id"), str):
                ids.add(task["id"])
    return ids


def _commit_registry(
    reg: dict,
    config: dict,
    root: Path,
    paths: dict[str, Path],
    *,
    actor: str,
    action: str,
    task_id: str,
) -> None:
    reg["revision"] = reg["revision"] + 1
    now = format_utc(now_utc())
    reg["updated_at_utc"] = now
    reg["audit"].append(
        {"at_utc": now, "action": action, "actor": actor, "task_id": task_id}
    )
    errors = validate_registry(reg, config, root)
    if errors:
        raise StateError(
            "更新后校验失败，未写入：\n" + "\n".join(f"- {item}" for item in errors)
        )
    _atomic_write(paths["file"], _dump_json(reg), 0o600)


def _actor_from_args(args: argparse.Namespace, required: bool) -> str | None:
    actor = getattr(args, "actor", None)
    if actor is None:
        actor = os.environ.get("PROJECT_STATE_ACTOR")
    if actor is not None:
        actor = actor.strip()
    if required and not actor:
        raise StateError("缺少 actor：使用 --actor 或环境变量 PROJECT_STATE_ACTOR")
    return actor or None


def _parse_data_arg(value: str) -> object:
    if value == "-":
        text = sys.stdin.read()
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise StateError(f"--data 不是合法 JSON（第 {exc.lineno} 行：{exc.msg}）") from None
    if value.startswith("@"):
        path = Path(value[1:]).expanduser()
        return _load_json_file(path, "data 文件")
    try:
        return json.loads(value)
    except json.JSONDecodeError as exc:
        path = Path(value).expanduser()
        if path.is_file():
            return _load_json_file(path, "data 文件")
        raise StateError(
            f"--data 不是合法 JSON（第 {exc.lineno} 行：{exc.msg}）"
        ) from None


# ---------------------------------------------------------------------------
# 子命令实现
# ---------------------------------------------------------------------------


def cmd_init(args: argparse.Namespace) -> int:
    root, common = resolve_repo(getattr(args, "repo", None))
    config = load_config(root, getattr(args, "config", None))
    paths = _state_paths(common)
    paths["dir"].mkdir(parents=True, exist_ok=True)
    with FileLock(paths["lock"]):
        if paths["file"].exists():
            raise StateError(f"权威状态已存在，拒绝覆盖：{paths['file']}")
        registry = {
            "schema": config["schema"],
            "schema_version": config["schema_version"],
            "revision": 0,
            "updated_at_utc": format_utc(now_utc()),
            "tasks": [],
            "claims": {},
            "audit": [],
        }
        errors = validate_registry(registry, config, root)
        if errors:
            raise StateError(
                "初始化配置校验失败：\n" + "\n".join(f"- {item}" for item in errors)
            )
        _atomic_write(paths["file"], _dump_json(registry), 0o600)
    _emit(
        {
            "ok": True,
            "command": "init",
            "state_path": str(paths["file"]),
            "schema": config["schema"],
            "schema_version": config["schema_version"],
        }
    )
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    root, common = resolve_repo(getattr(args, "repo", None))
    config = load_config(root, getattr(args, "config", None))
    paths = _state_paths(common)
    reg = _load_registry(paths)
    errors = validate_registry(reg, config, root)
    if errors:
        print(f"错误：权威状态校验失败（{len(errors)} 项）：", file=sys.stderr)
        for item in errors:
            print(f"  - {item}", file=sys.stderr)
        return 1
    assert isinstance(reg, dict)
    tasks = reg.get("tasks", [])
    _emit(
        {
            "ok": True,
            "command": "validate",
            "task_count": len(tasks) if isinstance(tasks, list) else 0,
            "registry_revision": reg.get("revision"),
        }
    )
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    root, common = resolve_repo(getattr(args, "repo", None))
    config = load_config(root, getattr(args, "config", None))
    reg = _load_registry(_state_paths(common))
    _ensure_operable(reg, config)
    assert isinstance(reg, dict)
    if args.task_id:
        _emit(_find_task(reg, args.task_id))
    else:
        _emit(reg)
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    root, common = resolve_repo(getattr(args, "repo", None))
    config = load_config(root, getattr(args, "config", None))
    actor = _actor_from_args(args, required=True)
    data = _parse_data_arg(args.data)
    if not isinstance(data, dict):
        raise StateError("--data 必须是 JSON 对象")
    unknown = sorted(set(data) - ALLOWED_ADD_FIELDS)
    if unknown:
        raise StateError(f"--data 包含不允许的字段：{', '.join(unknown)}")
    for field in ADD_REQUIRED_FIELDS:
        if field not in data:
            raise StateError(f"--data 缺少必填字段：{field}")

    task_id = data.get("id")
    if not isinstance(task_id, str) or not config["_task_id_re"].fullmatch(task_id):
        raise StateError(
            f"任务 id 不合法：{task_id!r}（正则：{config['task_id_pattern']}）"
        )
    for field in ("title", "phase", "scope", "next_step"):
        if not _nonempty_str(data.get(field)):
            raise StateError(f"{field} 必须是非空字符串")
    state = data.get("state", "planned")
    blocker = data.get("blocker", "")
    if not isinstance(blocker, str):
        raise StateError("blocker 必须是字符串")

    facts = {}
    for field in DELIVERY_FIELDS:
        if field in data:
            facts[field] = _normalize_fact_for_write(data[field], field)
        else:
            facts[field] = new_fact()
    deployments = _normalize_deployments_for_write(data.get("deployments", {}))
    evidence = _normalize_evidence_for_write(data.get("evidence", []))
    phases = _normalize_phases_for_write(data.get("phases", []))
    affected_docs = _normalize_affected_docs_for_add(data["affected_docs"], root)
    if "code_context" in data:
        code_context = _prepare_code_context(data["code_context"], root)
    else:
        code_context = actual_code_context(root)

    timestamp = format_utc(now_utc())
    task = {
        "id": task_id,
        "title": data["title"],
        "phase": data["phase"],
        "scope": data["scope"],
        "state": state,
        "revision": 1,
        "blocker": blocker,
        "next_step": data["next_step"],
        "affected_docs": affected_docs,
        "code_context": code_context,
        "implementation": facts["implementation"],
        "tests": facts["tests"],
        "merge": facts["merge"],
        "deployments": deployments,
        "runtime": facts["runtime"],
        "acceptance": facts["acceptance"],
        "evidence": evidence,
        "phases": phases,
        "history": [
            {
                "at_utc": timestamp,
                "actor": actor,
                "action": "add",
                "revision": 1,
            }
        ],
    }

    paths = _state_paths(common)
    with FileLock(paths["lock"]):
        reg = _load_registry(paths)
        _ensure_operable(reg, config)
        assert isinstance(reg, dict)
        if task_id in _task_ids(reg):
            raise StateError(f"任务 id 已存在：{task_id}")
        reg["tasks"].append(task)
        _commit_registry(
            reg, config, root, paths, actor=actor or "", action="add", task_id=task_id
        )
    _emit(
        {
            "ok": True,
            "command": "add",
            "task_id": task_id,
            "task_revision": 1,
            "state": state,
        }
    )
    return 0


def cmd_claim(args: argparse.Namespace) -> int:
    root, common = resolve_repo(getattr(args, "repo", None))
    config = load_config(root, getattr(args, "config", None))
    actor = _actor_from_args(args, required=True)
    ttl = args.ttl_minutes
    if not 1 <= ttl <= 1440:
        raise StateError("--ttl-minutes 必须在 1–1440 之间")
    paths = _state_paths(common)
    with FileLock(paths["lock"]):
        reg = _load_registry(paths)
        _ensure_operable(reg, config)
        assert isinstance(reg, dict)
        task = _find_task(reg, args.task_id)
        state = task.get("state")
        if state in TERMINAL_TASK_STATES:
            raise StateError(f"任务 {args.task_id} 已是终态 {state!r}，不能认领")
        revision = task.get("revision")
        if not _is_int(revision):
            raise StateError(f"任务 {args.task_id} 的 revision 非法，先运行 validate")
        if revision != args.expected_task_revision:
            raise StateError(
                f"修订冲突：任务 {args.task_id} 当前 revision={revision}，"
                f"期望 {args.expected_task_revision}；先 show 读取最新状态"
            )

        now = now_utc()
        claims = reg["claims"]
        previous = claims.get(args.task_id)
        took_over = False
        if previous is not None:
            if not isinstance(previous, dict):
                raise StateError("现有认领记录结构异常，先运行 validate")
            expires_at = parse_utc(previous.get("expires_at_utc"))
            if expires_at is None:
                raise StateError("现有认领记录的 expires_at_utc 非法，先运行 validate")
            if expires_at > now:
                raise StateError(
                    f"任务 {args.task_id} 已被 {previous.get('actor')!r} 认领，"
                    f"租约至 {previous.get('expires_at_utc')}"
                )
            took_over = True

        # 用纯 hex，避免 token 以 "-" 开头时被 argparse 当成选项。
        token = secrets.token_hex(16)
        claim = {
            "token": token,
            "actor": actor,
            "worktree": str(root),
            "claimed_at_utc": format_utc(now),
            "expires_at_utc": format_utc(
                now + _dt.timedelta(minutes=ttl)
            ),
        }
        claims[args.task_id] = claim
        _commit_registry(
            reg, config, root, paths, actor=actor or "", action="claim", task_id=args.task_id
        )
    _emit(
        {
            "ok": True,
            "command": "claim",
            "task_id": args.task_id,
            "token": token,
            "task_revision": revision,
            "ttl_minutes": ttl,
            "claimed_at_utc": claim["claimed_at_utc"],
            "expires_at_utc": claim["expires_at_utc"],
            "took_over_expired_claim": took_over,
        }
    )
    return 0


def _apply_record_data(
    task: dict, data: dict, root: Path, changed: list[str]
) -> None:
    if "state" in data:
        if not isinstance(data["state"], str):
            raise StateError("state 必须是字符串")
        task["state"] = data["state"]
        changed.append("state")
    if "blocker" in data:
        if not isinstance(data["blocker"], str):
            raise StateError("blocker 必须是字符串")
        task["blocker"] = data["blocker"]
        changed.append("blocker")
    if "next_step" in data:
        if not isinstance(data["next_step"], str):
            raise StateError("next_step 必须是字符串")
        task["next_step"] = data["next_step"]
        changed.append("next_step")
    for field in ("implementation", "tests", "merge", "runtime", "acceptance"):
        if field in data:
            task[field] = _normalize_fact_for_write(data[field], field)
            changed.append(field)
    if "deployments" in data:
        task["deployments"] = _normalize_deployments_for_write(data["deployments"])
        changed.append("deployments")
    if "evidence" in data:
        task["evidence"] = _normalize_evidence_for_write(data["evidence"])
        changed.append("evidence")
    if "phases" in data:
        task["phases"] = _normalize_phases_for_write(data["phases"])
        changed.append("phases")
    if "code_context" in data:
        task["code_context"] = _prepare_code_context(data["code_context"], root)
        changed.append("code_context")
    if "document_sync" in data:
        _apply_document_sync(task, data["document_sync"], root)
        changed.append("document_sync")


def _same_token(left: object, right: object) -> bool:
    return (
        isinstance(left, str)
        and isinstance(right, str)
        and hmac.compare_digest(left, right)
    )


def cmd_record(args: argparse.Namespace) -> int:
    root, common = resolve_repo(getattr(args, "repo", None))
    config = load_config(root, getattr(args, "config", None))
    actor = _actor_from_args(args, required=True)
    data = _parse_data_arg(args.data)
    if not isinstance(data, dict):
        raise StateError("--data 必须是 JSON 对象")
    unknown = sorted(set(data) - ALLOWED_RECORD_FIELDS)
    if unknown:
        raise StateError(f"--data 包含不允许的字段：{', '.join(unknown)}")

    paths = _state_paths(common)
    with FileLock(paths["lock"]):
        reg = _load_registry(paths)
        _ensure_operable(reg, config)
        assert isinstance(reg, dict)
        task = _find_task(reg, args.task_id)
        state = task.get("state")
        if state in TERMINAL_TASK_STATES:
            raise StateError(f"任务 {args.task_id} 已是终态 {state!r}，不能 record")
        claim = reg["claims"].get(args.task_id)
        if not isinstance(claim, dict):
            raise StateError(f"任务 {args.task_id} 没有有效认领，先运行 claim")
        if not _same_token(args.token, claim.get("token")):
            raise StateError("token 无效：与当前认领不匹配（可能已被接管）")
        if claim.get("actor") != actor:
            raise StateError(
                f"actor 与认领不匹配：认领者为 {claim.get('actor')!r}，当前为 {actor!r}"
            )
        claim_worktree = claim.get("worktree")
        if not isinstance(claim_worktree, str) or os.path.realpath(claim_worktree) != str(root):
            raise StateError(
                f"worktree 与认领不匹配：认领于 {claim_worktree!r}，当前为 {str(root)!r}"
            )
        now = now_utc()
        expires_at = parse_utc(claim.get("expires_at_utc"))
        if expires_at is None:
            raise StateError("认领记录的 expires_at_utc 非法，先运行 validate")
        if expires_at <= now:
            raise StateError(
                f"认领租约已过期（{claim.get('expires_at_utc')}），请重新 claim"
            )
        revision = task.get("revision")
        if not _is_int(revision):
            raise StateError(f"任务 {args.task_id} 的 revision 非法，先运行 validate")
        if revision != args.expected_task_revision:
            raise StateError(
                f"修订冲突：任务 {args.task_id} 当前 revision={revision}，"
                f"期望 {args.expected_task_revision}；先 show 读取最新状态再合并"
            )

        changed: list[str] = []
        _apply_record_data(task, data, root, changed)
        new_revision = revision + 1
        task["revision"] = new_revision
        history = task.get("history")
        if not isinstance(history, list):
            raise StateError("任务 history 不是数组，先运行 validate")
        history.append(
            {
                "at_utc": format_utc(now),
                "actor": actor,
                "action": "record",
                "revision": new_revision,
                "changed_fields": sorted(changed),
            }
        )

        released = task.get("state") in TERMINAL_TASK_STATES
        lease_expires: str | None
        if released:
            reg["claims"].pop(args.task_id, None)
            lease_expires = None
        else:
            claim["expires_at_utc"] = format_utc(
                now + _dt.timedelta(minutes=LEASE_EXTENSION_MINUTES)
            )
            lease_expires = claim["expires_at_utc"]

        _commit_registry(
            reg, config, root, paths, actor=actor or "", action="record", task_id=args.task_id
        )
    _emit(
        {
            "ok": True,
            "command": "record",
            "task_id": args.task_id,
            "task_revision": new_revision,
            "state": task["state"],
            "lease_expires_at_utc": lease_expires,
            "claim_released": released,
        }
    )
    return 0


def cmd_release(args: argparse.Namespace) -> int:
    root, common = resolve_repo(getattr(args, "repo", None))
    config = load_config(root, getattr(args, "config", None))
    actor = _actor_from_args(args, required=True)
    paths = _state_paths(common)
    with FileLock(paths["lock"]):
        reg = _load_registry(paths)
        _ensure_operable(reg, config)
        assert isinstance(reg, dict)
        _find_task(reg, args.task_id)
        claim = reg["claims"].get(args.task_id)
        if not isinstance(claim, dict):
            raise StateError(f"任务 {args.task_id} 没有认领记录")
        if not _same_token(args.token, claim.get("token")):
            raise StateError("token 无效：与当前认领不匹配")
        if claim.get("actor") != actor:
            raise StateError(
                f"actor 与认领不匹配：认领者为 {claim.get('actor')!r}，当前为 {actor!r}"
            )
        reg["claims"].pop(args.task_id, None)
        _commit_registry(
            reg, config, root, paths, actor=actor or "", action="release", task_id=args.task_id
        )
    _emit(
        {
            "ok": True,
            "command": "release",
            "task_id": args.task_id,
            "claim_released": True,
        }
    )
    return 0


def cmd_publish(args: argparse.Namespace) -> int:
    root, common = resolve_repo(getattr(args, "repo", None))
    config = load_config(root, getattr(args, "config", None))
    paths = _state_paths(common)
    with FileLock(paths["lock"]):
        reg = _load_registry(paths)
        _ensure_operable(reg, config)
        errors = validate_registry(reg, config, root)
        if errors:
            raise StateError(
                "权威状态未通过校验，拒绝发布快照：\n"
                + "\n".join(f"- {item}" for item in errors)
            )
        assert isinstance(reg, dict)
        snapshot = copy.deepcopy(reg)
        snapshot["claims"] = {}
        target = root / SNAPSHOT_RELPATH
        _atomic_write(target, _dump_json(snapshot), 0o644)
    _emit(
        {
            "ok": True,
            "command": "publish",
            "snapshot_path": str(target),
            "task_count": len(reg.get("tasks", [])),
            "registry_revision": reg.get("revision"),
        }
    )
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _add_global_options(parser: argparse.ArgumentParser, *, suppress: bool) -> None:
    default = argparse.SUPPRESS if suppress else None
    parser.add_argument(
        "--repo",
        metavar="PATH",
        default=default,
        help="仓库/工作树路径（默认当前目录）",
    )
    parser.add_argument(
        "--config",
        metavar="PATH",
        default=default,
        help=f"配置文件（默认 <repo>/{CONFIG_FILE_NAME}）",
    )
    parser.add_argument(
        "--actor",
        metavar="NAME",
        default=default,
        help="操作者；也可用环境变量 PROJECT_STATE_ACTOR",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="project_state.py",
        description=(
            "多对话项目状态总控：Git common-dir 权威状态 + 认领租约 + 乐观锁修订。"
        ),
    )
    _add_global_options(parser, suppress=False)
    subparsers = parser.add_subparsers(dest="command", required=True)

    def add(name: str, help_text: str) -> argparse.ArgumentParser:
        sub = subparsers.add_parser(name, help=help_text)
        _add_global_options(sub, suppress=True)
        return sub

    add("init", "创建权威状态（拒绝覆盖已有）")
    add("validate", "校验 schema 与全部约束")
    show = add("show", "全量查看（JSON）")
    show.add_argument("--task-id", help="只看某条任务")
    add_task = add("add", "登记任务")
    add_task.add_argument("--data", required=True, help="任务 JSON 字符串、@文件 或 -（stdin）")
    claim = add("claim", "认领任务租约")
    claim.add_argument("--task-id", required=True)
    claim.add_argument("--ttl-minutes", type=int, default=DEFAULT_TTL_MINUTES)
    claim.add_argument("--expected-task-revision", type=int, required=True)
    record = add("record", "按 token + 修订号更新任务")
    record.add_argument("--task-id", required=True)
    record.add_argument("--token", required=True)
    record.add_argument("--expected-task-revision", type=int, required=True)
    record.add_argument("--data", required=True, help="更新字段 JSON，或 @文件 / -")
    release = add("release", "释放认领")
    release.add_argument("--task-id", required=True)
    release.add_argument("--token", required=True)
    add("publish", "导出不含认领 token 的快照到仓库 .project-state/project_status.json")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers = {
        "init": cmd_init,
        "validate": cmd_validate,
        "show": cmd_show,
        "add": cmd_add,
        "claim": cmd_claim,
        "record": cmd_record,
        "release": cmd_release,
        "publish": cmd_publish,
    }
    try:
        return handlers[args.command](args)
    except StateError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
