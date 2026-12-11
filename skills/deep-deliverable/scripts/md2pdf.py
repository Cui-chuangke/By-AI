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
.booktitle { string-set: booktitle content(); }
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


def extract_math(md):
    """把 $$..$$ / $..$ 换成占位符。占位符必须不含 @，否则会被 pandoc 当 citation。"""
    items = []

    def add(tex, display):
        items.append({"tex": tex.strip(), "display": display})
        return "MJXPLACEHOLDER%dXEND" % (len(items) - 1)

    md = re.sub(r"\$\$(.+?)\$\$", lambda m: "\n\n" + add(m.group(1), True) + "\n\n", md, flags=re.S)
    md = re.sub(r"(?<!\$)\$(?!\$)([^\$\n]+?)\$(?!\$)", lambda m: add(m.group(1), False), md)
    return md, items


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


def postprocess(html):
    """中文 id 会让目录页码失效，统一转 ASCII；表格与引用块内的公式等比缩小。"""
    from lxml import html as LH
    from urllib.parse import unquote

    doc = LH.fromstring(html)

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


def build(md_path, pdf_path, title, toc_depth=2, extra_css=""):
    md = open(md_path, encoding="utf-8").read()
    md_body, items = extract_math(md)
    svgs = render_svg(items) if items else []

    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(md_body)
        tmp = f.name

    p = subprocess.run(
        ["pandoc", tmp, "-s", "-f",
         "markdown+pipe_tables+footnotes+task_lists+raw_html"
         "+lists_without_preceding_blankline",
         "-t", "html5", "--toc", "--toc-depth=%d" % toc_depth, "--wrap=none",
         "--metadata", "title=%s" % title],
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

    html = ("<!DOCTYPE html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
            "<title>%s</title><style>%s\n%s</style></head><body>%s</body></html>"
            % (title, DEFAULT_CSS, extra_css, body))
    html = postprocess(html)

    out_html = os.path.splitext(pdf_path)[0] + ".html"
    open(out_html, "w", encoding="utf-8").write(html)

    from weasyprint import HTML
    HTML(string=html, base_url=HERE).write_pdf(pdf_path)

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
    args = ap.parse_args()

    check_deps()
    out = args.output or os.path.splitext(args.input)[0] + ".pdf"
    extra = open(args.css, encoding="utf-8").read() if args.css else ""
    build(args.input, out, args.title, args.toc_depth, extra)
