#!/usr/bin/env bash
# 构建 skill/ 目录与 skill.zip。
#
# 单一源：根目录下的 SKILL.md、memory-playbook-guide.md、使用指南.md、CHANGELOG.md
# 与随包发行的参考实现（scripts/*、references/*、templates/*）是唯一真相；
# skill/ 只是这些文件的打包副本，禁止手工编辑，改了源文件就跑本脚本。
#
# 打包用 python3 的 zipfile 而非 zip 命令：macOS 自带的 Info-ZIP 3.0 不写 UTF-8
# 文件名标志，中文文件名（使用指南.md）在 Windows/第三方解压工具里会乱码。
#
# 用法：bash scripts/build-skill.sh
# 退出码：0 成功；1 校验失败（缺源文件 / 副本不一致 / 包内含垃圾或文件名无 UTF-8 标志）。

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKILL_DIR="$ROOT/skill"
ZIP="$ROOT/skill.zip"
FILES=(
  "SKILL.md"
  "memory-playbook-guide.md"
  "使用指南.md"
  "CHANGELOG.md"
  "scripts/project_state.py"
  "scripts/sync_control_board.py"
  "references/project-state.md"
  "references/project-state-output-format.md"
  "templates/AGENTS.project-state.md"
  "templates/pre-commit"
  "templates/pre-commit-project-state"
  "templates/control-board-ci.yml"
)

die() { printf '错误：%s\n' "$*" >&2; exit 1; }
say() { printf '%s\n' "$*"; }

# --- 安全护栏：只允许操作本仓库内的 skill/ 与 skill.zip ---
[ -f "$ROOT/memory-playbook-guide.md" ] || die "根目录不像本仓库：缺少 memory-playbook-guide.md"
[ "$SKILL_DIR" = "$ROOT/skill" ] || die "skill 目录路径异常：$SKILL_DIR"

for f in "${FILES[@]}"; do
  [ -f "$ROOT/$f" ] || die "缺少源文件：$f"
done
command -v python3 >/dev/null 2>&1 || die "未找到 python3（用于生成带 UTF-8 文件名的 zip）"

# --- 先在临时目录组装，校验通过后再替换，避免半成品 ---
STAGING="$(mktemp -d)"
trap 'rm -rf "$STAGING"' EXIT
mkdir -p "$STAGING/skill"

for f in "${FILES[@]}"; do
  mkdir -p "$STAGING/skill/$(dirname "$f")"
  cp -p "$ROOT/$f" "$STAGING/skill/$f"
done

# --- 替换 skill/（路径已在上面校验为本仓库的 skill 目录） ---
if [ -e "$SKILL_DIR" ]; then
  rm -rf "$SKILL_DIR"
fi
mv "$STAGING/skill" "$SKILL_DIR"

# --- 重建 zip：先备份旧包，再写入带 UTF-8 标志的文件名 ---
if [ -f "$ZIP" ]; then
  cp -p "$ZIP" "$ZIP.bak"
  say "已备份旧包：skill.zip.bak"
fi
rm -f "$ZIP"
(
  cd "$ROOT"
  python3 - "$ZIP" <<'PY'
import pathlib
import sys
import zipfile

out = pathlib.Path(sys.argv[1])
src = pathlib.Path("skill")
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(src, "skill/")
    for p in sorted(src.rglob("*")):
        if p.is_file() and p.name != ".DS_Store":
            z.write(p, p.as_posix())
PY
)

# --- 校验 1：副本与源文件逐字节一致 ---
for f in "${FILES[@]}"; do
  cmp -s "$ROOT/$f" "$SKILL_DIR/$f" || die "副本与源文件不一致：$f"
done

# --- 校验 2：包内无垃圾条目，中文文件名带 UTF-8 标志 ---
(
  cd "$ROOT"
  python3 - "$ZIP" <<'PY'
import sys
import zipfile

z = zipfile.ZipFile(sys.argv[1])
names = z.namelist()
bad = [n for n in names if "__MACOSX" in n or n.endswith(".DS_Store")]
if bad:
    print("包含垃圾条目：%s" % bad)
    raise SystemExit(1)
for item in z.infolist():
    if any(ord(c) > 127 for c in item.filename) and not (item.flag_bits & 0x800):
        print("文件名缺少 UTF-8 标志：%s" % item.filename)
        raise SystemExit(1)
print("")
print("包内容：")
for n in names:
    print("  " + n)
PY
) || die "skill.zip 校验失败"

say ""
say "构建完成，副本与源文件 sha256 一致："
(
  cd "$ROOT"
  shasum -a 256 "${FILES[@]}" "skill/${FILES[@]}"
) | awk '{print "  " $1 "  " $2}'
