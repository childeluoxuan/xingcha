#!/usr/bin/env python3
"""星槎 · 洛轩的 AI 手记 — 零依赖静态站点生成器.

用法:
    python build.py            # 生成 dist/
    python build.py --serve    # 生成后用本地服务器预览
"""
import html
import json
import math
import re
import shutil
import sys
from collections import Counter, OrderedDict
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
DIST = ROOT / "dist"

# ---------------------------------------------------------------- utilities

def esc(value):
    return html.escape(str(value), quote=True)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def strip_markdown(text):
    text = re.sub(r"~~~.*?~~~", "", text, flags=re.S)
    text = re.sub(r"\x60[^\x60]*\x60", "", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[#>*_~\-]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def count_words(text):
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    latin = len(re.findall(r"[A-Za-z0-9_]+", text))
    return cjk + latin


def fmt_num(n):
    return "{:,}".format(n)


SEASONS = {1: "冬", 2: "冬", 3: "春", 4: "春", 5: "春", 6: "夏",
           7: "夏", 8: "夏", 9: "秋", 10: "秋", 11: "秋", 12: "冬"}
CN_DIGITS = "〇一二三四五六七八九"


def cn_year(year):
    return "".join(CN_DIGITS[int(d)] for d in str(year))


def cn_month(month):
    if month <= 10:
        return CN_DIGITS[month] if month < 10 else "十"
    return "十" + CN_DIGITS[month - 10]


# ---------------------------------------------------------------- markdown

def slugify_heading(text):
    text = re.sub(r"[*_~\[\]()#\x60]", "", text)
    text = text.strip().lower()
    text = re.sub(r"[^\w\u4e00-\u9fff]+", "-", text)
    return text.strip("-") or "section"


class Markdown:
    def __init__(self):
        self.headings = []
        self.used_ids = Counter()

    def unique_id(self, text):
        base = slugify_heading(text)
        self.used_ids[base] += 1
        n = self.used_ids[base]
        return base if n == 1 else base + "-" + str(n)

    def inline(self, text):
        codes = []

        def stash(match):
            codes.append(esc(match.group(1)))
            return "\x00I%d\x00" % (len(codes) - 1)

        text = re.sub(r"\x60([^\x60\n]+)\x60", stash, text)
        text = esc(text)

        def image(match):
            alt, src = match.group(1), match.group(2)
            caption = '<figcaption>%s</figcaption>' % alt if alt else ""
            return ('<figure class="figure"><img src="%s" alt="%s" loading="lazy" />%s</figure>'
                    % (esc(src), esc(alt), caption))

        text = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", image, text)

        def link(match):
            label, href = match.group(1), match.group(2)
            extra = ""
            if href.startswith("http"):
                extra = ' target="_blank" rel="noopener"'
            return '<a href="%s"%s>%s</a>' % (esc(href), extra, label)

        text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, text)
        text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
        text = re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"<em>\1</em>", text)
        text = re.sub(r"~~(.+?)~~", r"<del>\1</del>", text)
        text = re.sub(r"--", "——", text)
        for i, code in enumerate(codes):
            text = text.replace("\x00I%d\x00" % i, "<code>%s</code>" % code)
        return text

    def blocks(self, lines, in_callout=False):
        out = []
        i = 0
        n = len(lines)
        while i < n:
            line = lines[i]
            stripped = line.strip()

            if not stripped:
                i += 1
                continue

            if stripped.startswith("\x00B") and stripped.endswith("\x00"):
                out.append(stripped)
                i += 1
                continue

            # callout
            m = re.match(r"^:::(note|tip|warn|quote)\s*(.*)$", stripped)
            if m:
                kind, label = m.group(1), m.group(2).strip()
                j = i + 1
                inner = []
                while j < n and lines[j].strip() != ":::":
                    inner.append(lines[j])
                    j += 1
                label_html = ('<p class="callout__label">%s</p>' % self.inline(label)) if label else ""
                out.append('<aside class="callout callout--%s">%s%s</aside>'
                           % (kind, label_html, "".join(self.blocks(inner, True))))
                i = j + 1
                continue

            # heading
            m = re.match(r"^(#{1,4})\s+(.*)$", stripped)
            if m:
                level = len(m.group(1))
                text = m.group(2).strip()
                if level == 1:
                    i += 1
                    continue
                hid = self.unique_id(text)
                self.headings.append((level, text, hid))
                anchor = ('<a class="anchor" href="#%s" aria-label="锚点">#</a>' % hid)
                out.append("<h%d id=\"%s\">%s%s</h%d>" % (level, hid, self.inline(text), anchor, level))
                i += 1
                continue

            # horizontal rule
            if re.match(r"^(-{3,}|\*{3,})$", stripped):
                out.append('<hr />')
                i += 1
                continue

            # table
            if "|" in stripped and i + 1 < n and re.match(r"^\|?[\s:\-|]+\|?$", lines[i + 1].strip()):
                j = i
                rows = []
                while j < n and "|" in lines[j] and lines[j].strip():
                    rows.append(lines[j].strip())
                    j += 1
                out.append(self.table(rows))
                i = j
                continue

            # blockquote
            if stripped.startswith("> "):
                j = i
                quote = []
                while j < n and lines[j].strip().startswith(">"):
                    quote.append(lines[j].strip()[1:].strip())
                    j += 1
                out.append("<blockquote><p>%s</p></blockquote>" % self.inline(" ".join(quote)))
                i = j
                continue

            # lists
            if re.match(r"^[-*]\s+", stripped):
                j = i
                items = []
                while j < n and re.match(r"^[-*]\s+", lines[j].strip()):
                    items.append(re.sub(r"^[-*]\s+", "", lines[j].strip()))
                    j += 1
                out.append("<ul>%s</ul>" % "".join("<li>%s</li>" % self.inline(it) for it in items))
                i = j
                continue

            if re.match(r"^\d+\.\s+", stripped):
                j = i
                items = []
                while j < n and re.match(r"^\d+\.\s+", lines[j].strip()):
                    items.append(re.sub(r"^\d+\.\s+", "", lines[j].strip()))
                    j += 1
                out.append("<ol>%s</ol>" % "".join("<li>%s</li>" % self.inline(it) for it in items))
                i = j
                continue

            # paragraph
            para = [stripped]
            j = i + 1
            while j < n:
                nxt = lines[j].strip()
                if (not nxt or nxt.startswith("#") or nxt.startswith("> ") or
                        nxt.startswith(":::") or re.match(r"^[-*]\s+", nxt) or
                        re.match(r"^\d+\.\s+", nxt) or re.match(r"^(-{3,}|\*{3,})$", nxt) or
                        (nxt.startswith("\x00B") and nxt.endswith("\x00"))):
                    break
                para.append(nxt)
                j += 1
            out.append("<p>%s</p>" % self.inline(join_lines(para)))
            i = j
        return out

    def table(self, rows):
        parsed = []
        for row in rows:
            cells = [c.strip() for c in row.strip("|").split("|")]
            if all(re.match(r"^:?-{2,}:?$", c) for c in cells if c):
                continue
            parsed.append(cells)
        if not parsed:
            return ""
        head = parsed[0]
        body = parsed[1:]
        thead = "".join("<th>%s</th>" % self.inline(c) for c in head)
        tbody = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % self.inline(c) for c in row) for row in body)
        return '<div class="table-wrap"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (thead, tbody)

    def render(self, text):
        text = text.replace("\r\n", "\n")
        codes = []
        pattern = re.compile(r"^~~~([A-Za-z0-9_+-]*)\n(.*?)^~~~$", re.S | re.M)

        def stash(match):
            lang = match.group(1) or "text"
            body = match.group(2)
            codes.append((lang, body))
            return "\x00B%d\x00" % (len(codes) - 1)

        text = pattern.sub(stash, text)
        html_out = "".join(self.blocks(text.split("\n")))
        for idx, (lang, body) in enumerate(codes):
            label = {"text": "文本", "ts": "TypeScript", "js": "JavaScript", "py": "Python",
                     "python": "Python", "bash": "Shell", "json": "JSON", "html": "HTML",
                     "css": "CSS", "sql": "SQL", "yaml": "YAML", "md": "Markdown"}.get(lang, lang)
            block = ('<div class="code-block"><div class="code-block__head"><span>%s</span>'
                     '<button class="copy-code" type="button" data-copy>复制</button></div>'
                     '<pre><code class="language-%s">%s</code></pre></div>') % (
                label, esc(lang), html.escape(body.rstrip("\n")))
            html_out = html_out.replace("\x00B%d\x00" % idx, block)
        return html_out


