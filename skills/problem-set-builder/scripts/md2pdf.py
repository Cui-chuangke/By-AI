#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Markdown（含 LaTeX 公式）→ 高质量中文 PDF。

为什么需要这个脚本：
  WeasyPrint 不执行 JavaScript，所以页面里放 MathJax 脚本等于没放，
  公式会原样显示成 $x^2$。唯一可靠的做法是先用 Node 把公式渲染成
  SVG，再让 WeasyPrint 排版。

依赖：
  pandoc            —— brew install pandoc / apt install pandoc
  weasyprint        —— pip install weasyprint
  node + mathjax    —— npm install mathjax-full（在脚本同目录执行）
  中文字体          —— Noto Serif CJK SC / Noto Sans CJK SC

用法：
  python3 md2pdf.py book.md -o book.pdf --title "书名"
  python3 md2pdf.py book.md -o book.pdf --title "书名" --toc-depth 2
  python3 md2pdf.py book.md -o book.pdf --css my.css   # 覆盖默认样式

坑（都已在代码里处理，改动时注意别踩回去）：
  1. 占位符不能用 @@N@@ —— 会被 pandoc 当 citation 标记吞掉
  2. SVG 的 ex 单位要换算成 pt，否则尺寸与基线都会错
  3. 中文 id 会让目录页码 target-counter 失效，需转 ASCII
  4. 表格内的公式要等比缩小，否则比表格文字大一号
  5. emoji 在中文字体里常缺字形，文档里不要用
