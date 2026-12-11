# BY AI｜AI 作品陈列馆

> All did by AI.

一个以静态网页呈现的数字作品集：包含产品陈列首页、可离线使用的书架，以及书籍与工具文档阅读页。页面可直接访问，无需安装或登录；外部资料库链接除外。

## 在线作品

- **作品首页**：[打开陈列馆](https://cui-chuangke.github.io/By-AI/)
- **书架**：[打开书架](https://cui-chuangke.github.io/By-AI/%E4%B9%A6%E6%9E%B6.html) · 支持书籍/链接视图、搜索、分类、置顶，以及浏览器本地保存和 JSON 导入/导出。
- **代表作品**：[《从一到无穷大》翻页阅读器](https://cui-chuangke.github.io/By-AI/%E4%BB%8E%E4%B8%80%E5%88%B0%E6%97%A0%E7%A9%B7%E5%A4%A7_%E7%BF%BB%E9%A1%B5%E9%98%85%E8%AF%BB%E5%99%A8.html) · [线性代数：从箭头到特征值](https://cui-chuangke.github.io/By-AI/shelf_files/%E7%BA%BF%E6%80%A7%E4%BB%A3%E6%95%B0%EF%BC%9A%E4%BB%8E%E7%AE%AD%E5%A4%B4%E5%88%B0%E7%89%B9%E5%BE%81%E5%80%BC.html)
- **源代码与文件**：[GitHub 仓库](https://github.com/Cui-chuangke/By-AI)

## 陈列内容

| 作品 | 类型 | 在线入口 |
|---|---|---|
| 书架 Shelf | 单页书架应用 | [打开](https://cui-chuangke.github.io/By-AI/%E4%B9%A6%E6%9E%B6.html) |
| 《从一到无穷大》 | HTML 翻页阅读器 | [阅读](https://cui-chuangke.github.io/By-AI/%E4%BB%8E%E4%B8%80%E5%88%B0%E6%97%A0%E7%A9%B7%E5%A4%A7_%E7%BF%BB%E9%A1%B5%E9%98%85%E8%AF%BB%E5%99%A8.html) |
| VS Code 操作手册 | HTML 手册 | [查看](https://cui-chuangke.github.io/By-AI/shelf_files/VSCode_%E6%93%8D%E4%BD%9C%E6%89%8B%E5%86%8C.html) |
| GitHub 操作手册 | HTML 手册 | [查看](https://cui-chuangke.github.io/By-AI/shelf_files/GitHub_%E6%93%8D%E4%BD%9C%E6%89%8B%E5%86%8C.html) |
| 《读者》2025 言论汇编 | HTML 汇编 | [阅读](https://cui-chuangke.github.io/By-AI/shelf_files/%E8%AF%BB%E8%80%852025%E5%B9%B4%E8%A8%80%E8%AE%BA%E6%B1%87%E7%BC%96.html) |
| 《读者》2024 言论汇编 | HTML 汇编 | [阅读](https://cui-chuangke.github.io/By-AI/shelf_files/%E8%AF%BB%E8%80%852024%E5%B9%B4%E8%A8%80%E8%AE%BA%E6%B1%87%E7%BC%96%281%29.html) |
| 高等数学方法与技巧全书 | PDF 阅读器 | [阅读](https://cui-chuangke.github.io/By-AI/shelf_files/pdf_dark_viewer.html?f=%E9%AB%98%E等%E6%95%B0%E5%AD%A6%E6%96%B9%E6%B3%95%E4%B8%8E%E6%8A%80%E5%B7%A7%E5%85%A8%E4%B9%A6.pdf&t=%E9%AB%98%E7%AD%89%E6%95%B0%E5%AD%A6%E6%96%B9%E6%B3%95%E4%B8%8E%E6%8A%80%E5%B7%A7%E5%85%A8%E4%B9%A6) |
| 线性代数：从箭头到特征值 | 插图式 HTML 教材 | [阅读](https://cui-chuangke.github.io/By-AI/shelf_files/%E7%BA%BF%E6%80%A7%E4%BB%A3%E6%95%B0%EF%BC%9A%E4%BB%8E%E7%AE%AD%E5%A4%B4%E5%88%B0%E7%89%B9%E5%BE%81%E5%80%BC.html) |
| GitHub / VS Code 快速上手资源清单 | 外部在线文档 | [访问](https://www.workbuddy.cn/space/d/ei2Jcb2RnqnWFM5DUi3BhK)（可能需要 WorkBuddy 登录） |

## 技术与使用

- 静态 HTML、CSS、JavaScript；由 GitHub Pages 托管。
- 书架使用浏览器 `localStorage` 保存个人调整，可导入/导出 JSON 备份。
- 在线书架和阅读页无需安装；使用本地文件时，下载仓库后打开相应 HTML 文件。

## 仓库结构

```text
index.html       作品陈列首页
书架.html         双视图书架
shelf.json       书架数据备份
images/          封面图片
shelf_files/     手册、汇编、教材、PDF 与阅读器
```

GitHub Pages 当前从 `gh-pages` 分支根目录发布；`main` 与发布分支的文件内容并不完全相同，请以在线作品链接为准。

## 内容说明

本项目展示对既有 HTML、PDF 和资料链接的整理、转换与界面构建。请仅在拥有相应使用权限的前提下访问或传播其中的内容。