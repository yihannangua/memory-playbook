#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 GitHub Releases 与附件镜像到 Gitee（memory-playbook）。

只依赖 Python 3 标准库。GitHub 是唯一事实源：Gitee 上缺失的 Release 会创建，
名称/正文/预发布标记变化会更新，缺失的附件会补传；已存在的附件不重复上传。
删除或取消发布 GitHub Release 不会删除 Gitee 上的对应内容（避免误删）。

环境变量：
  GITHUB_REPOSITORY  owner/repo（GitHub Actions 自动提供）
  GITHUB_TOKEN       读取 GitHub API 用（公开仓库可为空，但建议提供以避免限流）
  GITEE_USERNAME     Gitee 命名空间（用户名或组织 path）
  GITEE_REPO         Gitee 仓库名；缺省取 GITHUB_REPOSITORY 的最后一段
  GITEE_TOKEN        Gitee 私人令牌（需 projects 权限）
  GITHUB_API_URL / GITEE_API_URL  可选，测试时覆盖 API 地址

退出码：0 成功；1 环境变量缺失或任一 API 调用失败。
"""

from __future__ import annotations

import json
import mimetypes
import os
import shutil
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid

USER_AGENT = "memory-playbook-gitee-mirror"

GITHUB_API = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
GITEE_API = os.environ.get("GITEE_API_URL", "https://gitee.com/api/v5").rstrip("/")
GITHUB_REPO = os.environ.get("GITHUB_REPOSITORY", "")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
GITEE_OWNER = os.environ.get("GITEE_USERNAME", "")
GITEE_REPO = os.environ.get("GITEE_REPO", "") or GITHUB_REPO.split("/")[-1]
GITEE_TOKEN = os.environ.get("GITEE_TOKEN", "")


class MirrorError(RuntimeError):
    """可预期的失败：打印原因后以非零状态退出。"""


def require_env() -> None:
    missing = []
    if not GITHUB_REPO:
        missing.append("GITHUB_REPOSITORY")
    if not GITEE_OWNER:
        missing.append("GITEE_USERNAME")
    if not GITEE_REPO:
        missing.append("GITEE_REPO（或 GITHUB_REPOSITORY）")
    if not GITEE_TOKEN:
        missing.append("GITEE_TOKEN")
    if missing:
        raise MirrorError("缺少环境变量：" + "、".join(missing))


def github_releases():
    """按页拉取全部 GitHub Release（GitHub 默认新到旧，这里返回旧到新）。"""
    releases = []
    page = 1
    while True:
        url = (
            f"{GITHUB_API}/repos/{GITHUB_REPO}/releases"
            f"?per_page=100&page={page}"
        )
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if GITHUB_TOKEN:
            headers["Authorization"] = "Bearer " + GITHUB_TOKEN
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                batch = json.load(resp)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:500]
            raise MirrorError(
                "读取 GitHub Releases 失败：HTTP %s %s" % (exc.code, detail)
            ) from None
        except urllib.error.URLError as exc:
            raise MirrorError("读取 GitHub Releases 失败：%s" % exc.reason) from None
        if not isinstance(batch, list):
            raise MirrorError("GitHub Releases 返回格式异常：不是列表")
        releases.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    releases.reverse()
    return releases


def gitee_call(method, path, params=None, allow_404=False):
    """调用 Gitee API；token 只放在请求里，不写进错误信息。"""
    fields = dict(params or {})
    fields["access_token"] = GITEE_TOKEN
    url = GITEE_API + path
    data = None
    if method in ("GET", "DELETE"):
        url += "?" + urllib.parse.urlencode(fields)
    else:
        data = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            payload = resp.read()
            if resp.status not in (200, 201, 204):
                raise MirrorError(
                    "Gitee API %s %s -> HTTP %s" % (method, path, resp.status)
                )
            return json.loads(payload) if payload else None
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:800]
        if allow_404 and exc.code == 404:
            return None
        raise MirrorError(
            "Gitee API %s %s -> HTTP %s：%s" % (method, path, exc.code, detail)
        ) from None
    except urllib.error.URLError as exc:
        raise MirrorError(
            "Gitee API %s %s 连接失败：%s" % (method, path, exc.reason)
        ) from None


def download_asset(asset, dest):
    url = asset.get("browser_download_url")
    if not url:
        raise MirrorError("GitHub 附件缺少下载地址：%s" % asset.get("name"))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=300) as resp, open(dest, "wb") as out:
            shutil.copyfileobj(resp, out)
    except urllib.error.HTTPError as exc:
        raise MirrorError(
            "下载附件 %s 失败：HTTP %s" % (asset.get("name"), exc.code)
        ) from None
    except urllib.error.URLError as exc:
        raise MirrorError(
            "下载附件 %s 失败：%s" % (asset.get("name"), exc.reason)
        ) from None


def upload_asset(release_id, asset, path):
    filename = asset.get("name") or os.path.basename(path)
    content_type = (
        asset.get("content_type")
        or mimetypes.guess_type(filename)[0]
        or "application/octet-stream"
    )
    boundary = "----memoryplaybook" + uuid.uuid4().hex
    chunks = []

    def field(name, value):
        chunks.append(
            (
                "--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n"
                % (boundary, name, value)
            ).encode("utf-8")
        )

    field("access_token", GITEE_TOKEN)
    safe_name = filename.replace('"', '\\"').replace("\r", "").replace("\n", "")
    chunks.append(
        (
            "--%s\r\nContent-Disposition: form-data; name=\"file\"; "
            "filename=\"%s\"\r\nContent-Type: %s\r\n\r\n"
            % (boundary, safe_name, content_type)
        ).encode("utf-8")
    )
    with open(path, "rb") as handle:
        shutil.copyfileobj(handle, _BytesSink(chunks))
    chunks.append(b"\r\n")
    chunks.append(("--%s--\r\n" % boundary).encode("utf-8"))
    body = b"".join(chunks)
    req = urllib.request.Request(
        "%s/repos/%s/%s/releases/%s/attach_files"
        % (GITEE_API, urllib.parse.quote(GITEE_OWNER, safe=""), urllib.parse.quote(GITEE_REPO, safe=""), release_id),
        data=body,
        method="POST",
        headers={
            "Accept": "application/json",
            "Content-Type": "multipart/form-data; boundary=" + boundary,
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            raw = resp.read()
            if resp.status not in (200, 201):
                raise MirrorError(
                    "上传附件 %s 失败：HTTP %s" % (filename, resp.status)
                )
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:800]
        raise MirrorError(
            "上传附件 %s 失败：HTTP %s %s" % (filename, exc.code, detail)
        ) from None
    except urllib.error.URLError as exc:
        raise MirrorError("上传附件 %s 失败：%s" % (filename, exc.reason)) from None


class _BytesSink:
    """把文件按块追加到 chunks，避免一次读入大附件。"""

    def __init__(self, chunks):
        self.chunks = chunks

    def write(self, data):
        self.chunks.append(bytes(data))
        return len(data)


def release_owned_path():
    return "/repos/%s/%s/releases" % (
        urllib.parse.quote(GITEE_OWNER, safe=""),
        urllib.parse.quote(GITEE_REPO, safe=""),
    )


def gitee_release_fields(rel):
    fields = {
        "tag_name": rel["tag_name"],
        "name": rel.get("name") or rel["tag_name"],
        "body": rel.get("body") or "",
        "prerelease": "true" if rel.get("prerelease") else "false",
        "target_commitish": rel.get("target_commitish") or "main",
    }
    return fields


def mirror_release(rel):
    tag = rel["tag_name"]
    fields = gitee_release_fields(rel)
    base = release_owned_path()
    lookup_path = "%s/tags/%s" % (base, urllib.parse.quote(tag, safe=""))
    existing = gitee_call("GET", lookup_path, allow_404=True)
    if existing is None:
        gitee = gitee_call("POST", base, fields)
        action = "created"
    else:
        unchanged = (
            (existing.get("name") or "") == fields["name"]
            and (existing.get("body") or "") == fields["body"]
            and bool(existing.get("prerelease")) == bool(rel.get("prerelease"))
        )
        if unchanged:
            gitee = existing
            action = "unchanged"
        else:
            gitee = gitee_call(
                "PATCH", "%s/%s" % (base, existing["id"]), fields
            )
            action = "updated"

    print("[%s] release %s (%s)" % (action, tag, gitee.get("id")))
    assets = gitee.get("assets") or []
    existing_names = {item.get("name") for item in assets}
    for asset in rel.get("assets") or []:
        if asset.get("state") not in (None, "uploaded"):
            print("  skip %s（GitHub 附件状态：%s）" % (asset.get("name"), asset.get("state")))
            continue
        name = asset.get("name")
        if not name:
            continue
        if name in existing_names:
            print("  asset %s 已存在，跳过" % name)
            continue
        with tempfile.TemporaryDirectory(prefix="gitee-release-") as tmpdir:
            local = os.path.join(tmpdir, name.replace("/", "_").replace("\\", "_"))
            download_asset(asset, local)
            uploaded = upload_asset(gitee["id"], asset, local)
        existing_names.add(name)
        print("  asset %s 已上传：%s" % (name, (uploaded or {}).get("browser_download_url", "")))
    return action


def main():
    require_env()
    releases = [rel for rel in github_releases() if not rel.get("draft")]
    if not releases:
        print("GitHub 上没有可镜像的 Release。")
        return 0
    counts = {"created": 0, "updated": 0, "unchanged": 0}
    for rel in releases:
        counts[mirror_release(rel)] += 1
    print(
        "完成：新建 %(created)s，更新 %(updated)s，未变 %(unchanged)s" % counts
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except MirrorError as exc:
        print("错误：%s" % exc, file=sys.stderr)
        sys.exit(1)
