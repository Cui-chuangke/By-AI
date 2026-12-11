#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
解题结果验算器 v2：用 sympy 重算「求极限 / 求积分 / 求和 / 求导 / 解方程」类题目的答案，
和作者写在「结果」里的值比对。

它查什么：算式本身算错了（答案写错、抄错、漏系数），答案复述题干，答案类型对不上。
它不查什么：证明题、概念题、应用题、答案形式无法符号化比对的题——一律跳过，不猜。

设计原则：**宁可漏报，不可误报**。
解析不出来、比对不确定的，统统记为「跳过」，不算错。

v2 相对 v1 的增强（对照 huggingface/Math-Verify 补齐）：
  1. \\sqrt2 / \\sqrt\\pi 简写补齐（v1 只补了 \\frac，这是最大的漏判源）
  2. 区间 (1,2]、有限集 \\{1,2\\}、并集 \\cup、空集 的解析与比较
  3. 百分号 10\\% -> 10/100
  4. \\mathbb{R} -> Reals 等数集符号
  5. 结构相等层（expr.equals）插在化简之前，更快也更少误判
  6. 答案复述题干检测（把条件抄一遍当答案，学生最常见的假作答）
  7. 解析失败时换更激进的规范化重试一次

依赖：sympy + antlr4-python3-runtime==4.11.0
      （sympy 的 LaTeX 解析器锁这个版本；装错版本会 import 失败，
        这是所有用 latex2sympy 的项目共同的坑，不是本脚本的问题）

用法：
  python3 verify_math.py ./数学分析
  python3 verify_math.py ./数学分析 --strict      # 有不一致时退出码 1
  python3 verify_math.py ./数学分析 --show-skip   # 列出跳过的题及原因
  python3 verify_math.py ./数学分析 --json        # 机器可读输出，供其他脚本消费
  python3 verify_math.py ch01.md                  # 也接受单个文件
