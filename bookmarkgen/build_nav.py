"""根据 Chrome/Edge 导出的书签 HTML 生成首页导航数据。

用法:
    python bookmarkgen/build_nav.py                      # 自动选用最新的 bookmarks_*.html
    python bookmarkgen/build_nav.py bookmarks_xxx.html   # 指定文件

输出:
    bookmarkgen/nav_data.js   分类与链接数据 (window.NAV_DATA)
    bookmarkgen/nav_icons.js  去重后的内嵌 favicon (window.NAV_ICONS)，页面渲染后再异步加载
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent

# ---------------------------------------------------------------------------
# 分组定义：id, 名称, 描述
# ---------------------------------------------------------------------------
GROUPS = [
    ("home", "常用", "每天都会打开的站点"),
    ("ai", "AI 智能", "对话、创作、智能体与模型"),
    ("dev", "开发者", "代码托管、文档、部署与网络"),
    ("tools", "效率工具", "办公、转换、笔记与传输"),
    ("design", "设计创意", "设计、原型与 3D 模型"),
    ("media", "影音娱乐", "视频、音乐、电视与下载"),
    ("news", "资讯社区", "新闻、社交、论坛与订阅"),
    ("learn", "学习知识", "课程、语言、百科与阅读"),
    ("data", "财经数据", "财经、统计数据与地图"),
    ("life", "生活服务", "出行、求职、政务与考试"),
    ("res", "资源宝库", "各类网络资源"),
]

# 书签文件夹路径 -> (分组 id, 小节名称)。按最长前缀匹配，路径不含「书签栏」。
RULES: dict[tuple[str, ...], tuple[str, str]] = {
    (): ("home", "常用站点"),
    ("SNS",): ("news", "社交媒体"),
    ("TV",): ("media", "视频平台"),
    ("TV", "TV Data"): ("media", "IPTV 与节目单"),
    ("Tools",): ("tools", "实用工具"),
    ("Tools", "dev"): ("dev", "开发平台"),
    ("Tools", "video"): ("media", "视频下载解析"),
    ("Tools", "design"): ("design", "设计工具"),
    ("Tools", "test"): ("life", "考试报名"),
    ("Tools", "test", "TestTools"): ("tools", "实用工具"),
    ("Tools", "audio"): ("media", "音频播客"),
    ("Tools", "trip"): ("life", "旅行出行"),
    ("Tools", "gov"): ("life", "政务办事"),
    ("Tools", "convert"): ("tools", "转换与翻译"),
    ("Tools", "convert", "shorturlLinks"): ("tools", "短链接"),
    ("Tools", "math"): ("tools", "实用工具"),
    ("Tools", "Jobs"): ("life", "求职招聘"),
    ("Tools", "Jobs", "remote"): ("life", "远程工作"),
    ("Tools", "Jobs", "assistant"): ("life", "求职招聘"),
    ("Tools", "finance"): ("data", "财经资讯"),
    ("Tools", "wechat"): ("tools", "办公协作"),
    ("Tools", "公文"): ("tools", "公文写作"),
    ("Tools", "资源"): ("res", "综合资源"),
    ("Tools", "资源", "Network"): ("res", "网络加速"),
    ("Tools", "资源", "账号"): ("res", "账号合租"),
    ("Tools", "资源", "Sender"): ("tools", "文件传输"),
    ("Tools", "资源", "e-Book"): ("learn", "电子书"),
    ("Tools", "资源", "model"): ("design", "3D 模型"),
    ("Tools", "资源", "论坛"): ("news", "论坛社区"),
    ("Tools", "资源", "Video"): ("media", "在线影院"),
    ("Tools", "资源", "archive"): ("learn", "档案存档"),
    ("Tools", "资源", "musicTool"): ("media", "音乐工具"),
    ("Tools", "资源", "RSS"): ("news", "RSS 订阅"),
    ("Tools", "资源", "transefer"): ("life", "海外转运"),
    ("Tools", "资源", "eSIM"): ("life", "eSIM 流量"),
    ("Tools", "资源", "Test"): ("dev", "网络测试"),
    ("Tools", "资源", "freeSource"): ("res", "磁力资源"),
    ("Tools", "News"): ("news", "新闻媒体"),
    ("Tools", "Maps"): ("data", "地图地理"),
    ("Tools", "GPT"): ("ai", "AI 对话"),
    ("Tools", "AI.Chat"): ("ai", "AI 对话"),
    ("Tools", "AI"): ("ai", "AI 工具"),
    ("Tools", "AI", "AI.Agent"): ("ai", "智能体"),
    ("Tools", "AI", "Skills"): ("ai", "Agent Skills"),
    ("Tools", "AI", "huggingface"): ("ai", "模型空间"),
    ("Tools", "AI", "SwanHub"): ("ai", "模型空间"),
    ("Tools", "AI", "API"): ("ai", "API 平台"),
    ("Tools", "资源", "中转站"): ("ai", "API 平台"),
    ("Tools", "AI", "sound"): ("ai", "AI 音乐"),
    ("Tools", "AI", "video"): ("ai", "AI 视频"),
    ("Tools", "AI", "AI.Lab"): ("ai", "AI 实验室"),
    ("Tools", "Service"): ("dev", "云服务与部署"),
    ("Tools", "Service", "Domain"): ("dev", "域名与邮箱"),
    ("Tools", "Service", "Email"): ("dev", "域名与邮箱"),
    ("Tools", "Service", "API"): ("data", "财经资讯"),
    ("Tools", "Service", "Google"): ("tools", "实用工具"),
    ("Tools", "Office"): ("tools", "办公协作"),
    ("Tools", "Office", "Microsoft Office"): ("tools", "Office 部署"),
    ("Tools", "Search"): ("news", "搜索引擎"),
    ("Tools", "Articles"): ("learn", "阅读"),
    ("Tools", "forum"): ("news", "论坛社区"),
    ("Tools", "mind"): ("tools", "笔记与导图"),
    ("Tools", "business"): ("tools", "办公协作"),
    ("doc",): ("news", "RSS 订阅"),
    ("doc", "Developer"): ("dev", "技术文档"),
    ("doc", "Developer", "Java"): ("dev", "Java 学习"),
    ("doc", "文典"): ("learn", "百科辞典"),
    ("doc", "语言"): ("learn", "语言学习"),
    ("doc", "课程类"): ("learn", "在线课程"),
    ("doc", "Style"): ("life", "潮流生活"),
    ("doc", "综合"): ("learn", "阅读"),
    ("doc", "数据"): ("data", "数据统计"),
    ("doc", "belief"): ("learn", "信仰典籍"),
}

ROOT_FOLDERS = {"书签栏", "Bookmarks bar", "Bookmarks Bar", "收藏夹栏", "Favorites bar"}
# 不在首页展示的域名（含子域名）
EXCLUDE_DOMAINS = {"jubt.pw"}
GENERIC_TITLES = {"首页", "主页", "home", "welcome", "登录", "login", "sign in", "dashboard", "index"}
TITLE_SPLIT = re.compile(r"\s+[|\-–—·]\s+|\s*\|\s*|\s*_\s*|\s*——\s*|：\s*|:\s+")


class BookmarkParser(HTMLParser):
    """解析 Netscape 书签格式，产出 (文件夹路径, 链接属性, 标题)。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.path: list[str] = []
        self.pending: str | None = None
        self.capture: str | None = None
        self.buf = ""
        self.attrs: dict[str, str] = {}
        self.links: list[tuple[tuple[str, ...], dict[str, str], str]] = []

    def handle_starttag(self, tag, attrs):
        if tag == "h3":
            self.capture, self.buf = "h3", ""
        elif tag == "a":
            self.capture, self.buf = "a", ""
            self.attrs = {k: v or "" for k, v in attrs}
        elif tag == "dl" and self.pending is not None:
            self.path.append(self.pending)
            self.pending = None

    def handle_endtag(self, tag):
        if tag == "h3":
            self.pending, self.capture = self.buf.strip(), None
        elif tag == "a":
            self.links.append((tuple(self.path), self.attrs, self.buf.strip()))
            self.capture = None
        elif tag == "dl" and self.path:
            self.path.pop()

    def handle_data(self, data):
        if self.capture:
            self.buf += data