def join_lines(lines):
    out = ""
    for line in lines:
        if out and re.search(r"[A-Za-z0-9\]\)]$", out) and re.match(r"^[A-Za-z0-9(\[]", line):
            out += " "
        out += line
    return out


def parse_frontmatter(text):
    meta = {}
    body = text
    if text.lstrip().startswith("---"):
        raw = text.lstrip()
        parts = raw.split("---", 2)
        if len(parts) >= 3:
            fm = parts[1]
            body = parts[2].lstrip("\n")
            for line in fm.strip().splitlines():
                if ":" not in line:
                    continue
                key, value = line.split(":", 1)
                key = key.strip()
                value = value.strip()
                if key == "tags":
                    meta[key] = [v.strip() for v in re.split(r"[,，]", value) if v.strip()]
                elif value.lower() in ("true", "false"):
                    meta[key] = value.lower() == "true"
                else:
                    meta[key] = value.strip('"').strip("'")
    return meta, body


# ---------------------------------------------------------------- data

def load_site():
    site = read_json(SRC / "site.json")
    articles = []
    for path in sorted((SRC / "articles").glob("*.md")):
        meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        md = Markdown()
        content = md.render(body)
        meta = dict(meta)
        meta["slug"] = meta.get("slug") or path.stem
        meta["content"] = content
        meta["headings"] = md.headings
        meta["chars"] = count_words(body)
        meta["minutes"] = max(2, math.ceil(meta["chars"] / 420))
        meta["plain"] = strip_markdown(body)
        meta["excerpt"] = meta.get("summary") or meta["plain"][:120]
        meta["date_obj"] = datetime.strptime(meta["date"], "%Y-%m-%d").date()
        meta["url"] = "article/%s.html" % meta["slug"]
        articles.append(meta)
    articles.sort(key=lambda a: a["date_obj"], reverse=True)
    for idx, article in enumerate(articles):
        article["prev"] = articles[idx + 1] if idx + 1 < len(articles) else None
        article["next"] = articles[idx - 1] if idx > 0 else None
    site["articles"] = articles
    site["categories_by_id"] = {c["id"]: c for c in site["categories"]}
    site["tags"] = Counter(tag for a in articles for tag in a.get("tags", []))
    site["total_chars"] = sum(a["chars"] for a in articles)
    site["years"] = max(1, round((date.today() - min(a["date_obj"] for a in articles)).days / 365))
    for article in articles:
        article["cat"] = site["categories_by_id"].get(article["category"], {})
    return site


# ---------------------------------------------------------------- icons

ICONS = {
    "arrow": '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M5 12h14M13 6l6 6-6 6"/></svg>',
    "arrow-up": '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M7 17 17 7M8 7h9v9"/></svg>',
    "search": '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
    "menu": '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M4 7h16M4 12h16M4 17h10"/></svg>',
    "close": '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M6 6l12 12M18 6 6 18"/></svg>',
    "share": '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M14 4h6v6M20 4 10 14"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>',
}

NAV = [
    ("home", "首页", "壹", "index.html"),
    ("archive", "知识库", "贰", "archive.html"),
    ("projects", "造物", "叁", "projects.html"),
    ("timeline", "行旅", "肆", "timeline.html"),
    ("now", "此刻", "伍", "now.html"),
    ("about", "关于", "陆", "about.html"),
]


def nav_html(site, page, root):
    items = []
    for key, label, num, href in NAV:
        active = " is-active" if page == key else ""
        items.append('<a class="nav__link%s" href="%s%s"><span class="nav__no">%s</span>%s</a>'
                     % (active, root, href, num, label))
    return "".join(items)