"""
import argparse
import glob
import json
import os
import re
import sys

ITEM_RE = re.compile(r'^###\s*(例题|变式)\s*(\d+\.\d+(?:-\d+)?)')
LATEX_INLINE = re.compile(r'(?<!\\)\$(?!\$)([^$\n]+?)(?<!\\)\$(?!\$)')
LATEX_BLOCK = re.compile(r'\$\$(.+?)\$\$', re.S)

# LaTeX 里对 sympy 无意义、但会让解析失败的装饰（正则形式）
STRIP = [
    r'\\displaystyle', r'\\textstyle', r'\\scriptstyle', r'\\limits',
    r'\\nolimits', r'\\left', r'\\right', r'\\!',
    r'\\,', r'\\;', r'\\:', r'\\quad', r'\\qquad',
]

# 纯字符串替换
REPL = [
    ('\\dfrac', '\\frac'), ('\\tfrac', '\\frac'),
    ('\\cfrac', '\\frac'), ('\\cdot', '*'), ('\\times', '*'),
]

# 数集符号：sympy 的 parse_latex 会把 \mathbb{R} 拆成 R*mathbb
NUMBER_SETS = {
    r'\mathbb{R}': 'Reals', r'\mathbb{Z}': 'Integers',
    r'\mathbb{N}': 'Naturals', r'\mathbb{Q}': 'Rationals',
    r'\mathbb{C}': 'Complexes', r'\mathbb{P}': 'Primes',
}

VERIFIABLE = ('Limit', 'Integral', 'Sum', 'Derivative', 'Product')
RELATION = ('Equality', 'StrictLessThan', 'StrictGreaterThan',
            'LessThan', 'GreaterThan', 'Unequality')
SETLIKE = ('Interval', 'FiniteSet', 'Union', 'EmptySet', 'Complement')


# ---------------------------------------------------------------- 规范化

def _brace_shorthand(s):
    """\\sqrt2 -> \\sqrt{2}，\\sqrt\\pi -> \\sqrt{\\pi}，\\frac\\pi2 -> \\frac{\\pi}{2}

    v1 只补了 \\frac，漏了 \\sqrt。实测这是「答案式无法解析」的最大来源：
    题库里 \\dfrac{\\sqrt\\pi}{2} 这种写法很常见，sympy 直接报
    "I expected one of these: '{' '['"。
    """
    def rep_sqrt(m):
        return '\\sqrt{' + m.group(1) + '}'
    # \sqrt 后紧跟的单个 token（\命令 或 单个字母数字），但排除 \sqrt{ 和 \sqrt[
    s = re.sub(r'\\sqrt\s*(?!\[)(?!\{)(\\[A-Za-z]+|[A-Za-z0-9])', rep_sqrt, s)

    def rep_frac(m):
        return '\\frac{' + m.group(1) + '}{' + m.group(2) + '}'
    s = re.sub(r'\\frac\s*(?!\{)(\\[A-Za-z]+|[A-Za-z0-9])\s*(?!\{)(\\[A-Za-z]+|[A-Za-z0-9])',
               rep_frac, s)
    return s


def normalize(tex, aggressive=False):
    s = tex.strip()
    # 绝对值/范数：sympy 不认 \lvert，统一换成 |
    for a in ('lvert', 'rvert', 'lVert', 'rVert'):
        s = s.replace('\\' + a, '|')
    for pat in STRIP:
        s = re.sub(pat, '', s)
    for a, b in REPL:
        s = s.replace(a, b)
    # 数集符号（要在 \mathbb{...} 剥离之前做，否则花括号没了就匹配不到）
    for a, b in NUMBER_SETS.items():
        s = s.replace(a, b)
    # \mathrm{d}x / \text{cm} / \operatorname{d} 这类包裹，直接取内容
    s = re.sub(r'\\mathrm\s*\{([^{}]*)\}', r'\1', s)
    s = re.sub(r'\\text\s*\{([^{}]*)\}', r'\1', s)
    s = re.sub(r'\\operatorname\s*\{([^{}]*)\}', r'\1', s)
    # 无花括号的 \mathrm{d}x：剥掉命令名本身（sympy 会当成 mathrm*(d*x)）
    s = re.sub(r'\\mathrm\s*(?=[A-Za-z])', '', s)
    # 百分号：10\% 或 10% -> (10/100)
    s = re.sub(r'(?<![\w\)\}\]\\])(\d+(?:\.\d+)?)\s*\\?%', r'(\1/100)', s)
    # 简写补花括号
    s = _brace_shorthand(s)

    if aggressive:
        # 兜底：去掉所有残留的未知单字符命令前的反斜杠会误伤，只处理最常见的
        s = re.sub(r'\\(?:mathstrut|phantom\s*\{[^{}]*\}|color\s*\{[^{}]*\})', '', s)
        s = re.sub(r'\s+', '', s)
    return s.strip()


# ---------------------------------------------------------------- 解析

def _split_top(s, sep=','):
    """按顶层分隔符切分，忽略 {} () [] 内部的。"""
    out, depth, buf = [], 0, []
    for ch in s:
        if ch in '{([':
            depth += 1
        elif ch in '})]':
            depth -= 1
        if ch == sep and depth == 0:
            out.append(''.join(buf))
            buf = []
        else:
            buf.append(ch)
    if buf:
        out.append(''.join(buf))
    return [x.strip() for x in out if x.strip()]


def _parse_scalar(tex, aggressive=False):
    """标量表达式：LaTeX -> sympy，并把 pi / e 统一成 sympy 常量。"""
    from sympy.parsing.latex import parse_latex
    from sympy import Symbol, pi as PI, E
    try:
        expr = parse_latex(normalize(tex, aggressive))
    except Exception:
        return None
    if expr is None:
        return None
    try:
        expr = expr.subs({Symbol('pi'): PI, Symbol('e'): E})
    except Exception:
        pass
    # \varnothing / \emptyset 会被解析成同名 Symbol，转成真正的空集
    try:
        from sympy import EmptySet, Symbol as S
        if expr in (S('varnothing'), S('emptyset')):
            return EmptySet
    except Exception:
        pass
    return expr


def _parse_setlike(t):
    """区间 / 有限集 / 并集 / 空集。sympy 的 parse_latex 完全不吃这些语法
    （实测 (1,2)、[1,2]、\\{1,2\\} 全部报错），只能自己拆。

    不是集合形态则返回 None，交回标量解析。
    """
    from sympy import Interval, FiniteSet, Union, EmptySet, oo, S

    s = t.strip()
    s = re.sub(r'\\left|\\right', '', s).strip()

    if s in ('\\varnothing', '\\emptyset', '\\{\\}'):
        return EmptySet

    # 并集：A \cup B \cup ...
    parts = re.split(r'\\cup', s)
    if len(parts) > 1:
        objs = [_parse_setlike(p) for p in parts]
        if all(o is not None for o in objs):
            try:
                return Union(*objs)
            except Exception:
                return None
        return None

    # 有限集：\{a,b,c\}
    m = re.fullmatch(r'\\\{(.*)\\\}', s, re.S)
    if m:
        vals = []
        for e in _split_top(m.group(1)):
            v = _parse_scalar(e)
            if v is None:
                return None
            vals.append(v)
        try:
            return FiniteSet(*vals)
        except Exception:
            return None

    # 区间：(a,b) [a,b] (a,b] [a,b)
    m = re.fullmatch(r'([\(\[])\s*(.+?)\s*,\s*(.+?)\s*([\)\]])\s*', s, re.S)
    if m:
        lo_raw, hi_raw = m.group(2), m.group(3)
        if lo_raw in ('-\\infty', '-\\inf', '-oo'):
            lo = -oo
        elif lo_raw in ('\\infty', '\\inf', 'oo'):
            lo = oo
        else:
            lo = _parse_scalar(lo_raw)
        if hi_raw in ('\\infty', '\\inf', 'oo'):
            hi = oo
        elif hi_raw in ('-\\infty', '-\\inf', '-oo'):
            hi = -oo
        else:
            hi = _parse_scalar(hi_raw)
        if lo is None or hi is None:
            return None
        try:
            return Interval(lo, hi,
                            left_open=(m.group(1) == '('),
                            right_open=(m.group(4) == ')'))
        except Exception:
            return None
    return None


def parse(tex):
    """解析 LaTeX。先试集合形态，再试标量；标量失败时用激进规范化重试一次。"""
    t = normalize(tex)
    sl = _parse_setlike(t)
    if sl is not None:
        return sl
    e = _parse_scalar(tex)
    if e is not None:
        return e
    # 重试：更激进的清洗（去掉所有空白、残留装饰）
    return _parse_scalar(tex, aggressive=True)


# ---------------------------------------------------------------- 切块

def split_items(md):
    """按 ### 例题/变式 切块，返回 [(编号, 整块文本)]"""
    out, cur, buf = [], None, []
    for ln in md.split('\n'):
        m = ITEM_RE.match(ln)
        if m:
            if cur:
                out.append((cur, '\n'.join(buf)))
            cur, buf = m.group(2), [ln]
        elif ln.startswith('### ') or ln.startswith('## '):
            if cur:
                out.append((cur, '\n'.join(buf)))
            cur, buf = None, []
        elif cur:
            buf.append(ln)
    if cur:
        out.append((cur, '\n'.join(buf)))
    return out


