#!/usr/bin/env bash
# 把技能打包成可分发的 zip，并做发布前校验。
#
# 为什么需要它：WorkBuddy 上传最常见的失败原因是"zip 解压后多套了一层目录"
# 和"frontmatter 缺字段"。这个脚本在打包前把两件事都check一遍。
#
# 用法：
#   bash package.sh                 # 打包当前技能目录
#   bash package.sh ./dist          # 指定输出目录

set -euo pipefail

SKILL_DIR="$(cd "$(dirname "$0")/.." && pwd)"
OUT_DIR="${1:-$SKILL_DIR/dist}"
NAME="$(basename "$SKILL_DIR")"
ZIP="$OUT_DIR/$NAME.zip"

mkdir -p "$OUT_DIR"

echo "[1/3] 校验 frontmatter ..."
python3 - "$SKILL_DIR/SKILL.md" <<'PY'
import re, sys

path = sys.argv[1]
text = open(path, encoding="utf-8").read()
m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
if not m:
    sys.exit("✗ SKILL.md 开头没有 YAML frontmatter（必须是 --- 包裹）")

block = m.group(1)
required = ["name", "display_name", "display_name_en", "description",
            "description_zh", "description_en", "version", "author"]
keys = set(re.findall(r"^([A-Za-z_][\w-]*)\s*:", block, re.M))
missing = [k for k in required if k not in keys]

if missing:
    sys.exit("✗ 缺少必填字段：%s" % ", ".join(missing))

ver = re.search(r"^version\s*:\s*\"?([\d.]+)\"?", block, re.M)
if not ver or not re.fullmatch(r"\d+\.\d+\.\d+", ver.group(1)):
    sys.exit("✗ version 必须是三段式（如 1.0.0），当前：%s" % (ver.group(1) if ver else "缺失"))
print("  ✓ 8 个必填字段齐全，version = %s" % ver.group(1))
PY

echo "[2/3] 清理临时文件 ..."
find "$SKILL_DIR" -name "__pycache__" -type d -prune -exec rm -rf {} + 2>/dev/null || true
find "$SKILL_DIR" -name "*.pyc" -delete 2>/dev/null || true
# 不要在这里删 node_modules：zip 已用 -x 排除，删本地只会让技能自己跑不了 md2pdf.py

echo "[3/3] 打包（确保 SKILL.md 在 zip 根层）..."
rm -f "$ZIP"
# 显式列出要打包的条目，避免把 dist/、平台生成的同名符号链接、node_modules 带进去
ITEMS="SKILL.md"
[ -f "$SKILL_DIR/icon.png" ] && ITEMS="$ITEMS icon.png"
for d in references scripts templates assets; do
  [ -d "$SKILL_DIR/$d" ] && ITEMS="$ITEMS $d"
done
cd "$SKILL_DIR"
zip -rq "$ZIP" $ITEMS -x "*/node_modules/*" -x "*.DS_Store" -x "__pycache__/*"
cd - >/dev/null

echo
echo "✓ 打包完成：$ZIP"
echo "  大小：$(du -h "$ZIP" | cut -f1)"
echo
echo "zip 内顶层内容（应直接看到 SKILL.md）："
unzip -l "$ZIP" | awk 'NR>3 && $4 !~ /\// {print "  " $4}' | head -10
echo
echo "上传前自查："
echo "  [ ] frontmatter 里没有半角冒号+空格的裸值（会被 YAML 当嵌套键）"
echo "  [ ] name 全局唯一（撞名会报『已被占用』）"
echo "  [ ] examples_zh / examples_en 各不超过 3 条"
echo "  [ ] 脚本无网络请求、无凭据读取、无 eval/exec"