def mobile_nav(page, root):
    items = []
    for idx, (key, label, num, href) in enumerate(NAV):
        active = " is-active" if page == key else ""
        items.append('<a class="mobile-menu__link%s" href="%s%s"><span>%s</span><em>%s</em><i>%s</i></a>'
                     % (active, root, href, num, label, ICONS["arrow"]))
    return "".join(items)


def brand(root, site):
    return ('<a class="brand" href="%sindex.html" aria-label="星槎 · 首页">'
            '<span class="seal brand__seal" aria-hidden="true"><span>洛</span><span>轩</span></span>'
            '<span class="brand__text"><strong>%s</strong><em>%s</em></span></a>'
            % (root, esc(site["shortTitle"]), esc(site["brandEn"])))


def header(site, page, root):
    return ('<a class="skip-link" href="#main">跳到正文</a>'
            '<header class="site-head" data-head><div class="site-head__inner">'
            + brand(root, site)
            + '<nav class="nav" aria-label="主导航">' + nav_html(site, page, root) + '</nav>'
            + '<div class="head-actions">'
            + '<a class="icon-btn" href="%sarchive.html" aria-label="检索手记" title="检索（按 /）">%s</a>' % (root, ICONS["search"])
            + '<button class="theme-toggle" type="button" data-theme-toggle aria-label="切换夜读模式" aria-pressed="false">'
            + '<span class="theme-toggle__track"><span class="theme-toggle__dot"></span></span><span class="theme-toggle__label" data-theme-label>夜读</span></button>'
            + '<button class="menu-btn" type="button" data-menu-open aria-label="打开菜单" aria-expanded="false">%s</button>' % ICONS["menu"]
            + '</div></div></header>'
            + '<div class="mobile-menu" data-menu hidden>'
            + '<div class="mobile-menu__head"><span>目录</span><button class="menu-btn" type="button" data-menu-close aria-label="关闭菜单">%s</button></div>' % ICONS["close"]
            + '<nav class="mobile-menu__nav" aria-label="移动端导航">' + mobile_nav(page, root) + '</nav>'
            + '<p class="mobile-menu__note">以纸为舟，以码为桨。</p></div>')


def footer(site, root):
    cat_links = "".join('<a href="%sarchive.html?cat=%s">%s</a>' % (root, c["id"], esc(c["zh"])) for c in site["categories"])
    return ('<footer class="site-foot"><div class="site-foot__inner">'
            '<div class="site-foot__grid">'
            '<div class="site-foot__brand">' + brand(root, site) +
            '<p>%s</p><p class="site-foot__tiny">以文会友，以代码证道。</p></div>'
            '<div class="site-foot__col"><h4>索引</h4>'
            '<a href="%sarchive.html">全部手记</a><a href="%stags.html">标签</a><a href="%sprojects.html">造物</a><a href="%stimeline.html">行旅</a><a href="%snow.html">此刻</a><a href="%sabout.html">关于</a></div>'
            '<div class="site-foot__col"><h4>六卷</h4>%s</div>'
            '<div class="site-foot__col"><h4>声明</h4>'
            '<p>本站不收集访客数据，不使用追踪脚本。文中观点仅为个人学习所得，难免偏颇，欢迎指正。</p>'
            '<p class="site-foot__tiny">© %s 洛轩 · 保留文字版权</p></div>'
            '</div><div class="site-foot__watermark" aria-hidden="true">星槎</div>'
            '<div class="site-foot__bottom"><span>%s</span><span>以「星槎」为舟，往来天河</span></div>'
            '</div></footer>' % (esc(site["description"]), root, root, root, root, root, root, cat_links, date.today().year, esc(site["tagline"])))


def layout(site, page, title, description, body, depth=0, body_class="", extra_head=""):
    root = "../" * depth
    full_title = title if page != "home" else site["title"]
    og_type = "article" if page == "article" else "website"
    year = date.today().year
    return ('<!doctype html><html lang="zh-CN" data-theme="day"><head><meta charset="utf-8" />'
            '<meta name="viewport" content="width=device-width, initial-scale=1" />'
            '<title>%s</title><meta name="description" content="%s" />'
            '<meta name="author" content="%s" /><meta name="theme-color" content="#f4efe4" />'
            '<meta property="og:type" content="%s" /><meta property="og:title" content="%s" />'
            '<meta property="og:description" content="%s" /><meta property="og:site_name" content="%s" />'
            '<meta name="twitter:card" content="summary_large_image" />'
            '<link rel="icon" href="%sassets/favicon.svg" type="image/svg+xml" />'
            '<link rel="stylesheet" href="%sassets/styles.css" />'
            '<script>try{document.documentElement.dataset.theme=localStorage.getItem("xc-theme")||"day"}catch(e){}</script>'
            '%s</head><body class="%s" data-page="%s">'
            '<div class="paper-grain" aria-hidden="true"></div>'
            '<div class="cursor-aura" data-aura aria-hidden="true"></div>'
            % (esc(full_title), esc(description), esc(site["author"]), og_type, esc(full_title),
               esc(description), esc(site["title"]), root, root, extra_head, body_class, page)
            + header(site, page, root)
            + '<main id="main">' + body + '</main>'
            + footer(site, root)
            + '<script src="%sassets/app.js" defer></script></body></html>' % root)


# ---------------------------------------------------------------- components

def category_label(article, root, link=False):
    cat = article.get("cat") or {}
    name = cat.get("zh", article.get("category", ""))
    if link:
        return '<a class="cat-label" href="%sarchive.html?cat=%s">%s</a>' % (root, cat.get("id", ""), esc(name))
    return '<span class="cat-label">%s</span>' % esc(name)


def article_meta(article, root):
    d = article["date_obj"]
    return ('<span>%04d.%02d.%02d</span><span>%s</span><span>约 %d 分钟</span>'
            % (d.year, d.month, d.day, esc(cn_year(d.year) + " · " + SEASONS[d.month]), article["minutes"]))