def _tex_in(seg):
    tex = [m.group(1) for m in LATEX_BLOCK.finditer(seg)]
    tex += [m.group(1) for m in LATEX_INLINE.finditer(seg)]
    return tex


def stem_tex(block):
    """题干：第一个 ### 之后、**分析** 之前的所有公式"""
    head = re.split(r'\*\*分析\*\*', block, maxsplit=1)[0]
    head = re.sub(r'^###.*$', '', head, flags=re.M)
    return _tex_in(head)


def answer_tex(block):
    """结果段里的公式"""
    m = re.search(r'\*\*结果\*\*[：:](.*?)(?=\n#{2,3}\s|\Z)', block, re.S)
    if not m:
        return []
    return _tex_in(m.group(1))


# ---------------------------------------------------------------- 计算

class _Timeout(Exception):
    pass


def _with_timeout(sec, fn, *a, **kw):
    """给单个计算加超时。sympy 遇到算不动的积分会永久挂起，不设上限整个校验就卡死。"""
    import signal

    def _h(signum, frame):
        raise _Timeout()

    old = signal.signal(signal.SIGALRM, _h)
    signal.alarm(sec)
    try:
        return fn(*a, **kw)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


def compute(expr):
    """把 Limit/Integral/Sum/Derivative 真正算出来。
    任何异常（sympy 算不了、超时、mrv 不支持）都当作「算不出来」，不能让它炸掉整个脚本。"""
    def _go():
        from sympy import Integral, Limit, Sum, Derivative, Product
        if type(expr).__name__ in VERIFIABLE:
            res = expr.doit()
            if res is None:
                return None
            # doit 之后仍含未求值运算就算没算出来。
            # 注意不能只看 type(res)：-\int f dx 的结果类型是 Mul，
            # 里面裹着未求值的 Integral，只看外层类型会把它当成算完的结果。
            # 但 Piecewise 例外：含参积分的某个分支可能合法地保留 Integral，
            # 交给后面的 Piecewise 拆分支逻辑处理，不能在这里一刀切掉。
            from sympy import Piecewise
            if res.has(Integral, Limit, Sum, Derivative, Product) and not res.has(Piecewise):
                return None
            return res
        return None
    try:
        return _with_timeout(15, _go)
    except Exception:
        return None


