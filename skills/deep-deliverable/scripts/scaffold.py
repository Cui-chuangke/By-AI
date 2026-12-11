#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成长文档的写作骨架：分块文件 + 拼接脚本。

为什么需要它：
  长文档起步最费劲的是"建目录、开文件、写拼接脚本"这些杂活。
  这一步标准化之后，就能立刻开始写正文。

用法：
  python3 scaffold.py --out ./book --title "高等数学手册" \
      --parts "前言,函数与极限,导数与微分,积分"

生成：
  book/
  ├── part0.md    （前言，含边界声明待填）
  ├── part1.md    （第一篇，含小节骨架）
  ├── ...
  ├── build.py    （拼接 + 可选转 PDF）
  └── full.md     （拼接产物，自动生成）
"""
import argparse
import os

PART_TMPL = """# {title}

> 本节要回答的问题：{question}

## 1.1 小节标题

（判据：看到什么信号 → 用什么方法）

## 1.2 小节标题

（做法：具体步骤）

## 1.3 边界与常见错误

（什么情况下不适用）
"""

PREFACE_TMPL = """# 前言

## 这本文档是什么

（一句话定位）

## 这本文档不是什么

（明确排除，防止预期错位）

## 覆盖边界

本手册覆盖：{scope}。

不覆盖：{exclude}。

依据：{basis}

## 怎么用

（阅读路径、跳读建议）
"""

BUILD_TMPL = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""拼接分块为 full.md，并可选转成 PDF。"""
import glob
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TITLE = {title!r}


def join():
    parts = sorted(glob.glob(os.path.join(HERE, "part*.md")),
                   key=lambda p: int(re.search(r"part(\\d+)", p).group(1)))
    text = "\\n\\n".join(open(p, encoding="utf-8").read().strip() for p in parts) + "\\n"
    out = os.path.join(HERE, "full.md")
    open(out, "w", encoding="utf-8").write(text)
    print("拼接完成：%s（%d 字符，%d 块）" % (out, len(re.sub(r"\\s", "", text)), len(parts)))


def pdf():
    md = os.path.join(HERE, "full.md")
    out = os.path.join(HERE, "output.pdf")
    script = os.path.join(os.path.dirname(HERE), "scripts", "md2pdf.py")
    if not os.path.exists(script):
        script = "md2pdf.py"
    subprocess.run([sys.executable, script, md, "-o", out, "--title", TITLE], check=True)


if __name__ == "__main__":
    join()
    if "--pdf" in sys.argv:
        pdf()
'''


def main():
    ap = argparse.ArgumentParser(description="生成长文档写作骨架")
    ap.add_argument("--out", default="./book", help="输出目录")
    ap.add_argument("--title", default="未命名文档", help="文档标题")
    ap.add_argument("--parts", default="前言,正文", help="分块名，逗号分隔")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    names = [p.strip() for p in args.parts.split(",") if p.strip()]

    for i, name in enumerate(names):
        path = os.path.join(args.out, "part%d.md" % i)
        if i == 0 and name == "前言":
            content = PREFACE_TMPL.format(
                scope="（待填：覆盖哪些范围）",
                exclude="（待填：不覆盖什么）",
                basis="（待填：教材目录 / 考纲 / 行业规范）",
            )
        else:
            content = PART_TMPL.format(title=name, question="（待填：读者想解决什么）")
        open(path, "w", encoding="utf-8").write(content)
        print("生成 %s" % path)

    build = os.path.join(args.out, "build.py")
    open(build, "w", encoding="utf-8").write(BUILD_TMPL.format(title=args.title))
    print("生成 %s" % build)
    print("\n下一步：")
    print("  1. 填前言里的边界声明（覆盖 / 不覆盖 / 依据）")
    print("  2. 每块写到 2000-4000 字，写完立刻存盘")
    print("  3. python3 %s            # 拼接" % build)
    print("  4. python3 scripts/qa_check.py %s/full.md   # 质检" % args.out)


if __name__ == "__main__":
    main()