def article_card(article, root, index=0):
    return ('<a class="post-card reveal" href="%s%s" data-cat="%s" data-date="%s" data-tags="%s">'
            '<span class="post-card__no">%02d</span>'
            '<div class="post-card__body"><div class="post-card__meta">%s<span>%s</span><span>约 %d 分钟</span></div>'
            '<h3>%s</h3><p>%s</p>'
            '<div class="post-card__foot"><span class="tag-line">%s</span><span class="post-card__read">阅读 %s</span></div></div>'
            '</a>'
            % (root, article["url"], article.get("category", ""), article["date"],
               esc(",".join(article.get("tags", []))), index + 1,
               category_label(article, root), article["date"], article["minutes"], esc(article["title"]),
               esc(article["summary"]), " · ".join(esc(t) for t in article.get("tags", [])[:3]), ICONS["arrow"]))


def featured_section(site, root):
    featured = [a for a in site["articles"] if a.get("featured")][:3]
    if len(featured) < 3:
        rest = [a for a in site["articles"] if a not in featured]
        featured += rest[: 3 - len(featured)]
    lead, sides = featured[0], featured[1:]
    lead_html = ('<a class="feature feature--lead reveal" href="%s%s">'
                 '<span class="feature__no">01</span>'
                 '<span class="feature__cat">%s</span>'
                 '<h3>%s</h3><p>%s</p>'
                 '<div class="feature__meta">%s</div>'
                 '<span class="feature__arrow">%s</span></a>'
                 % (root, lead["url"], esc(lead["cat"].get("zh", "")), esc(lead["title"]),
                    esc(lead["summary"]), article_meta(lead, root), ICONS["arrow-up"]))
    side_html = "".join('<a class="feature feature--side reveal" href="%s%s">'
                        '<span class="feature__no">%02d</span><span class="feature__cat">%s</span>'
                        '<h3>%s</h3><p>%s</p><div class="feature__meta">%s</div></a>'
                        % (root, a["url"], i + 2, esc(a["cat"].get("zh", "")), esc(a["title"]),
                           esc(a["summary"]), article_meta(a, root))
                        for i, a in enumerate(sides))
    return ('<section class="section section--recent" aria-labelledby="recent-head">'
            '<div class="section-head reveal"><span class="section-head__no">壹</span>'
            '<div><p class="section-head__en">RECENT NOTES</p><h2 id="recent-head">近作</h2></div>'
            '<span class="section-head__line"></span>'
            '<a class="text-link" href="%sarchive.html">全部手记 %s</a></div>'
            '<div class="featured">%s<div class="featured__side">%s</div></div></section>'
            % (root, ICONS["arrow"], lead_html, side_html))


def timeline_section(site, root):
    items = site["timeline"][:4]
    rows = "".join('<div class="tl-row reveal"><span class="tl-row__year">%s</span>'
                   '<span class="tl-row__dot"></span><div class="tl-row__body"><span class="tl-row__period">%s</span>'
                   '<h3>%s</h3><p>%s</p></div><span class="tl-row__tag">%s</span></div>'
                   % (esc(it["year"]), esc(it["period"]), esc(it["title"]), esc(it["desc"]), esc(it["tag"]))
                   for it in items)
    return ('<section class="section section--timeline" aria-labelledby="timeline-head">'
            '<div class="section-head reveal"><span class="section-head__no">贰</span>'
            '<div><p class="section-head__en">THE JOURNEY</p><h2 id="timeline-head">行旅</h2></div>'
            '<span class="section-head__line"></span>'
            '<a class="text-link" href="%stimeline.html">完整历程 %s</a></div>'
            '<div class="timeline-preview">%s</div></section>' % (root, ICONS["arrow"], rows))


def category_section(site, root):
    cards = []
    for idx, cat in enumerate(site["categories"]):
        count = sum(1 for a in site["articles"] if a.get("category") == cat["id"])
        cards.append('<a class="cat-card reveal" href="%sarchive.html?cat=%s" style="--i:%d">'
                     '<span class="cat-card__glyph" aria-hidden="true">%s</span>'
                     '<span class="cat-card__en">%s</span><h3>%s</h3><p>%s</p>'
                     '<span class="cat-card__foot"><span>%d 篇</span><span>读这一卷 %s</span></span></a>'
                     % (root, cat["id"], idx, esc(cat["glyph"]), esc(cat["en"]), esc(cat["zh"]),
                        esc(cat["desc"]), count, ICONS["arrow"]))
    return ('<section class="section section--cats" aria-labelledby="cats-head">'
            '<div class="section-head reveal"><span class="section-head__no">叁</span>'
            '<div><p class="section-head__en">SIX SCROLLS</p><h2 id="cats-head">六卷</h2></div>'
            '<span class="section-head__line"></span><span class="section-head__aside">把所学分门别类，才看得见自己的盲区</span></div>'
            '<div class="cat-grid">%s</div></section>' % ("".join(cards)))


def project_card(project, root, index=0):
    return ('<a class="project-card reveal" href="%sprojects.html#%s">'
            '<span class="project-card__no">%02d</span><span class="project-card__glyph" aria-hidden="true">%s</span>'
            '<div class="project-card__head"><h3>%s</h3><span class="project-card__status">%s</span></div>'
            '<p class="project-card__sub">%s</p><p class="project-card__desc">%s</p>'
            '<span class="project-card__stack">%s</span></a>'
            % (root, project["id"], index + 1, esc(project["glyph"]), esc(project["name"]),
               esc(project["status"]), esc(project["subtitle"]), esc(project["summary"]),
               " / ".join(esc(s) for s in project["stack"])))


def projects_section(site, root):
    cards = "".join(project_card(p, root, i) for i, p in enumerate(site["projects"][:3]))
    return ('<section class="section section--projects" aria-labelledby="projects-head">'
            '<div class="section-head reveal"><span class="section-head__no">肆</span>'
            '<div><p class="section-head__en">THINGS BUILT</p><h2 id="projects-head">造物</h2></div>'
            '<span class="section-head__line"></span>'
            '<a class="text-link" href="%sprojects.html">全部造物 %s</a></div>'
            '<div class="project-grid">%s</div></section>' % (root, ICONS["arrow"], cards))


# ---------------------------------------------------------------- pages