def numeric_value(expr):
    try:
        return _with_timeout(20, _numeric_value_inner, expr)
    except Exception:
        return None


def _numeric_value_inner(expr):
    """对定积分/求和做数值计算，用于交叉验证。
    sympy 的符号积分会出错（实测 ∫_0^{4π}|sin x| 给 4，正确是 8），数值结果更可靠。"""
    import mpmath
    from sympy import lambdify, oo
    try:
        name = type(expr).__name__
        if name not in ('Integral', 'Sum'):
            return None
        lim = expr.limits[0]
        if len(lim) != 3:
            return None
        var, a, b = lim
        f = lambdify(var, expr.function, 'mpmath')
        lo, hi = float(a), float(b)
        if lo == 0.0:
            lo = 1e-12        # 避开端点奇异性（ln x、x^a 在 0 处）
        if name == 'Integral':
            return mpmath.quad(f, [lo, hi])
        if b is oo:
            return mpmath.nsum(f, [int(a), mpmath.inf])
        return mpmath.nsum(f, [int(a), int(b)])
    except Exception:
        return None


# ---------------------------------------------------------------- 比较

def _is_setlike(x):
    return type(x).__name__ in SETLIKE


def _small(e, limit=30):
    """表达式规模检查。

    expr.equals() 在复杂积分（Piecewise 套 Piecewise）上会陷入符号搜索，
    实测单题超过 4 分钟不返回，而 SIGALRM 打断不了 sympy 深处的 C 层循环。
    所以只在节点数很少的表达式上才敢调 equals。
    """
    try:
        return e.count_ops() <= limit
    except Exception:
        return False


def same(a, b, allow_const=False):
    try:
        return _with_timeout(12, _same_inner, a, b, allow_const)
    except Exception:
        return None