"""
import argparse
import html as htmlmod
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
EX_PER_PT = 5.15          # 正文 10.5pt 时 1ex 约等于的 pt 数
CELL_SCALE = 0.78         # 表格内公式缩放
QUOTE_SCALE = 0.92        # 引用块内公式缩放

DEFAULT_CSS = r"""
@page {
  size: A4; margin: 17mm 16mm 16mm 16mm;
  @bottom-center { content: counter(page); font-size: 8.5pt; color: #8a8a8a; }
  @top-right { content: string(booktitle); font-size: 7.5pt; color: #b0b0b0; }
}
@page :first { @top-right { content: ""; } @bottom-center { content: ""; } }
html { font-family: 'Noto Serif CJK SC', serif; }
body {
  font-size: 10.5pt; line-height: 1.78; color: #1c1c1c;
  text-align: justify; hyphens: auto;
}
.booktitle { string-set: booktitle content();
  font-size: 0; line-height: 0; height: 0; overflow: hidden; }
h1, h2, h3, h4 { font-family: 'Noto Sans CJK SC', sans-serif; break-after: avoid; }
h1 {
  font-size: 19pt; margin: 30pt 0 12pt 0; padding: 14pt 0 7pt 0;
  border-top: 1pt solid #cdd6de; border-bottom: 2.2pt solid #1f4e79;
  color: #16324f;
}
h2 { font-size: 13.2pt; margin: 16pt 0 6pt 0; color: #1f4e79; }
h3 { font-size: 11.2pt; margin: 12pt 0 4pt 0; }
p { margin: 0 0 5.2pt 0; }
p, li { orphans: 2; widows: 2; }
ul, ol { margin: 0 0 6pt 0; padding-left: 20pt; }
strong { color: #12324d; }
code {
  font-family: 'Noto Sans Mono CJK SC', monospace;
  font-size: 9pt; background: #f3f4f6; padding: 1pt 3pt;
}
blockquote {
  margin: 8pt 0; padding: 6pt 10pt; font-size: 9.8pt;
  background: #f6f4ec; border-left: 3pt solid #c9a227;
}
table {
  border-collapse: collapse; width: 100%; margin: 11pt 0 12pt 0;
  font-size: 9.2pt; line-height: 1.5;
  font-family: 'Noto Sans CJK SC', sans-serif;
}
th { background: #1f4e79; color: #fff; padding: 4pt 6pt; text-align: left; }
td { padding: 3.5pt 6pt; border: 0.4pt solid #cfd6dd; vertical-align: top; }
tr:nth-child(even) td { background: #f4f7fa; }
thead { display: table-header-group; }   /* 跨页时重复表头 */
tr { break-inside: avoid; }              /* 不把一行拆到两页 */
#TOC {
  break-after: page;
  font-family: 'Noto Sans CJK SC', sans-serif;
  font-size: 9pt; line-height: 1.6;
}
#TOC::before {
  content: "目　录"; display: block; font-size: 17pt; color: #16324f;
  margin-bottom: 10pt; border-bottom: 2pt solid #1f4e79; padding-bottom: 6pt;
}
#TOC ul { list-style: none; padding-left: 0; margin: 0; }
#TOC > ul { column-count: 2; column-gap: 10mm; }   /* 条目多时用两栏 */
#TOC ul ul { padding-left: 8pt; margin-top: 1.5pt; }
#TOC ul ul li { font-size: 7.2pt; color: #5f6b77; line-height: 1.3; margin-bottom: 0.2pt; }
#TOC > ul > li { margin-bottom: 3.6pt; break-inside: auto; }  /* 允许跨栏 */
#TOC a { color: #333; text-decoration: none; }
#TOC > ul > li > a { font-weight: bold; color: #16324f; font-size: 8.2pt; break-after: avoid; }
#TOC a::after {
  content: leader('.') target-counter(attr(href), page);
  color: #8b98a5; font-size: 7.6pt; font-weight: normal;
}
.answer-space {
  height: 42mm; margin: 5pt 0 10pt 0;
  border-bottom: 0.5pt dashed #c8d2dc;
}
.sheet-tag {
  display: inline-block; font-size: 8pt; color: #6b7a88;
  border: 0.5pt solid #c8d2dc; padding: 1pt 6pt; border-radius: 2pt;
  font-family: 'Noto Sans CJK SC', sans-serif;
}
"""


def check_deps():
    missing = []
    if not shutil.which("pandoc"):
        missing.append("pandoc")
    if not shutil.which("node"):
        missing.append("node")
    try:
        import weasyprint  # noqa: F401
    except ImportError:
        missing.append("weasyprint（pip install weasyprint）")
    try:
        import lxml  # noqa: F401  postprocess() 里要用
    except ImportError:
        missing.append("lxml（pip install lxml）")
    if not os.path.exists(os.path.join(HERE, "mj.js")):
        missing.append("mj.js（应与本脚本同目录）")
    mj_ok = any(os.path.isdir(os.path.join(base, "node_modules", "mathjax-full"))
                for base in (HERE, os.path.abspath(os.path.join(HERE, ".."))))
    if not mj_ok:
        missing.append("mathjax-full（在脚本目录执行 npm install mathjax-full，或先跑 setup.sh）")
    if missing:
        sys.exit("缺少依赖：\n  - " + "\n  - ".join(missing))

    # 中文字体：没有的话整篇 PDF 会变成方块，但 WeasyPrint 不会报错
    try:
        out = subprocess.run(["fc-list", ":lang=zh"], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, timeout=15).stdout.decode("utf-8", "ignore")
        if not out.strip():
            print("警告：系统里没有中文字体，PDF 里的中文会显示成方块（□）。")
            print("      Debian/Ubuntu: apt install fonts-noto-cjk")
            print("      macOS 自带，无需处理；Windows 一般也有。")
    except FileNotFoundError:
        pass          # 没有 fc-list 就不做这项检查
    except Exception:
        pass


ITEM_HEAD = re.compile(r'^###\s*(?:例题|变式)\s')
MODE_TAG = {'questions': '题目卷', 'answers': '答案速查'}


def _split_tail(p):
    """item 块尾部可能粘着下一个 ## 章节标题，切出来免得被当成题的一部分删掉。"""
    m = re.search(r'\n(?=##\s)', p)
    if m:
        return p[:m.start()], p[m.start():]
    return p, ''


def filter_md(md, mode):
    """按模式裁剪正文，生成题目卷或答案速查。

    both      原样（完整版，题目+分析+解+结果）
    questions 只留标题与题面，解答整段丢掉，换成留白
    answers   每题只留「结果」一行，用于快速对答案

    在公式抽取之前做裁剪，这样被删掉的公式不会浪费一次 MathJax 渲染。
    """
    if mode == 'both':
        return md

    parts = re.split(r'(?m)^(?=###\s*(?:例题|变式)\s)', md)
    out = []
    for p in parts:
        if not ITEM_HEAD.match(p):
            out.append(p)
            continue
        body, tail = _split_tail(p)
        if mode == 'questions':
            head = re.split(r'\*\*分析\*\*', body, maxsplit=1)[0].rstrip()
            out.append(head + '\n\n<div class="answer-space"></div>\n\n' + tail)
        else:  # answers
            first = body.split('\n', 1)[0].rstrip()
            m = re.search(r'\*\*结果\*\*[：:]\s*(.*?)(?=\n#{2,3}\s|\Z)', body, re.S)
            ans = ' '.join(m.group(1).split()) if m else '（缺结果）'
            out.append(first + '\n\n**答案**：' + ans + '\n\n' + tail)
    return ''.join(out)


CODE_DOLLAR = "MJXCODEDOLLAR"


def escape_code_dollars(md):
    """代码块/行内代码里的 $ 必须先转义掉，否则 ``price = "$100"`` 会被当成公式配对，
    把代码内容替换成 SVG，代码块直接被破坏。pandoc 会把 \\$ 还原成 $。"""
    # 代码块内 pandoc 不解析 \$ 转义，只能用占位符，最后再还原成 $
    def esc(m):
        return m.group(0).replace("$", CODE_DOLLAR)
    md = re.sub(r"```.*?```", esc, md, flags=re.S)
    md = re.sub(r"`[^`\n]+`", esc, md)
    return md


def extract_math(md):
    """把 $$..$$ / $..$ 换成占位符。占位符必须不含 @，否则会被 pandoc 当 citation。
    返回 (md, items, stray)：stray 是「有 $ 但没配成对」的行，用于报错。"""
    md = escape_code_dollars(md)
    items = []

    def add(tex, display):
        items.append({"tex": tex.strip(), "display": display})
        return "MJXPLACEHOLDER%dXEND" % (len(items) - 1)

    md = re.sub(r"\$\$(.+?)\$\$", lambda m: "\n\n" + add(m.group(1), True) + "\n\n", md, flags=re.S)
    md = re.sub(r"(?<!\$)(?<!\\)\$(?!\$)([^\$\n]+?)\$(?!\$)", lambda m: add(m.group(1), False), md)

    stray = []
    for i, ln in enumerate(md.split("\n"), 1):
        if "MJXPLACEHOLDER" in ln:
            continue
        if re.search(r"(?<!\\)\$", ln):
            stray.append((i, ln.strip()[:60]))
    return md, items, stray


def render_svg(items):
    payload = json.dumps(items, ensure_ascii=False)
    p = subprocess.run(["node", os.path.join(HERE, "mj.js")],
                       input=payload.encode("utf-8"),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=900)
    if p.returncode != 0:
        sys.stderr.write(p.stderr.decode("utf-8", "ignore"))
        raise SystemExit("MathJax 渲染失败")
    return json.loads(p.stdout.decode("utf-8"))


def fix_units(svg):
    """SVG 的 ex 单位换成 pt，否则 WeasyPrint 尺寸与基线都会错。"""
    k = EX_PER_PT
    svg = re.sub(r'(width|height)="([\d.]+)ex"',
                 lambda m: '%s="%.2fpt"' % (m.group(1), float(m.group(2)) * k), svg)
    svg = re.sub(r'vertical-align:\s*(-?[\d.]+)ex',
                 lambda m: 'vertical-align: %.2fpt' % (float(m.group(1)) * k), svg)
    return svg


def postprocess(html, title=""):
    """中文 id 会让目录页码失效，统一转 ASCII；表格与引用块内的公式等比缩小。"""
    from lxml import html as LH
    from urllib.parse import unquote

    doc = LH.fromstring(html)

    # 封面（第一个 h1 且文本等于书名）不该出现在目录里；
    # 并把目录整体挪到封面之后，让封面独占第一页。
    # lxml 的 get_element_by_id 找不到时抛 KeyError（不是返回 None）；
    # 答案速查模式不生成目录，这里必须容错。
    try:
        toc = doc.get_element_by_id("TOC")
    except KeyError:
        toc = None
    first_h1 = next(doc.iter("h1"), None)
    if toc is not None and first_h1 is not None:
        h1_text = (first_h1.text_content() or "").strip()
        # 封面识别靠结构（h1 → 引用块 → 水平线），不靠书名文字：
        # 用户书名写法和 --title 常常差一个空格，按文字比对会漏判。
        nxt, saw_quote, anchor = first_h1.getnext(), False, None
        while nxt is not None:
            if nxt.tag == "blockquote":
                saw_quote = True
            elif nxt.tag == "hr":
                if saw_quote:
                    anchor = nxt
                break
            elif nxt.tag in ("h1", "h2"):
                break
            nxt = nxt.getnext()
        if anchor is not None:
            anchor.addnext(toc)
            # 只在封面块末尾分页；不能用 #TOC 的 break-before，否则首元素前会多出空白页
            anchor.set("style", "break-after: page; margin: 0; border: none; height: 0;")
            for a in toc.iter("a"):
                if (a.text_content() or "").strip() == h1_text:
                    li = a.getparent()
                    if li is not None and li.getparent() is not None:
                        li.getparent().remove(li)
                    break

    mapping, n = {}, 0
    for el in doc.iter("h1", "h2", "h3", "h4", "h5", "h6"):
        old = el.get("id")
        if old:
            n += 1
            new = "sec%d" % n
            mapping[old] = new
            el.set("id", new)

    for a in doc.iter("a"):
        href = a.get("href") or ""
        if href.startswith("#"):
            key = unquote(href[1:])
            if key in mapping:
                a.set("href", "#" + mapping[key])

    def scale(parent, factor):
        for svg in parent.iter("{http://www.w3.org/2000/svg}svg"):
            for attr in ("width", "height"):
                v = svg.get(attr)
                if v and v.endswith("pt"):
                    svg.set(attr, "%.2fpt" % (float(v[:-2]) * factor))

    for cell in doc.iter("td", "th"):
        scale(cell, CELL_SCALE)
    for q in doc.iter("blockquote"):
        scale(q, QUOTE_SCALE)

    return LH.tostring(doc, encoding="unicode")


def build(md_path, pdf_path, title, toc_depth=2, extra_css="", mode="both", space_mm=42):
    md = open(md_path, encoding="utf-8").read()
    md = filter_md(md, mode)
    # 答题留白高度可调：极限/积分这类演算多的题需要 40mm 以上，
    # 只要写个答案的选择题 15mm 就够。默认 42mm。
    if space_mm != 42:
        extra_css = extra_css + "\n.answer-space { height: %dmm; }" % space_mm
    md_body, items, stray = extract_math(md)
    svgs = render_svg(items) if items else []

    if stray:
        print("警告：%d 行有未配对的 $，这些公式不会渲染（会原样留在 PDF 里）：" % len(stray))
        for ln, txt in stray[:8]:
            print("  第 %d 行：%s" % (ln, txt))

    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(md_body)
        tmp = f.name

    toc_args = ["--toc", "--toc-depth=%d" % toc_depth] if toc_depth and toc_depth > 0 else []
    p = subprocess.run(
        ["pandoc", tmp, "-s", "-f",
         "markdown+pipe_tables+footnotes+task_lists+raw_html"
         "+lists_without_preceding_blankline-blank_before_header",
         "-t", "html5", "--wrap=none",
         "--metadata", "title=%s" % title] + toc_args,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
    if p.returncode != 0:
        sys.stderr.write(p.stderr.decode("utf-8", "ignore"))
        raise SystemExit("pandoc 转换失败")

    html_full = p.stdout.decode("utf-8")
    m = re.search(r"<body[^>]*>(.*)</body>", html_full, re.S)
    body = m.group(1) if m else html_full
    # pandoc 会把 title 生成一个重复的 header，去掉
    body = re.sub(r'<header id="title-block-header">.*?</header>', "", body, flags=re.S)

    for i, svg in enumerate(svgs):
        body = body.replace("MJXPLACEHOLDER%dXEND" % i, fix_units(svg))

    body = body.replace(CODE_DOLLAR, "$")
    esc_title = htmlmod.escape(title)
    tag = MODE_TAG.get(mode, "")
    tag_html = ('<div class="sheet-tag">%s</div>' % tag) if tag else ""
    html = ("<!DOCTYPE html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
            "<title>%s</title><style>%s\n%s</style></head><body>"
            "<div class=\"booktitle\">%s</div>%s%s</body></html>"
            % (esc_title, DEFAULT_CSS, extra_css, esc_title, tag_html, body))
    html = postprocess(html, title)

    out_html = os.path.splitext(pdf_path)[0] + ".html"
    open(out_html, "w", encoding="utf-8").write(html)

    from weasyprint import HTML
    base = os.path.dirname(os.path.abspath(md_path))
    HTML(string=html, base_url=base).write_pdf(pdf_path)

    leftovers = html.count("MJXPLACEHOLDER")
    print("PDF: %s" % pdf_path)
    print("HTML（用于排查排版）: %s" % out_html)
    print("公式数: %d，占位符残留: %d" % (len(svgs), leftovers))
    if leftovers:
        print("警告：仍有占位符未替换，请检查 markdown 中的公式是否闭合")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Markdown（含 LaTeX）→ 中文 PDF")
    ap.add_argument("input")
    ap.add_argument("-o", "--output")
    ap.add_argument("--title", default="文档")
    ap.add_argument("--toc-depth", type=int, default=2)
    ap.add_argument("--css", help="额外的 CSS 文件，覆盖默认样式")
    ap.add_argument("--mode", default="both",
                    choices=["both", "questions", "answers", "split"],
                    help="both=完整版；questions=题目卷（解答处留白）；"
                         "answers=答案速查（每题只留结果）；split=一次出题目卷+答案速查")
    ap.add_argument("--space", type=int, default=42,
                    help="题目卷每题的答题留白高度（mm），默认 42；演算多的题可设 50-60")
    args = ap.parse_args()

    check_deps()
    out = args.output or os.path.splitext(args.input)[0] + ".pdf"
    if args.css and not os.path.exists(args.css):
        sys.exit("CSS 文件不存在：%s" % args.css)
    extra = open(args.css, encoding="utf-8").read() if args.css else ""

    if args.mode == "split":
        stem = os.path.splitext(out)[0]
        build(args.input, stem + "-题目卷.pdf", args.title + "　题目卷",
              args.toc_depth, extra, "questions", args.space)
        build(args.input, stem + "-答案速查.pdf", args.title + "　答案速查",
              0, extra, "answers")
    else:
        build(args.input, out, args.title, args.toc_depth, extra, args.mode, args.space)