def home_page(site):
    root = ""
    latest = site["articles"][0]
    stats = [("篇", len(site["articles"]), "手记"), ("卷", len(site["categories"]), "专题"),
             ("字", site["total_chars"], "累计"), ("年", site["years"], "持续记录")]
    stat_html = "".join('<div class="stat"><dt>%s</dt><dd><span>%s</span><em>%s</em></dd></div>'
                        % (esc(label), fmt_num(v), esc(unit)) for unit, v, label in stats)

    branches = "".join('<span class="branch" style="--a:%ddeg"><i>%s</i></span>' % (i * 30, ch)
                       for i, ch in enumerate("子丑寅卯辰巳午未申酉戌亥"))
    marquee_items = ["上下文工程", "Agent 编排", "检索增强", "模型评测", "工具协议", "学习系统", "项目复盘"]
    marquee = "".join('<span>%s</span><b>·</b>' % esc(item) for item in marquee_items) * 2

    hero = ('<section class="hero" aria-labelledby="hero-title">'
            '<div class="hero__top"><span class="eyebrow"><i></i>洛轩的 AI 学习手记</span>'
            '<span class="hero__vertical">在算法的山河里，做一个长期主义者</span></div>'
            '<div class="hero__main"><div class="hero__copy">'
            '<h1 id="hero-title" class="hero__title"><span class="hero__han">星槎</span>'
            '<span class="seal hero__seal" aria-label="洛轩"><span>洛</span><span>轩</span></span></h1>'
            '<p class="hero__lead">旧说天河与海通，有人乘槎而去，<br />十餘日犹见星月。</p>'
            '<p class="hero__desc">我把学习 AI 的过程，当作造一叶自己的星槎。这里收着我关于上下文、Agent、检索与评测的笔记，也收着做项目时踩过的坑。不追热点，只求把一件事真正弄懂，然后写清楚。</p>'
            '<div class="hero__actions"><a class="btn btn--solid" href="%s">读最近一篇 %s</a>'
            '<a class="btn btn--ghost" href="timeline.html">看学习历程</a></div>'
            '<dl class="hero__stats">%s</dl></div>'
            '<div class="hero__visual" aria-hidden="true"><div class="armillary">'
            '<span class="armillary__ring armillary__ring--outer"></span>'
            '<span class="armillary__ring armillary__ring--mid"></span>'
            '<span class="armillary__ring armillary__ring--inner"></span>'
            '<span class="armillary__ticks"></span>%s'
            '<canvas class="constellation" data-constellation></canvas>'
            '<span class="armillary__core"><span class="seal seal--lg"><span>星</span><span>槎</span></span></span>'
            '<span class="orbit orbit--a"></span><span class="orbit orbit--b"></span>'
            '<span class="orbit orbit--c"></span></div>'
            '<span class="float-tag float-tag--a">上下文工程</span>'
            '<span class="float-tag float-tag--b">Agent 编排</span>'
            '<span class="float-tag float-tag--c">检索与评测</span>'
            '<span class="hero__note">此间 · 一盏灯 · 一张纸</span></div></div>'
            '<div class="hero__scroll"><span></span>向下卷</div></section>'
            '<div class="marquee" aria-hidden="true"><div class="marquee__track">%s</div></div>'
            % (latest["url"], ICONS["arrow"], stat_html, branches, marquee))

    quote = ('<section class="quote-band" aria-label="学习箴言"><div class="quote-band__inner">'
             '<span class="quote-band__mark" aria-hidden="true">「</span>'
             '<blockquote>纸上得来终觉浅<br />绝知此事要躬行</blockquote>'
             '<p class="quote-band__note">陆游《冬夜读书示子聿》<br />我的方法论只有一条：先做出来，再说明白。</p>'
             '<span class="quote-band__seal seal" aria-hidden="true"><span>躬</span><span>行</span></span>'
             '</div></section>')

    about = ('<section class="about-strip" aria-labelledby="about-head"><div class="about-strip__seal seal seal--lg" aria-hidden="true"><span>洛</span><span>轩</span></div>'
             '<div class="about-strip__body"><p class="section-head__en">ABOUT LUOXUAN</p>'
             '<h2 id="about-head">一个把 AI 当作手艺来学的人</h2>'
             '<p>不是科班出身，也没有耀眼的头衔。只是愿意把每天学到的一点东西，写成别人能看懂的样子。相信长期主义，相信「教会别人」是最好的学习。</p>'
             '<div class="about-strip__principles"><span>不做知识的搬运工</span><span>不写自己没做过的事</span><span>不暴露真实身份</span></div></div>'
             '<a class="text-link" href="about.html">读关于页 %s</a></section>' % ICONS["arrow"])

    body = (hero + featured_section(site, root) + timeline_section(site, root)
            + category_section(site, root) + projects_section(site, root) + quote + about)
    return layout(site, "home", site["title"], site["description"], body, 0, "page-home")


def archive_page(site):
    root = ""
    cats = site["categories"]
    chips = ('<button class="chip is-active" type="button" data-filter="all">全部 <span>%d</span></button>'
             % len(site["articles"]))
    chips += "".join('<button class="chip" type="button" data-filter="%s">%s <span>%d</span></button>'
                     % (c["id"], esc(c["zh"]), sum(1 for a in site["articles"] if a["category"] == c["id"]))
                     for c in cats)
    cards = "".join(article_card(a, root, i) for i, a in enumerate(site["articles"]))
    tags = "".join('<button class="tag-chip" type="button" data-tag="%s">%s <span>%d</span></button>'
                   % (esc(tag), esc(tag), count) for tag, count in site["tags"].most_common())
    body = ('<section class="page-hero"><div class="page-hero__inner">'
            '<p class="eyebrow"><i></i>ARCHIVE · 知识库</p>'
            '<h1>把学过的东西，<br /><em>放在能被找到的地方。</em></h1>'
            '<p class="page-hero__desc">%d 篇手记，%s 字。按专题筛选，或直接搜索标题、摘要与标签。</p>'
            '<div class="page-hero__stats"><span>%d 篇</span><span>%d 个专题</span><span>%d 个标签</span><span>%s 字</span></div>'
            '</div></section>'
            '<section class="archive"><div class="archive__bar">'
            '<label class="search-box"><span class="sr-only">搜索手记</span>%s'
            '<input type="search" placeholder="搜索标题、摘要、标签…" data-search autocomplete="off" />'
            '<kbd>/</kbd></label>'
            '<div class="chips" role="group" aria-label="按专题筛选">%s</div></div>'
            '<div class="archive__meta"><span data-count>%d 篇</span><span data-query-note></span></div>'
            '<div class="archive__list" data-archive>%s</div>'
            '<p class="archive__empty" data-empty hidden>没有找到相符的手记。换个词，或<a href="archive.html">清除筛选</a>。</p>'
            '<div class="archive__tags"><h2>标签索引</h2><div class="tag-cloud">%s</div></div>'
            '</section>'
            % (len(site["articles"]), fmt_num(site["total_chars"]), len(site["articles"]), len(cats),
               len(site["tags"]), fmt_num(site["total_chars"]), ICONS["search"], chips,
               len(site["articles"]), cards, tags))
    return layout(site, "archive", "知识库 · " + site["shortTitle"], "按专题、标签与关键词检索洛轩的全部 AI 学习手记。", body, 0, "page-archive")