def _same_inner(a, b, allow_const=False):
    """判断两个式子是否等价。
    allow_const=True 用于不定积分：原函数差一个常数也算对。

    比较层级（从快到慢，任一命中即返回）：
      0. 空值/奇异值 -> None（不确定）
      1. 集合类：直接集合语义比较
      2. 结构相等 expr.equals()
      3. simplify(a-b) == 0
      4. 差为数字（含 allow_const 判定）
      5. 单变量差导数为 0
      6. 随机点数值抽查
    """
    import random
    from sympy import simplify, diff, N, nan, oo, zoo

    if a is None or b is None:
        return None          # 解析失败时必须判「不确定」，不能因为 None==None 就判对
    for v in (a, b):
        try:
            if v is nan or v is zoo or v == nan or v == zoo:
                return None
        except Exception:
            pass

    # 1) 集合类
    if _is_setlike(a) or _is_setlike(b):
        if not (_is_setlike(a) and _is_setlike(b)):
            return False     # 一边是集合一边不是，类型都对不上，判错
        try:
            if a == b:
                return True
            if a.is_subset(b) and b.is_subset(a):
                return True
        except Exception:
            pass
        try:
            # 有限集/区间的兜底：对称差为空
            from sympy import Union as U, Complement, S
            if Complement(U(a, b), a).is_empty and Complement(U(a, b), b).is_empty:
                return True
        except Exception:
            pass
        return False

    if a is oo or b is oo or a is -oo or b is -oo:
        return a == b

    try:
        if a == b:
            return True
    except Exception:
        pass

    # 2) 结构相等：比 simplify 快，且对三角/对数恒等式判定更准。
    #    只在小表达式上试——equals 在复杂积分上会挂死（见 _small 注释）。
    if not allow_const and _small(a) and _small(b):
        try:
            if a.equals(b) is True:
                return True
        except Exception:
            pass

    try:
        d = simplify(a - b)
        if d == 0:
            return True
        free = d.free_symbols
        if d.is_number:
            # 纯虚数差是 sympy 的分支切割误差（如 +iπ），不当作错
            try:
                if d.is_imaginary:
                    return None
            except Exception:
                pass
            return True if allow_const else False
        if len(free) == 1:
            v = list(free)[0]
            if simplify(diff(d, v)) == 0:
                return True if allow_const else False
    except Exception:
        pass

    # 6) 符号化简不动时，用随机点数值抽查（三角恒等式等）
    try:
        free = (a - b).free_symbols
        if free:
            # 抽查点必须由表达式内容决定，不能靠全局随机数：
            # 否则同一份稿子两次跑，通过数会变（实测 70/69 都出现过），
            # 谁也不知道哪个才是真结果。
            import zlib
            rng = random.Random(zlib.crc32(str(a - b).encode('utf-8')))
            checked = 0
            for _ in range(6):
                sub = {s: rng.uniform(0.31, 0.89) for s in free}
                try:
                    va = complex(a.subs(sub).evalf())
                    vb = complex(b.subs(sub).evalf())
                except Exception:
                    continue
                # 取点落到实数域外（如 log 负数）就没法比较，跳过这个点
                if max(abs(va.imag), abs(vb.imag)) > 1e-6:
                    continue
                checked += 1
                if abs(va.real - vb.real) > 1e-8 * max(1.0, abs(vb.real)):
                    return False
            return True if checked else None
        return abs(complex(N(a - b))) < 1e-9
    except Exception:
        return None


