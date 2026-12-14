# BY AI

> All did by AI.

一个由 AI 从零搭建的离线书架：入口是单文件 HTML，架上 4 本读物与 4 张封面全部自制，双击即开，断网可读。

[打开产品陈列馆](./index.html) · [打开书架](./书架.html) · [GitHub 仓库](https://github.com/Cui-chuangke/by-ai)

## Products

| # | 产品 | 类型 | 入口 |
|---|---|---|---|
| 01 | **书架 Shelf** | 自包含双视图书架 | [打开](./书架.html) |
| 02 | VS Code 操作手册 | 自制 HTML 手册 | [查看](./shelf_files/VSCode_操作手册.html) |
| 03 | GitHub 操作手册 | 自制 HTML 手册 | [查看](./shelf_files/GitHub_操作手册.html) |
| 04 | 线性代数：从箭头到特征值 | 自撰讲义 · 21 幅 SVG 图解 + 40 道例题 | [阅读](./shelf_files/线性代数：从箭头到特征值.html) |
| 05 | 数学分析：题型与例题精讲 | 自撰讲义 · 23 章 / 693 个原生 MathML 公式 | [阅读](./shelf_files/数学分析全书题型与例题精讲.html) |

## Shelf data

`书架.html` 是单文件入口；`shelf.json` 是等价清单备份，可在书架的「⋯ → 导入备份」中恢复。

- 书籍视图：4 本
- 链接视图：2 条官方文档链接
- 主题：深色
- 存储：浏览器 `localStorage`，可导出 / 导入 JSON
- 加书：浏览器原生文件选择器，从「此电脑」逐级点选，不用手输路径

## Repository structure

```text
index.html                 产品卡片式陈列馆首页
书架.html                   书架入口
shelf.json                  书架清单备份
covers/                     4 张自制封面
shelf_files/                4 本自制读物 + PDF 暗色阅读通道
```

## Notes

书架、读物、插图、例题与封面均在 AI 协作下从零生成。架上不含第三方扫描件或整本转载，也不含个人信息。