def article_page(site, article):
    root = "../"
    toc = ""
    if article["headings"]:
        items = []
        for level, text, hid in article["headings"]:
            items.append('<li class="toc__item toc__item--h%d"><a href="#%s">%s</a></li>'
                         % (level, hid, esc(text)))
        toc = ('<aside class="toc" data-toc><p class="toc__title">目录</p><ol>%s</ol>'
               '<a class="toc__top" href="#main">回到卷首 ↑</a></aside>' % "".join(items))
    tags = "".join('<a class="tag" href="%sarchive.html?tag=%s">%s</a>' % (root, esc(t), esc(t))
                   for t in article.get("tags", []))
    cat = article["cat"]
    related = [a for a in site["articles"] if a["slug"] != article["slug"] and
               (a["category"] == article["category"] or set(a.get("tags", [])) & set(article.get("tags", [])))][:3]
    related_html = "".join('<a class="related__item" href="%s%s"><span>%s</span><h3>%s</h3><em>%s</em></a>'
                           % (root, a["url"], esc(a["cat"].get("zh", "")), esc(a["title"]), article_meta(a, root))
                           for a in related)
    prev_html = ""
    if article["prev"]:
        prev_html = ('<a class="post-nav__item post-nav__item--prev" href="%s%s"><span>下一篇</span>'
                     '<h3>%s</h3></a>' % (root, article["prev"]["url"], esc(article["prev"]["title"])))
    next_html = ""
    if article["next"]:
        next_html = ('<a class="post-nav__item post-nav__item--next" href="%s%s"><span>上一篇</span>'
                     '<h3>%s</h3></a>' % (root, article["next"]["url"], esc(article["next"]["title"])))
    d = article["date_obj"]
    jsonld = json.dumps({
        "@context": "https://schema.org", "@type": "BlogPosting",
        "headline": article["title"], "description": article["summary"],
        "datePublished": article["date"], "dateModified": article["date"],
        "author": {"@type": "Person", "name": "洛轩"},
        "inLanguage": "zh-CN", "wordCount": article["chars"],
        "articleSection": cat.get("zh", ""),
        "keywords": article.get("tags", []),
    }, ensure_ascii=False)
    body = ('<div class="reading-progress" data-progress></div>'
            '<article class="article-main">'
            '<header class="article-head"><div class="article-head__inner">'
            '<nav class="crumbs" aria-label="面包屑"><a href="%sindex.html">首页</a><span>/</span>'
            '<a href="%sarchive.html">知识库</a><span>/</span><button class="crumb-cat" data-filter-link="%s">%s</button></nav>'
            '<h1>%s</h1><p class="article-dek">%s</p>'
            '<div class="article-meta"><span>%s</span><span>%s</span><span>约 %d 分钟</span><span>%s 字</span></div>'
            '<div class="tag-row">%s</div></div></header>'
            '<div class="article-grid"><div class="article-aside">%s</div>'
            '<div class="prose" data-prose>%s</div>'
            '<div class="article-side"><button class="side-action" type="button" data-copy-link>%s<span>复制链接</span></button>'
            '<span class="article-side__vertical">%s</span></div></div>'
            '<div class="article-end"><span class="seal seal--sm" aria-hidden="true"><span>洛</span><span>轩</span></span>'
            '<p>写于 %s · %s</p><p class="article-end__line">若这篇文字帮你少走了一步弯路，它就没有白写。</p></div>'
            '<section class="related"><div class="related__head"><h2>接着读</h2><a href="%sarchive.html">全部手记 →</a></div>'
            '<div class="related__list">%s</div></section>'
            '<nav class="post-nav" aria-label="上一篇与下一篇">%s%s</nav>'
            '</article>'
            '<script type="application/ld+json">%s</script>'
            % (root, root, cat.get("id", ""), esc(cat.get("zh", "")), esc(article["title"]),
               esc(article["summary"]), d.strftime("%Y.%m.%d"),
               esc(cn_year(d.year) + " · " + SEASONS[d.month]), article["minutes"],
               fmt_num(article["chars"]), tags, toc, article["content"],
               ICONS["share"], esc(article.get("vertical", "读 · 思 · 写")),
               d.strftime("%Y 年 %m 月 %d 日"), esc(SEASONS[d.month]),
               root, related_html, prev_html, next_html, jsonld))
    body_class = "page-article theme-article"
    return layout(site, "article", article["title"] + " · " + site["shortTitle"], article["summary"], body, 1, body_class)