def classify(path: tuple[str, ...]) -> tuple[str, str]:
    while path and path[0] in ROOT_FOLDERS:
        path = path[1:]
    for n in range(len(path), -1, -1):
        hit = RULES.get(path[:n])
        if hit:
            return hit
    return ("res", path[-1] if path else "其他")


def short_title(title: str, domain: str) -> str:
    if not title or title.startswith(("http://", "https://")):
        return domain
    for seg in TITLE_SPLIT.split(title):
        seg = seg.strip(" -|")
        if len(seg) >= 2 and seg.lower() not in GENERIC_TITLES:
            return seg
    return title


def build(src: Path) -> None:
    parser = BookmarkParser()
    parser.feed(src.read_text(encoding="utf-8"))

    icons: list[str] = []
    icon_index: dict[str, int] = {}
    seen: set[str] = set()
    sections: dict[str, dict[str, list]] = {gid: {} for gid, _, _ in GROUPS}

    for path, attrs, title in parser.links:
        url = attrs.get("href", "").strip()
        if not url.startswith(("http://", "https://")) or url in seen:
            continue
        seen.add(url)
        domain = (urlparse(url).hostname or "").removeprefix("www.")
        if any(domain == d or domain.endswith("." + d) for d in EXCLUDE_DOMAINS):
            continue
        link = {"t": short_title(title, domain), "u": url, "d": domain}
        if title and title != link["t"]:
            link["f"] = title  # 完整标题，用于提示与搜索
        if attrs.get("add_date", "").isdigit():
            link["a"] = int(attrs["add_date"])
        icon = attrs.get("icon", "")
        if icon.startswith("data:image/"):
            link["i"] = icon_index.setdefault(icon, len(icons))
            if link["i"] == len(icons):
                icons.append(icon)
        gid, section = classify(path)
        sections[gid].setdefault(section, []).append(link)

    groups = []
    order = {}
    for gid_sec in RULES.values():
        order.setdefault(gid_sec, len(order))
    for gid, name, desc in GROUPS:
        items = sorted(sections[gid].items(), key=lambda kv: order.get((gid, kv[0]), len(order)))
        secs = [{"name": s, "links": links} for s, links in items if links]
        if secs:
            groups.append({"id": gid, "name": name, "desc": desc, "sections": secs})

    data = {
        "source": src.name,
        "built": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "groups": groups,
    }
    dump = lambda obj: json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    (HERE / "nav_data.js").write_text(f"window.NAV_DATA={dump(data)};\n", encoding="utf-8")
    (HERE / "nav_icons.js").write_text(f"window.NAV_ICONS={dump(icons)};\n", encoding="utf-8")

    total = sum(len(s["links"]) for g in groups for s in g["sections"])
    print(f"{src.name}: {total} 个链接, {len(groups)} 个分组, "
          f"{sum(len(g['sections']) for g in groups)} 个小节, {len(icons)} 个图标")
    for g in groups:
        print(f"  {g['name']}: " + ", ".join(f"{s['name']}({len(s['links'])})" for s in g["sections"]))


def main() -> None:
    if len(sys.argv) > 1:
        src = Path(sys.argv[1])
        if not src.is_absolute() and not src.exists():
            src = HERE / src
    else:
        def date_key(p: Path):
            nums = re.findall(r"\d+", p.stem)
            return tuple(int(n) for n in nums[:3]) if len(nums) >= 3 else (0,)
        candidates = sorted(HERE.glob("bookmarks_*.html"), key=date_key)
        if not candidates:
            sys.exit("未找到 bookmarks_*.html")
        src = candidates[-1]
    build(src)


if __name__ == "__main__":
    main()
