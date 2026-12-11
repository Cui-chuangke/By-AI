---
name: deep-deliverable
display_name: 长文档高质量交付
display_name_en: Deep Deliverable
description: "长文档与大工程的高质量交付范式。定边界、多源取材并标注可信度、骨架先行、分块落盘、排版渲染、逐页视觉校验，直到成品真正可交付。当用户说保证质量、不限时间、做全、做完整、所有内容都要、深度整理、做成手册或白皮书，或产出物是多章节长文（超过 5000 字，含公式、表格、图表、代码）时使用。"
description_zh: "把一次性的长文写作，变成可验收的六步流程：先定边界，再多源取材，骨架先行，分块落盘，渲染成 PDF，最后逐页验看。自带零依赖质检脚本和 Markdown 转 PDF 管线。"
description_en: "A repeatable workflow for producing long, high-quality documents. Scope definition, multi-source research with confidence labels, outline-first writing, chunked drafting, PDF rendering, and page-by-page visual QA. Ships with a zero-dependency QA checker and a Markdown-to-PDF pipeline."
version: 1.1.0
author: "崔奥杰"
agent_created: true
examples_zh:
  - "帮我做一份完整的行业调研报告，保证质量，不限时间"
  - "把这些资料整理成一本手册，要有目录和速查页"
  - "帮我检查这份 PDF 有没有排版问题"
examples_en:
  - "Write a complete industry research report. Quality over speed."
  - "Turn these notes into a handbook with a table of contents."
  - "Check this PDF for layout problems."
---

# 长文档高质量交付

长文档翻车的方式是固定的几种。这套流程不按"写作顺序"排，按"防翻车"排。**核心认知只有一句：写完不等于交付，没渲染、没逐页看过的文档不算完成。**

## 什么时候用，什么时候不用

**用**：多章节手册、调研报告、白皮书、课程讲义、体系化文档；字数 5000 以上；含公式、表格、图表；用户强调"保证质量""不限时""做全"。

**不用**：一句话问答、短文案、单次数据查询、代码调试、格式转换。这类直接做，套流程反而慢。

---

## 五步工作流

### 第一步　把"所有"翻译成可检验的边界

用户说"所有""完整""全部"时，不要空口答应，也不要反问"你要哪些"。要做的是**找参照系，把模糊词落成能打勾的清单**。

1. 找参照系：教材目录？考试大纲？行业规范？竞品功能表？
2. 划边界：覆盖什么、不覆盖什么、按什么判"覆盖了"
3. 写进成品：用一句话声明在前言第一屏，例如"覆盖 X 全册与 Y 主线，不含 Z"

没有参照系的"全"是无底洞，有参照系的"全"是可以逐条打勾的清单。这一步做完，工作量才估得准。

> 细节与话术见 `references/scope-and-research.md`

### 第二步　多源取材，标出可信度

- 需要多个维度时**并行检索**，不要串行等待
- 不同平台各有盲区：百科给背景、官网给事实、社区给体感、论文给结论
- 用户点名了平台（某站、某库、某博主）就先在那里找，不够再扩，**扩之前告知用户**
- 交叉验证：两个独立来源一致记"已核"；单一来源记"参考"；查不到记"待验"
- **标注用中文词，不用 emoji**。中文字体常缺 emoji 字形，渲染出来就是方块

两条硬规则：不编造专有名词（人名、编号、条款、链接、BV 号、仓库名）；数字给区间，会变的量写"约"。

资源清单是成品的一部分：每条写清"是什么、适合谁、为什么推荐"，不要只堆名字。

> 检索策略与标注规范见 `references/scope-and-research.md`

### 第三步　骨架先行

两种骨架，选错就写不顺：

- **并列式**（手册、方法集）：章节平级，靠目录导航
- **递进式**（报告、论文、方案）：前章是后章前提，靠逻辑导航

每一节必须回答一个**读者会问的具体问题**。答不出来的节，删掉或合并。这是防注水最有效的一招。

大纲写完，拿第一步的参照系逐条打勾，缺的补上，补不了的写进"不覆盖"清单。

> 两套骨架模板在 `templates/`，撰写要领见 `references/outline-and-drafting.md`

### 第四步　分块落盘