def projects_page(site):
    root = ""
    sections = []
    for idx, p in enumerate(site["projects"]):
        points = "".join("<li>%s</li>" % esc(pt) for pt in p["points"])
        link = ('<a class="text-link" href="%s%s">读相关手记 %s</a>' % (root, p["article"], ICONS["arrow"])) if p.get("article") else ""
        sections.append('<article class="project" id="%s"><div class="project__marks"><span class="project__no">%02d</span>'
                        '<span class="project__glyph" aria-hidden="true">%s</span></div>'
                        '<div class="project__main"><div class="project__head"><h2>%s</h2><span class="project__status">%s</span></div>'
                        '<p class="project__sub">%s · %s</p><p class="project__summary">%s</p><ul>%s</ul>'
                        '<div class="project__foot"><span class="project__stack">%s</span>%s</div></div></article>'
                        % (p["id"], idx + 1, esc(p["glyph"]), esc(p["name"]), esc(p["status"]),
                           esc(p["subtitle"]), esc(p["year"]), esc(p["summary"]), points,
                           " / ".join(esc(s) for s in p["stack"]), link))
    body = ('<section class="page-hero page-hero--compact"><div class="page-hero__inner">'
            '<p class="eyebrow"><i></i>THINGS BUILT · 造物</p>'
            '<h1>做过的东西，<br /><em>比读过的书更诚实。</em></h1>'
            '<p class="page-hero__desc">五个亲手搭起来的小项目。每一个都附上当时的判断、踩过的坑，以及今天会怎么重做。</p>'
            '</div></section><section class="projects-page">%s</section>' % "".join(sections))
    return layout(site, "projects", "造物 · " + site["shortTitle"], "洛轩做过的 AI 项目：个人知识站、本地 RAG、多 Agent 工作流与评测看板。", body, 0, "page-projects")


def timeline_page(site):
    root = ""
    groups = OrderedDict()
    for item in site["timeline"]:
        groups.setdefault(item["year"], []).append(item)
    blocks = []
    for year, items in groups.items():
        rows = "".join('<div class="tl-full__row reveal"><span class="tl-full__period">%s</span>'
                       '<span class="tl-full__dot"></span><div class="tl-full__body"><h3>%s</h3><p>%s</p>'
                       '<span class="tl-full__tag">%s</span></div></div>'
                       % (esc(it["period"]), esc(it["title"]), esc(it["desc"]), esc(it["tag"]))
                       for it in items)
        blocks.append('<section class="tl-year reveal"><div class="tl-year__mark"><span>%s</span><em>%s</em></div>'
                      '<div class="tl-year__rows">%s</div></section>'
                      % (esc(year), esc(cn_year(int(year))), rows))
    body = ('<section class="page-hero page-hero--compact"><div class="page-hero__inner">'
            '<p class="eyebrow"><i></i>THE JOURNEY · 行旅</p>'
            '<h1>一条不那么直的<br /><em>学习路线。</em></h1>'
            '<p class="page-hero__desc">从第一次让模型帮忙写脚本，到今天把它当作工作台。记录每一段弯路，是因为弯路本身也是知识。</p>'
            '</div></section><section class="timeline-full">%s</section>' % "".join(blocks))
    return layout(site, "timeline", "行旅 · " + site["shortTitle"], "洛轩从 2023 年开始学习 AI 的完整时间线。", body, 0, "page-timeline")


def now_page(site):
    root = ""
    blocks = []
    for block in site["now"]:
        items = "".join("<li>%s</li>" % esc(it) for it in block["items"])
        blocks.append('<section class="now-block reveal"><div class="now-block__head"><span>%s</span><h2>%s</h2></div>'
                      '<ul>%s</ul></section>' % (esc(block["no"]), esc(block["title"]), items))
    body = ('<section class="page-hero page-hero--compact"><div class="page-hero__inner">'
            '<p class="eyebrow"><i></i>NOW · 此刻</p>'
            '<h1>此刻正在<br /><em>做的事。</em></h1>'
            '<p class="page-hero__desc">最后更新于 %s。这一页不是简历，只是一张摊开的工作台。</p>'
            '</div></section><section class="now-grid">%s</section>'
            '<section class="now-note"><p>「此刻」页的灵感来自 Derek Sivers 的 /now 运动：与其展示一份静态的履历，不如告诉别人你现在把时间花在哪里。</p></section>'
            % (esc(site["nowUpdated"]), "".join(blocks)))
    return layout(site, "now", "此刻 · " + site["shortTitle"], "洛轩此刻正在学习、构建与思考的事情。", body, 0, "page-now")


def about_page(site):
    root = ""
    principles = "".join('<div class="principle reveal"><span>%s</span><h3>%s</h3><p>%s</p></div>'
                         % (esc(no), esc(title), esc(text)) for no, title, text in site["principles"])
    tools = "".join('<span class="tool">%s</span>' % esc(t) for t in site["tools"])
    credits = "".join('<li><strong>%s</strong> — %s</li>' % (esc(c["name"]), esc(c["note"])) for c in site["credits"])
    body = ('<section class="page-hero page-hero--about"><div class="page-hero__inner">'
            '<p class="eyebrow"><i></i>ABOUT · 关于</p>'
            '<div class="about-hero"><div><h1>洛轩，<br /><em>一个在天河行舟的人。</em></h1>'
            '<p class="page-hero__desc">这个名字是给自己取的号，取自「洛水之畔，轩窗之下」。不问来处，只谈所学。</p></div>'
            '<span class="seal seal--xl" aria-hidden="true"><span>洛</span><span>轩</span></span></div></div></section>'
            '<article class="about-body prose">'
            '<h2>为什么写这个站</h2>'
            '<p>学 AI 的这几年，我收藏过上千篇文章，买过七八门课，也做过不少半途而废的项目。真正让我进步的，不是「看过」，而是「写下来」和「做出来」。这个站是我的公开笔记本：把弄懂的东西讲清楚，把没弄懂的困惑留在明面上，等未来的自己回来补。</p>'
            '<p>如果它恰好能帮到另一个正在自学的人，那就更好了。我们都站在别人的肩膀上，所以也该让别人踩一踩自己的。</p>'
            '<h2>三条写作原则</h2><div class="principles">%s</div>'
            '<h2>我怎样学习</h2>'
            '<p>我的方法很笨：先做一个最小的东西，让它在真实场景里跑起来；再把失败的原因拆开，逐条查资料；最后用自己的话重写一遍。写不出来，说明还没懂。这套循环很慢，但每一步都算数。</p>'
            '<blockquote><p>「学而不思则罔，思而不学则殆。」读和做，缺一不可；写，是把两者缝起来的那根线。</p></blockquote>'
            '<h2>常用工具</h2><p class="tool-row">%s</p>'
            '<p>工具会换，方法会变，但「把问题弄清楚」这件事不会过时。这里不推荐任何需要付费推广的产品，也不接软文。</p>'
            '<h2>关于隐私</h2>'
            '<p>「洛轩」是一个写作身份，不是我的真实姓名。本站不展示真实照片、住址、雇主或任何可定位到具体个人的信息；不收集访客数据，不接入第三方统计与广告脚本。若你在别处看到以「洛轩」名义索取个人信息，那不是我。</p>'
            '<h2>致谢与灵感</h2>'
            '<p>站点的信息架构与写作方式，受过许多前辈的影响。风格是学来的，文字是自己的：</p>'
            '<ul class="credits">%s</ul>'
            '<p>如果你也想做一个自己的知识站，别等「准备好」。先写下第一篇，哪怕只有三百字。</p>'
            '</article>' % (principles, tools, credits))
    return layout(site, "about", "关于 · " + site["shortTitle"], "关于洛轩：一个自学 AI 的人，以及这个知识站的写作原则与隐私声明。", body, 0, "page-about")