def _symbol_sensitive(*exprs):
    """表达式里是否有「分支/符号敏感」的成分。

    含 Abs、sign、floor、ceiling、sqrt(a**2) 这类项时，sympy 拿不到 a 的符号假设，
    化简必然停在半路。此时「化简不动」既可能是真错，也可能只是形式不同
    （例：atan(1/a) 与 pi/2 - atan(a) 在 a>0 时相等，但 sympy 不知道 a>0）。
    这种场合必须判「不确定」，不能判「不一致」——否则假阳性会淹没真错误。
    """
    from sympy import Abs, sign, floor, ceiling, sqrt, I, Pow, S
    has_i = []
    for e in exprs:
        if e is None:
            continue
        try:
            if e.has(Abs, sign, floor, ceiling):
                return True
            # sqrt(a**2) 在 sympy 内部是 Pow(a**2, 1/2)，atoms(sqrt) 抓不到，
            # 必须走 atoms(Pow) 判断「1/2 次方 + 底数是平方」。
            for pw in e.atoms(Pow):
                if pw.exp == S.Half and getattr(pw.base, 'is_Pow', False) and pw.base.exp == 2:
                    return True
            has_i.append(bool(e.has(I)))
        except Exception:
            pass
    # 一边算出复数、一边是实数形式：典型的分支切割差异（如 asin 被写成 acosh），
    # 不是算错，只是 sympy 不知道变量取值范围。
    if has_i and any(has_i) and not all(has_i):
        return True
    return False


def solve_relation(rel):
    """解方程 / 不等式，返回实数解集（Interval / FiniteSet / Union）。

    只处理单变量的情形：多变量方程的解集是曲面，和「答案写成一个区间」对不上，
    强行比会误判。返回 None 表示解不了，交由调用方记「跳过」。
    """
    from sympy import solveset, S
    try:
        free = rel.free_symbols
        if len(free) != 1:
            return None
        v = list(free)[0]
        res = _with_timeout(10, lambda: solveset(rel, v, domain=S.Reals))
        return res
    except Exception:
        return None


def restates_stem(given, stems):
    """答案是否只是把题干条件抄了一遍。

    学生最常见的假作答：题目问「解不等式」，他把 1<x<2 原样写回去。
    对验算器来说这必须判错，否则等于给复述发奖励。
    （对应 Math-Verify 里 verify 的「非对称」设计，只是我们用在了出题场景。）
    """
    try:
        from sympy import srepr
        kind = type(given).__name__
        if kind not in ('Equality', 'StrictLessThan', 'StrictGreaterThan',
                        'LessThan', 'GreaterThan', 'Unequality'):
            return False
        g = srepr(given)
        for t in stems:
            e = parse(t)
            if e is not None and srepr(e) == g:
                return True
    except Exception:
        pass
    return False


# ---------------------------------------------------------------- 主流程

