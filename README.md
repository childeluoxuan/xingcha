# 星槎 · 洛轩的 AI 手记

一个零依赖的中文静态知识站。用 Python 把 Markdown 编译成带宋代山水气质、朱砂印章与星图坐标的阅读空间。

- 12 篇长文，6 个分类，约 1.5 万字
- 首页 / 知识库 / 标签 / 行旅 / 项目 / 此刻 / 关于 / 404
- 日间与夜读双主题，移动端适配，无外部字体、CDN 与统计脚本
- 生成器只依赖 Python 标准库，构建产物可直接扔进任意静态托管

## 快速开始

要求 Python 3.9+，不需要 pip、Node 或任何第三方包。

~~~bash
cd xingcha

# 只构建，产物在 dist/
python build.py

# 构建并启动本地预览（http://127.0.0.1:8899）
python build.py --serve
~~~

如果 8899 被占用，也可以构建后手动起一个静态服务器：

~~~bash
python -m http.server 8899 --directory dist
~~~

构建成功会打印文章数、总字数与各分类篇数：

~~~text
built 12 articles, 15,558 chars -> .../xingcha/dist
categories: 学习方法(2), 上下文与提示(3), ...
~~~

## 目录结构

~~~text
xingcha/
├─ build.py              # 生成器：Markdown 渲染、模板、RSS、sitemap
├─ src/
│  ├─ site.json          # 站点信息、分类、项目、时间线、此刻、致谢
│  ├─ articles/*.md      # 文章正文与 frontmatter
│  └─ assets/            # styles.css / app.js / favicon.svg，原样复制
└─ dist/                 # 构建产物，不要手改
~~~

dist/ 结构：

~~~text
dist/
├─ index.html  archive.html  tags.html  timeline.html
├─ projects.html  about.html  now.html  404.html
├─ article/<slug>.html
├─ assets/{styles.css,app.js,favicon.svg}
├─ feed.xml  sitemap.xml  robots.txt
~~~

## 写一篇新文章

在 src/articles/ 新建 <slug>.md，frontmatter 如下：

~~~yaml
---
title: 上下文工程：把模型当成一位有洁癖的同事
slug: context-engineering
category: context
date: 2026-11-26
summary: 一句话摘要，会出现在列表、meta description 与 RSS 中。
tags: 上下文, 提示词, 工程方法
featured: true
vertical: 境 · 上下文
---
~~~

字段说明：

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| title | 是 | 文章标题 |
| slug | 是 | 输出文件名 article/<slug>.html |
| category | 是 | 必须是 site.json 中某个分类的 id：method / context / agent / retrieval / build / essay |
| date | 是 | YYYY-MM-DD，用于排序与 sitemap lastmod |
| summary | 是 | 列表摘要与 SEO 描述 |
| tags | 否 | 英文逗号分隔 |
| featured | 否 | true 时进入首页「精选」 |
| vertical | 否 | 文章页竖排装饰字，如「境 · 上下文」 |

正文支持：二级/三级标题、段落、有序/无序列表、引用、表格、围栏代码块（~~~ 或 ```）、行内代码、粗体、链接、分隔线。标题会自动生成锚点并进入文内目录。

写作约定：

- 标题层级从 ## 开始，页面会自动生成 h1。
- 内链写成 article/xxx.html 或 archive.html 这类相对路径。
- 图片放 src/assets/ 并在 Markdown 中用相对路径引用；构建会原样复制。
- 不写未亲自验证的结论；失败与困惑也是内容的一部分。

## 改站点信息

所有非文章内容集中在 src/site.json：

- title / shortTitle / brandEn / author / tagline / description
- baseUrl：部署域名，影响 sitemap、RSS、robots 与分享链接
- categories：分类顺序、中文名、英文名、字形、描述
- projects：项目卡片与对应文章
- timeline：行旅页时间线
- now / nowUpdated：此刻页
- principles / tools / credits：关于页

新增分类时，id 要保持英文短名，并同步文章 frontmatter 的 category。

## 部署

构建后把 dist/ 整个目录发布即可，不需要服务端渲染或重写规则。

1. 修改 src/site.json 的 baseUrl 为真实地址，例如 https://example.com。
2. python build.py。
3. 上传 dist/ 到 GitHub Pages、Cloudflare Pages、Netlify 或任意静态服务器。

GitHub Pages 示例：把 dist/ 推到 gh-pages 分支，或在 Actions 中构建后发布。若部署在子路径（如 /xingcha），baseUrl 要包含该子路径。

404 页面：dist/404.html 是站点自定义页。GitHub Pages / Netlify 会自动使用；本地 python -m http.server 不会，需要直接访问 /404.html 预览。

## 主题与交互

- 主题：html[data-theme="day" | "night"]，默认夜读；点击页头按钮切换，写入 localStorage 的 xc-theme。
- 移动菜单：页头「菜单」按钮打开全屏抽屉，Esc 关闭，打开时锁定 body 滚动。
- 文内目录：桌面端右侧粘性目录，滚动时高亮当前章节。
- 阅读进度：页头下方 2px 进度条。
- 复制：代码块「复制」与文末「复制链接」，优先 Clipboard API，失败回退 execCommand。
- 搜索：知识库页在前端按标题、摘要、标签过滤，不请求后端。
- 动效遵循 prefers-reduced-motion；焦点样式与 skip link 保留。

## 设计约定

- 色：墨黑 #131210、宣纸 #ece5d6、朱砂 #b23a2f、青灰 #b3ab9b。
- 字：系统中文宋体/黑体栈，不加载外部字体。
- 版式：桌面 12 栏，正文最大约 720px；移动端单栏，文章正文宽 100%。
- 装饰：印章、星图 Canvas、纸纹、竖排题字，均为纯 CSS/Canvas，无图片依赖。
- 原则：先信息架构，再视觉；不用框架与 CDN；首屏零外部请求。

## 隐私

站内「洛轩」是写作身份，不是真实姓名。页面不展示照片、住址、雇主、学校或可定位信息；不接第三方统计、广告、评论与字体 CDN。部署时如需完全匿名，请使用独立域名与专用邮箱，并避免在 commit 中写入真实身份。

## 常见问题

**构建后页面没变化？** dist/ 是生成物，改 src/ 后必须重新 python build.py；浏览器可能缓存 CSS/JS，强制刷新。

**文章 404？** 检查 frontmatter 的 slug 与 category；category 必须是 site.json 中存在的 id。

**RSS / sitemap 域名不对？** 改 src/site.json 的 baseUrl 后重新构建。

**移动端出现横向滚动？** 正文容器应保持 width: 100% 与 min-width: 0；表格在 <=720px 取消 min-width。新增宽元素时用 max-width: 100%。