def tags_page(site):
    root = ""
    cards = "".join('<a class="tag-card" href="archive.html?tag=%s"><span>#</span><h2>%s</h2><em>%d 篇</em></a>'
                    % (esc(tag), esc(tag), count) for tag, count in site["tags"].most_common())
    body = ('<section class="page-hero page-hero--compact"><div class="page-hero__inner">'
            '<p class="eyebrow"><i></i>TAGS · 标签</p><h1>按标签，<br /><em>找到同类。</em></h1>'
            '<p class="page-hero__desc">%d 个标签，像抽屉上的签条。抽开哪一格，读到哪一格。</p></div></section>'
            '<section class="tags-page">%s</section>' % (len(site["tags"]), cards))
    return layout(site, "tags", "标签 · " + site["shortTitle"], "洛轩知识站的全部标签索引。", body, 0, "page-tags")


def notfound_page(site):
    body = ('<section class="notfound"><p class="notfound__code">四〇四</p>'
            '<h1>这一页，随星槎漂走了。</h1>'
            '<p>你找的内容不在这里。也许是链接旧了，也许是我还没写。</p>'
            '<div class="notfound__actions"><a class="btn btn--solid" href="index.html">回到首页</a>'
            '<a class="btn btn--ghost" href="archive.html">去知识库找找</a></div>'
            '<span class="notfound__seal seal seal--lg" aria-hidden="true"><span>迷</span><span>途</span></span></section>')
    return layout(site, "404", "迷途 · " + site["shortTitle"], "页面不存在。", body, 0, "page-404")


# ---------------------------------------------------------------- outputs

def write_page(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def build():
    site = load_site()
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)

    write_page(DIST / "index.html", home_page(site))
    write_page(DIST / "archive.html", archive_page(site))
    write_page(DIST / "projects.html", projects_page(site))
    write_page(DIST / "timeline.html", timeline_page(site))
    write_page(DIST / "now.html", now_page(site))
    write_page(DIST / "about.html", about_page(site))
    write_page(DIST / "tags.html", tags_page(site))
    write_page(DIST / "404.html", notfound_page(site))
    for article in site["articles"]:
        write_page(DIST / article["url"], article_page(site, article))

    assets_src = SRC / "assets"
    assets_dst = DIST / "assets"
    if assets_src.exists():
        shutil.copytree(assets_src, assets_dst)

    base = site["baseUrl"].rstrip("/")
    entries = []
    for article in site["articles"]:
        entries.append('<url><loc>%s/%s</loc><lastmod>%s</lastmod><changefreq>monthly</changefreq>'
                       '<priority>0.8</priority></url>' % (base, article["url"], article["date"]))
    for page in ["", "archive.html", "projects.html", "timeline.html", "now.html", "about.html", "tags.html"]:
        entries.append('<url><loc>%s/%s</loc><changefreq>weekly</changefreq><priority>%s</priority></url>'
                       % (base, page, "1.0" if page == "" else "0.6"))
    sitemap = ('<?xml version="1.0" encoding="UTF-8"?>'
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">%s</urlset>' % "".join(entries))
    write_page(DIST / "sitemap.xml", sitemap)
    write_page(DIST / "robots.txt", "User-agent: *\nAllow: /\nSitemap: %s/sitemap.xml\n" % base)

    items = []
    for article in site["articles"][:20]:
        d = article["date_obj"]
        pub = d.strftime("%a, %d %b %Y 00:00:00 +0800")
        items.append('<item><title>%s</title><link>%s/%s</link><guid>%s/%s</guid>'
                     '<pubDate>%s</pubDate><category>%s</category><description>%s</description></item>'
                     % (esc(article["title"]), base, article["url"], base, article["url"], pub,
                        esc(article["cat"].get("zh", "")), esc(article["summary"])))
    rss = ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
           '<title>%s</title><link>%s/</link><description>%s</description><language>zh-CN</language>'
           '<lastBuildDate>%s</lastBuildDate>%s</channel></rss>'
           % (esc(site["title"]), base, esc(site["description"]),
              datetime.now().strftime("%a, %d %b %Y %H:%M:%S +0800"), "".join(items)))
    write_page(DIST / "feed.xml", rss)

    print("built %d articles, %s chars -> %s" % (len(site["articles"]), fmt_num(site["total_chars"]), DIST))
    print("categories:", ", ".join("%s(%d)" % (c["zh"], sum(1 for a in site["articles"] if a["category"] == c["id"]))
                                   for c in site["categories"]))


if __name__ == "__main__":
    build()
    if "--serve" in sys.argv:
        import http.server
        import socketserver
        import os
        os.chdir(DIST)
        handler = http.server.SimpleHTTPRequestHandler
        with socketserver.TCPServer(("127.0.0.1", 8899), handler) as httpd:
            print("serving at http://127.0.0.1:8899")
            httpd.serve_forever()