def check_file(path, show_skip=False):
    md = open(path, encoding='utf-8').read()
    rows = []
    for no, block in split_items(md):
        stems = stem_tex(block)
        if not stems:
            rows.append((no, 'skip', '题干里没有公式'))
            continue
        target, wexpr = None, None
        for t in reversed(stems):
            e = parse(t)
            if e is not None and type(e).__name__ in VERIFIABLE:
                target, wexpr = t, e
                break
        if wexpr is None:
            # 证明题的「结果」段常常把结论重写一遍，走解方程路径会被误判成
            # 「复述题干」。先按题干用词挡掉。
            if any(w in block for w in ('证明', '求证', '试证', '证毕', '证：', '证:')):
                rows.append((no, 'skip', '证明题'))
                continue
            # 不是求极限/积分这类运算，再试一次「解方程 / 解不等式」。
            # 取题干最后一个关系式：前面的一般是已知条件，最后那个才是要解的。
            rel = None
            for t in reversed(stems):
                e = parse(t)
                if e is not None and type(e).__name__ in RELATION:
                    rel = e
                    break
            if rel is None:
                rows.append((no, 'skip', '题干不是可算的运算（证明题/概念题）'))
                continue
            ans = answer_tex(block)
            if not ans:
                rows.append((no, 'skip', '结果段没有公式'))
                continue
            given = parse(ans[0])
            if given is None:
                rows.append((no, 'skip', '答案式无法解析：%s' % ans[0][:40]))
                continue
            solved = solve_relation(rel)
            if solved is None:
                rows.append((no, 'skip', '方程/不等式解不出来'))
                continue
            # 解集是全体实数或空集，多半是抓到了条件式而不是待解式，不猜
            try:
                from sympy import S
                if solved is S.Reals or solved is S.EmptySet:
                    rows.append((no, 'skip', '解集为全集/空集，可能抓错了待解式'))
                    continue
            except Exception:
                pass
            # 只有答案本身是「解集」形态才比对。
            # 答案是普通表达式，说明这题根本不是求解集（多半是求导/求值题，
            # 题干里的等式只是已知条件），交给别的分支或跳过。
            if _is_setlike(given):
                verdict = same(solved, given)
                if verdict is None:
                    rows.append((no, 'skip', '解集比对不确定'))
                elif verdict:
                    rows.append((no, 'pass', ''))
                else:
                    rows.append((no, 'fail', '解集应为 %s，写的是 %s' % (solved, given)))
            elif type(given).__name__ in RELATION:
                if restates_stem(given, stems):
                    rows.append((no, 'fail', '答案与题干条件相同（疑似把条件抄成了答案）'))
                else:
                    rows.append((no, 'skip', '答案写成了不等式而非解集，无法判定'))
            else:
                rows.append((no, 'skip', '题干含等式，但答案不是解集（疑似求值/求导题）'))
            continue
        ans = answer_tex(block)
        if not ans:
            rows.append((no, 'skip', '结果段没有公式'))
            continue
        got = ans[0]
        # 递推数列：极限由递推式决定，题干里只有 x_n 这个符号，算不出确定值
        if re.search(r'x_\{?n', block) or re.search(r'x_1\s*=', block):
            rows.append((no, 'skip', '递推数列：极限依赖递推式，无法用表达式验算'))
            continue
        # 隐函数/参数方程求导：sympy 不知道 y 依赖 x，会算出 0
        if 'dy' in target or re.search(r"y'", block) or 'dfrac{dy}' in block:
            rows.append((no, 'skip', '隐函数/参数方程求导，无法用显式表达式验算'))
            continue
        # 双阶乘：sympy 不认识 !! ，会解析成 factorial(factorial(n))，结果必错
        if '!!' in target or '!!' in block:
            rows.append((no, 'skip', '含双阶乘，sympy 无法正确处理'))
            continue
        if target.count('\\int') >= 2:
            rows.append((no, 'skip', '二重积分（多重积分号）不自动验算'))
            continue
        calc = compute(wexpr)
        try:
            from sympy import Piecewise
            if calc is not None and calc.has(Piecewise):
                # 含参积分常返回 Piecewise：取「非默认分支」里的那一个继续比对
                parts = [e for e, cond in calc.args if not (cond is True or cond == True)]
                if len(parts) == 1:
                    calc = parts[0]
                else:
                    rows.append((no, 'skip', '符号结果有多个分支，无法确定该比对哪一个'))
                    continue
        except Exception:
            pass
        given = parse(got)
        if given is None:
            rows.append((no, 'skip', '答案式无法解析：%s' % got[:40]))
            continue

        # 复述题干检测
        if restates_stem(given, stems):
            rows.append((no, 'fail', '答案与题干条件相同（疑似把条件抄成了答案）'))
            continue

        # 定积分/求和先用数值法交叉验证，符号结果不可靠时以数值为准
        num = numeric_value(wexpr)
        if num is not None:
            try:
                from sympy import N
                gnum = complex(N(given))
                rel = abs(complex(num) - gnum) / max(1.0, abs(gnum))
                # 数值法在折点处精度有限（如 |sin x| 跨周期），容差放到 1%
                ok = rel < 1e-2
                if not ok and calc is not None:
                    # 数值没过，再看符号结果（两者都不过才判错）
                    ok = bool(same(calc, given, allow_const=False))
                if ok:
                    rows.append((no, 'pass', ''))
                    continue
                rows.append((no, 'fail', '数值算得 %s，写的是 %s' % (mpmath.nstr(num, 10), given)))
                continue
            except Exception:
                pass
        if calc is None:
            rows.append((no, 'skip', '无法计算'))
            continue
        # 不定积分（无上下限）允许答案差一个常数，且要剥掉答案尾巴上的 +C
        try:
            indef = type(wexpr).__name__ == 'Integral' and len(wexpr.limits[0]) == 1
        except Exception:
            indef = False
        if indef:
            got_stripped = re.sub(r'\s*\+\s*C\s*$', '', got)
            if got_stripped != got:
                given = parse(got_stripped) or given
        verdict = same(calc, given, allow_const=indef)
        if verdict is False and _symbol_sensitive(calc, given):
            verdict = None   # 符号敏感，化简不动不等于算错（宁可漏报）
        if verdict is None:
            rows.append((no, 'skip', '比对不确定'))
        elif verdict:
            rows.append((no, 'pass', ''))
        else:
            rows.append((no, 'fail', '算得 %s，写的是 %s' % (calc, given)))
    return rows


