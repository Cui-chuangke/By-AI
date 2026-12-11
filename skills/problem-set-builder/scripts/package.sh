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
# 输出默认放在技能目录之外：dist/ 和 node_modules/ 留在技能目录里，
# 平台注册时扫描会报 invalid skill format（实测踩过）。
OUT_ROOT="$(cd "$SKILL_DIR/../.." 2>/dev/null && pwd)/output"
OUT_DIR="${1:-$OUT_ROOT}"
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

# examples 数量与一致性：平台限制最多 3 条，且中英必须等数一一对应。
# 实测踩过：中文 4 条、英文 3 条，上传时直接"解析失败"，继续按钮变灰。
def count_items(key):
    m = re.search(r"^%s\s*:\s*\n((?:[ \t]*-[^\n]*\n?)*)" % key, block, re.M)
    return len(re.findall(r"^[ \t]*-[ \t]+", m.group(1), re.M)) if m else 0

zh, en = count_items("examples_zh"), count_items("examples_en")
if zh > 3 or en > 3:
    sys.exit("✗ examples 最多 3 条：中文 %d，英文 %d" % (zh, en))
if zh != en:
    sys.exit("✗ examples_zh 与 examples_en 数量必须一致：当前中文 %d 个、英文 %d 个" % (zh, en))
print("  ✓ examples 中英各 %d 条，一一对应" % zh)
print("  ✓ 8 个必填字段齐全，version = %s" % ver.group(1))
PY

echo "[2/3] 清理临时文件 ..."
find "$SKILL_DIR" -name "__pycache__" -type d -prune -exec rm -rf {} + 2>/dev/null || true
find "$SKILL_DIR" -name "*.pyc" -delete 2>/dev/null || true
# 不要在这里 rm -rf node_modules：zip 已用 -x "*/node_modules/*" 排除，
# 删本地目录只会让打包后的技能自己跑不了 md2pdf.py（依赖得重装一遍）。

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
echo "  [ ] 脚本无凭据读取、无 eval/exec（setup.sh 装依赖时会联网，属预期）"
echo "  [ ] zip 里不含 node_modules：对方首次用需先跑 setup.sh"
