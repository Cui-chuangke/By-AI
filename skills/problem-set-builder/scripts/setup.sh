#!/usr/bin/env bash
# 一次性准备依赖。环境重置后请重跑。
#
#   bash setup.sh           # 只补缺的（已装则跳过）
#   bash setup.sh --force   # 全部重装
#
# 每一步都带超时：卡住时能在几分钟内给出明确失败，而不是挂着不动。

set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"          # scripts/ 目录
ROOT="$(cd "$HERE/.." && pwd)"                  # 技能根目录
FORCE="${1:-}"
FAIL=0

echo "== 依赖自检 =="
for bin in python3 node pandoc; do
  if command -v "$bin" >/dev/null 2>&1; then
    echo "  ✓ $bin"
  else
    echo "  ✗ $bin 未安装"
    case "$bin" in
      pandoc) echo "     → apt install pandoc  /  brew install pandoc" ;;
      node)   echo "     → apt install nodejs npm  /  或用 nvm 装 LTS" ;;
    esac
    FAIL=1
  fi
done
[ "$FAIL" = 1 ] && exit 1

# 直接从 npm 镜像下 tgz 解包，绕开 npm 的依赖树解析（那一步最容易卡死）
fetch_tgz() {   # $1=包名 $2=版本
  local name="$1"
  local ver="$2"
  local tmp="/tmp/${name}-${ver}.tgz"
  local url="https://registry.npmmirror.com/${name}/-/${name}-${ver}.tgz"
  [ -s "$tmp" ] || curl -sL --max-time 180 -o "$tmp" "$url" || { echo "  ✗ 下载 $name 失败"; return 1; }
  mkdir -p "$HERE/node_modules/$name" || return 1
  tar xzf "$tmp" -C "$HERE/node_modules/$name" --strip-components=1 || return 1
  echo "  ✓ $name $ver（tarball 直装）"
}

echo
echo "[1/4] sympy + antlr（解题验算用）..."
if [ "$FORCE" != "--force" ] && python3 -c "import sympy; from sympy.parsing.latex import parse_latex; parse_latex('1')" 2>/dev/null; then
  echo "  ✓ 已就绪 $(python3 -c 'import sympy;print(sympy.__version__)')"
else
  # antlr4 必须锁 4.11，sympy 的 LaTeX 解析器不认 4.13
  if timeout 300 python3 -m pip install -q sympy "antlr4-python3-runtime==4.11.0"; then
    echo "  ✓ sympy + antlr 4.11"
  else
    echo "  ✗ 安装失败或超时；验算功能不可用，其余功能不受影响"
  fi
fi

echo
echo "[2/4] weasyprint ..."
if [ "$FORCE" != "--force" ] && python3 -c "import weasyprint" 2>/dev/null; then
  echo "  ✓ 已就绪 $(python3 -c 'import weasyprint;print(weasyprint.__version__)')"
else
  if timeout 300 python3 -m pip install -q weasyprint; then
    echo "  ✓ $(python3 -c 'import weasyprint;print(weasyprint.__version__)')"
  else
    echo "  ✗ 安装失败或超时（300s）。检查 pip 源：python3 -m pip config list"
    exit 1
  fi
fi

echo
echo "[3/4] mathjax-full ..."
if [ "$FORCE" != "--force" ] && { [ -d "$ROOT/node_modules/mathjax-full" ] || [ -d "$HERE/node_modules/mathjax-full" ]; }; then
  echo "  ✓ 已就绪"
else
  # 实测教训：某些环境 `npm install` 会卡在依赖树解析上，十分钟不返回。
  # 所以先给 npm 一个短限时，超时就走 tarball 直装（下面这套版本组合已验证可用）。
  echo "  尝试 npm 安装（限时 180s）..."
  cd "$ROOT" || exit 1
  if timeout 180 npm install --no-audit --no-fund --loglevel=error \
       --fetch-timeout=30000 --fetch-retries=0 mathjax-full; then
    echo "  ✓ mathjax-full 安装完成"
  else
    echo "  npm 未在限时内完成，改用 tarball 直装 ..."
    fetch_tgz mathjax-full 3.2.2 \
      && fetch_tgz esm 3.2.25 \
      && fetch_tgz mhchemparser 4.2.1 \
      && fetch_tgz mj-context-menu 0.6.1 \
      || { echo "  ✗ tarball 直装也失败，检查网络后重跑"; exit 1; }
  fi
  cd - >/dev/null || true
fi

echo
echo "[4/4] 冒烟测试 ..."
python3 -c "import weasyprint, lxml; print('  ✓ weasyprint + lxml 可导入')" || exit 1
node -e "require('mathjax-full/js/mathjax.js'); console.log('  ✓ mathjax 可加载')" || exit 1
python3 -c "from sympy.parsing.latex import parse_latex; print('  ✓ sympy LaTeX 解析可用')" 2>/dev/null || echo "  ! sympy 不可用，verify_math.py 会被跳过"
echo
echo "依赖就绪，可以跑 md2pdf.py 了。"