import mpmath


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dir')
    ap.add_argument('--strict', action='store_true')
    ap.add_argument('--show-skip', action='store_true')
    ap.add_argument('--json', action='store_true', help='输出 JSON，供其他脚本消费')
    args = ap.parse_args()

    if os.path.isfile(args.dir):
        files = [args.dir]
    else:
        files = sorted(glob.glob(os.path.join(args.dir, 'ch*.md')))
    if not files:
        sys.exit('目录下没有 ch*.md 文件：%s' % args.dir)

    try:
        import sympy  # noqa: F401
        from sympy.parsing.latex import parse_latex  # noqa: F401
    except Exception as e:
        sys.exit('缺少 sympy 或 antlr4 版本不匹配（需要 antlr4-python3-runtime==4.11.0）：\n  %s\n'
                 '请先跑 bash scripts/setup.sh' % e)

    total = passn = failn = skipn = 0
    fails, skips = [], []
    for f in files:
        for no, st, msg in check_file(f, args.show_skip):
            total += 1
            if st == 'pass':
                passn += 1
            elif st == 'fail':
                failn += 1
                fails.append((os.path.basename(f), no, msg))
            else:
                skipn += 1
                skips.append((os.path.basename(f), no, msg))

    if args.json:
        print(json.dumps({
            'total': total, 'pass': passn, 'fail': failn, 'skip': skipn,
            'fails': [{'file': f, 'no': n, 'msg': m} for f, n, m in fails],
            'skips': [{'file': f, 'no': n, 'msg': m} for f, n, m in skips],
        }, ensure_ascii=False, indent=2))
    else:
        print('=' * 60)
        print('解题结果验算')
        print('=' * 60)
        for fn, no, msg in fails:
            print('✗ [不一致] %s  %s   %s' % (fn, no, msg))
            print('        → 可能是算错了，也可能是题干/答案的写法被误读，需人工确认')
        if args.show_skip:
            for fn, no, msg in skips:
                print('· [跳过] %s  %s   %s' % (fn, no, msg))
        print('-' * 60)
        print('共 %d 题：可验算 %d（通过 %d，不一致 %d），跳过 %d'
              % (total, passn + failn, passn, failn, skipn))
        if skips:
            from collections import Counter
            dist = Counter(re.sub(r'[：:].*', '', m) for _, _, m in skips)
            print('跳过原因分布（这些题只能人工看，无法自动判对错）：')
            for reason, n in dist.most_common():
                print('  %-38s %d 题' % (reason, n))
        if total and skipn == total:
            print('提示：没有一道题能自动验算，说明全是证明题或写法无法解析。')
        print('注意：这只查「算式算得对不对」，不查证明是否严谨、思路是否得当。')

    if args.strict and failn:
        sys.exit(1)


if __name__ == '__main__':
    main()
