#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
长文档质检器（零依赖，只用标准库；PDF 检查需可选装 PyMuPDF）。

为什么需要它：
  长文档的翻车点是固定的——占位符没替换、emoji 变方块、公式没闭合、
  目录页码错、出现空白页。这些都能在交付前用脚本筛一遍，
  不该靠"我觉得没问题"。

用法：
  python3 qa_check.py book.md                # 检查 Markdown
  python3 qa_check.py book.pdf               # 检查 PDF（需 PyMuPDF）
  python3 qa_check.py book.md --strict       # 有 error 时退出码 1
  python3 qa_check.py book.md --json         # 机器可读输出

输出分级：
  ERROR  必须修，否则不能交付
  WARN   建议修，或需人工确认
  INFO   提示，不影响交付
"""
import argparse
import json
import os
import re
import sys

# emoji 常见区段：表情、符号、装饰
EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]"
)
PLACEHOLDER_RE = re.compile(r"@@[A-Za-z0-9_]*@@|MJXPLACEHOLDER\d+XEND|\{\{[^}]{1,40}\}\}")
TODO_RE = re.compile(r"\b(TODO|FIXME|TBD|XXX)\b|待补|待填|此处省略")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
TABLE_SEP_RE = re.compile(r"^\s*\|?[\s:\-|]{3,}\|?\s*$")


class Report:
    def __init__(self, target):
        self.target = target
        self.items = []

    def add(self, level, line, msg, hint=""):
        self.items.append({"level": level, "line": line, "msg": msg, "hint": hint})

    def count(self, level):
        return sum(1 for i in self.items if i["level"] == level)

    def render(self):
        icon = {"ERROR": "✗", "WARN": "!", "INFO": "·"}
        out = ["", "=" * 62, "质检报告：%s" % self.target, "=" * 62]
        if not self.items:
            out.append("未发现问题。")
        for i in sorted(self.items, key=lambda x: (["ERROR", "WARN", "INFO"].index(x["level"]), x["line"])):
            loc = "L%d" % i["line"] if i["line"] else "—"
            out.append("%s [%s] %-7s %s" % (icon[i["level"]], i["level"], loc, i["msg"]))
            if i["hint"]:
                out.append("           → %s" % i["hint"])
        out.append("-" * 62)
        out.append("ERROR %d   WARN %d   INFO %d" %
                   (self.count("ERROR"), self.count("WARN"), self.count("INFO")))
        if self.count("ERROR") == 0:
            out.append("结论：无阻塞问题。仍需逐页人眼检查（脚本查不出视觉裁切与表格断裂）。")
        else:
            out.append("结论：存在阻塞问题，修完再交付。")
        out.append("")
        return "\n".join(out)


def check_markdown(path, rep):
    text = open(path, encoding="utf-8").read()
    lines = text.split("\n")

    # 1. emoji（中文字体缺字形，渲染成方块）
    for n, ln in enumerate(lines, 1):
        hits = EMOJI_RE.findall(ln)
        if hits:
            rep.add("ERROR", n, "出现 emoji：%s" % "".join(sorted(set(hits))),
                    "中文字体常缺 emoji 字形，渲染出来是方块。改用中文词（已核/参考/待验）")

    # 2. 占位符与未完成标记
    for n, ln in enumerate(lines, 1):
        if PLACEHOLDER_RE.search(ln):
            rep.add("ERROR", n, "占位符残留：%s" % PLACEHOLDER_RE.search(ln).group()[:30],
                    "公式或模板变量没替换")
        m = TODO_RE.search(ln)
        if m:
            rep.add("ERROR", n, "未完成标记：%s" % m.group()[:20], "交付前清理")

    # 3. 公式闭合
    dollars = len(re.findall(r"(?<!\\)\$", text))
    double = text.count("$$")
    if dollars % 2 != 0:
        rep.add("ERROR", 0, "行内公式的 $ 数量为奇数（%d 个），有未闭合公式" % dollars,
                "检查是否漏了结尾的 $")
    if double % 2 != 0:
        rep.add("ERROR", 0, "块级公式的 $$ 数量为奇数（%d 个），有未闭合公式" % double, "")

    # 4. 标题跳级 + 空章节
    prev_level = 0
    prev_heading_line = 0
    for n, ln in enumerate(lines, 1):
        m = HEADING_RE.match(ln)
        if not m:
            continue
        level = len(m.group(1))
        if prev_level and level > prev_level + 1:
            rep.add("WARN", n, "标题跳级：h%d 直接跳到 h%d" % (prev_level, level),
                    "pandoc 生成目录时会漏层，视觉层级也会乱")
        # 空章节：上一个标题到本标题之间没有正文
        if prev_heading_line and n - prev_heading_line <= 1:
            rep.add("WARN", prev_heading_line, "空章节：标题后没有内容",
                    "删掉，或补一句导语")
        prev_level = level
        prev_heading_line = n

    # 5. 表格列数不一致
    i = 0
    while i < len(lines) - 1:
        if TABLE_SEP_RE.match(lines[i + 1]) and lines[i].strip().startswith("|"):
            header_cols = lines[i].count("|") - 1
            j = i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                cols = lines[j].count("|") - 1
                if cols != header_cols:
                    rep.add("WARN", j + 1,
                            "表格列数不一致：表头 %d 列，本行 %d 列" % (header_cols, cols),
                            "会导致整张表错位或渲染失败")
                j += 1
            i = j
        else:
            i += 1

    # 6. 超长段落（可读性）
    in_code = False
    para_start, para_len = None, 0

    def flush_para():
        if para_start is not None and para_len > 450:
            rep.add("WARN", para_start, "段落过长（%d 字符）" % para_len,
                    "拆成多段，或改成列表/表格")

    for n, ln in enumerate(lines, 1):
        if ln.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if ln.strip() == "":
            flush_para()
            para_start, para_len = None, 0
        else:
            if HEADING_RE.match(ln) or ln.strip().startswith("|"):
                flush_para()
                para_start, para_len = None, 0
                continue
            if para_start is None:
                para_start = n
            para_len += len(ln)
    flush_para()

    # 7. 规模统计
    chars = len(re.sub(r"\s", "", text))
    h1 = len(re.findall(r"^# ", text, re.M))
    h2 = len(re.findall(r"^## ", text, re.M))
    rep.add("INFO", 0, "规模：%d 字符，h1 %d 个，h2 %d 个" % (chars, h1, h2), "")


def check_pdf(path, rep):
    try:
        import pymupdf  # noqa: F401
        doc = pymupdf.open(path)
    except ImportError:
        try:
            import fitz as pymupdf
            doc = pymupdf.open(path)
        except ImportError:
            rep.add("INFO", 0, "未安装 PyMuPDF，跳过 PDF 结构检查",
                    "pip install pymupdf 后可检查空白页与页数分布")
            return
    except Exception as e:
        rep.add("ERROR", 0, "无法打开 PDF：%s" % e, "")
        return

    rep.add("INFO", 0, "页数：%d" % len(doc), "")

    short_pages = []
    for idx, page in enumerate(doc):
        txt = page.get_text().strip()
        if PLACEHOLDER_RE.search(txt):
            rep.add("ERROR", idx + 1, "第 %d 页有占位符残留" % (idx + 1), "")
        if "mathfail" in txt or "[ERROR]" in txt:
            rep.add("ERROR", idx + 1, "第 %d 页有公式渲染失败标记" % (idx + 1), "")
        if len(txt) < 250:
            short_pages.append((idx + 1, len(txt)))

    if short_pages:
        detail = "、".join("p%d(%d字)" % (p, n) for p, n in short_pages)
        rep.add("WARN", 0,
                "%d 页文本量偏少，可能是空白页：%s" % (len(short_pages), detail),
                "公式或图片为主的页也会偏少，需人眼确认；确认为空白页的必须补内容或删页")

    # 目录检测
    head = "".join(doc[i].get_text() for i in range(min(3, len(doc))))
    if "目" in head and "录" in head:
        rep.add("INFO", 0, "检测到目录页，请人工核对页码是否与正文一致", "")
    else:
        rep.add("INFO", 0, "未检测到目录页", "长文档建议加目录")


def main():
    ap = argparse.ArgumentParser(description="长文档质检器")
    ap.add_argument("target", help="Markdown 或 PDF 文件")
    ap.add_argument("--strict", action="store_true", help="有 ERROR 时返回退出码 1")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    if not os.path.exists(args.target):
        sys.exit("文件不存在：%s" % args.target)

    rep = Report(os.path.basename(args.target))
    if args.target.lower().endswith(".pdf"):
        check_pdf(args.target, rep)
    else:
        check_markdown(args.target, rep)

    if args.json:
        print(json.dumps({"target": rep.target, "items": rep.items,
                          "error": rep.count("ERROR"),
                          "warn": rep.count("WARN")}, ensure_ascii=False, indent=2))
    else:
        print(rep.render())

    if args.strict and rep.count("ERROR") > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