**单块 2000–4000 字，写完立刻存文件，不要留在对话里。** 原因很实际：对话上下文会被压缩，长文会丢；文件不会。

动笔前先定体例：术语统一用哪个说法、编号层级怎么排、表格几列、引用块专门承载什么。体例不一致是长文最显眼的粗糙感来源。

跨块引用先写文字指代（"见第三篇"），全部写完后做一次全局检索核对编号。

> 分块策略与体例清单见 `references/outline-and-drafting.md`

### 第五步　排版与逐页校验

这一步是最容易被跳过、也最能拉开质量差距的。

**排版**：Markdown → 公式预渲染 SVG → HTML → PDF。WeasyPrint 不执行 JavaScript，公式必须预渲染，否则原样显示成 `$x^2$`。

```bash
bash scripts/setup.sh                                   # 首次装依赖
python3 scripts/md2pdf.py book.md -o book.pdf --title "书名"
```

**质检**（零依赖，任何环境都能跑）：

```bash
python3 scripts/qa_check.py book.md            # 检查 markdown
python3 scripts/qa_check.py book.pdf --strict  # 检查 PDF（需 PyMuPDF）
```

**逐页视觉校验**（脚本查不出来的，人眼必须看）：

1. 每页渲染成图片
2. 按质检报告里的"可疑页"重点看
3. 六项逐一过：方块乱码、整页空白、表格跨页断裂、公式被裁切、标题孤行、目录页码错位
4. **一次只修一个问题**，修完重新生成再看。多改齐下会定位不到是哪个改动引入的新问题

> 排版六个坑与完整检查清单见 `references/rendering-and-qa.md`

---

## 质量门：六条全过才算交付

1. 全文检索无占位符、无乱码、无 TODO 残留
2. 无无理由的空白页
3. 目录页码与实际一致
4. 公式、表格、图完整渲染，无裁切
5. 每个关键事实有来源或有可信度标注
6. 覆盖边界写在文档里，不是只在对话里说过

`qa_check.py --strict` 覆盖第 1、2、4 条的下限，其余仍需人判断。

---

## 交付时说什么

- **成品 + 源文件**：PDF 给人看，Markdown 给人改
- **一页入口**：摘要、速查卡或导读，否则读者进不去
- **说清边界**：覆盖了什么、没覆盖什么、哪些是估算
- **不吹完美**：主动说"这三处没核到原始来源"，比说"全部已核实"更可信

---

## 反模式

| 反模式 | 为什么错 |
|---|---|
| 一口气生成全文 | 截断 + 上下文丢失，且无法局部修正 |
| 在对话里输出长文 | 用户拿不走，压缩后也留不住 |
| 声称"已核实"但没渲染过 | 公式、乱码、分页问题一个都发现不了 |
| 用 emoji 做状态标记 | 中文字体缺字形，变成方块 |
| 只给资源名字不给理由 | 读者无法判断该不该看 |
| 目录不复核 | 改过章节顺序后页码全错，是成品最刺眼的硬伤 |
| 用"所有"回应"所有" | 承诺无法验证，交付时一定对不上 |

---

## 资源目录

| 路径 | 内容 | 何时读 |
|---|---|---|
| `references/scope-and-research.md` | 边界定义、检索策略、可信度标注 | 第一步、第二步 |
| `references/outline-and-drafting.md` | 骨架设计、分块撰写、体例清单 | 第三步、第四步 |
| `references/rendering-and-qa.md` | 六个排版坑、逐页检查清单 | 第五步 |
| `references/publish-workbuddy.md` | 打包成 WorkBuddy 技能的规范与发布流程 | 要上架时 |
| `templates/outline-parallel.md` | 并列式骨架模板 | 第三步 |
| `templates/outline-progressive.md` | 递进式骨架模板 | 第三步 |
| `templates/qa-report.md` | 质检报告模板 | 第五步 |
| `scripts/qa_check.py` | 质检器（零依赖） | 第五步 |
| `scripts/scaffold.py` | 生成章节骨架与分块文件 | 第三步 |
| `scripts/md2pdf.py` | Markdown 转 PDF 管线 | 第五步 |
| `scripts/setup.sh` | 依赖安装 | 首次运行 |
| `scripts/package.sh` | 打包成可分发的 zip | 上架前 |
