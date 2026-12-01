#!/usr/bin/env python3
import json, os, urllib.request
from collections import OrderedDict

IPTV = "https://raw.githubusercontent." + "com/iptv-org/iptv/master/streams"
SITE = "https://diyorbektv.github." + "io/msx"
BG = SITE + "/bg.png"

SOURCES = [
    ("msx/channels.m3u", "Ўзбек ТВ", None),
    (f"{IPTV}/uz.m3u", "Ўзбек ТВ", None),
    (f"{IPTV}/kg.m3u", "Ўзбек ТВ", None),
    (f"{IPTV}/ru.m3u", "Рус ТВ", 180),
    (f"{IPTV}/ua.m3u", "Украина ТВ", 150),
    (f"{IPTV}/uk.m3u", "Янгиликлар", 60),
    (f"{IPTV}/us.m3u", "Янгиликлар", 60),
    (f"{IPTV}/kz.m3u", "Спорт", None),
    (f"{IPTV}/ge.m3u", "Спорт", None),
    (f"{IPTV}/md.m3u", "Спорт", None),
]

NEWS_WORDS = ("news", "euronews", "jazeera", "bbc", "cnn", "dw ", "24", "рбк", "вести", "известия", "мир 24")
HIDE = ("wildearth", "tastemade", "b4u", "cgtn", "cctv", "arte", "nhk", "xxx", "porn", "18+", "[geo-blocked]", "[not 24/7]")


def get_text(url):
    if not url.startswith("http"):
        return open(url, encoding="utf-8", errors="ignore").read() if os.path.exists(url) else ""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")


def big_text(text):
    clean = text.replace("{", "(").replace("}", ")")
    return f"{{txt:msx-large:msx-white:{clean}}}"


def main():
    folders = OrderedDict([
        ("Ўзбек ТВ", []),
        ("Рус ТВ", []),
        ("Украина ТВ", []),
        ("Спорт", []),
        ("Янгиликлар", []),
    ])
    seen = set()

    for url, group, limit in SOURCES:
        name, count = None, 0
        for line in get_text(url).splitlines():
            line = line.strip()
            if line.startswith("#EXTINF"):
                name = line.rsplit(",", 1)[-1].strip()
            elif line and not line.startswith("#") and name:
                low = name.lower()
                if line not in seen and not any(h in low for h in HIDE):
                    target = group
                    if "setanta" in low:
                        target = "Спорт"
                    elif group == "Спорт":
                        name = None
                        continue
                    elif any(nw in low for nw in NEWS_WORDS):
                        target = "Янгиликлар"
                    elif group == "Янгиликлар":
                        name = None
                        continue

                    seen.add(line)
                    prefix = "video:" if (".m3u8" in line or ".ts" in line) else "link:"
                    folders[target].append({
                        "title": big_text(name),
                        "action": f"{prefix}{line}"
                    })
                    count += 1
                    if limit and count >= limit:
                        break
                name = None

    menu = [{
        "type": "button",
        "icon": "search",
        "label": big_text("Қидирув"),
        "data": "search:" + SITE + "/menu.json"
    }]

    for title, items in folders.items():
        if items:
            menu.append({
                "type": "button",
                "icon": "folder",
                "label": big_text(f"{title} ({len(items)})"),
                "data": {
                    "type": "pages",
                    "headline": big_text(title),
                    "template": {
                        "type": "control",
                        "layout": "0,0,6,2",
                        "color": "msx-glass",
                        "alignment": "center"
                    },
                    "items": items
                }
            })

    menu.append({
        "type": "button",
        "icon": "smart-display",
        "label": big_text("YouTube"),
        "data": {
            "type": "pages",
            "headline": big_text("YouTube"),
            "template": {
                "type": "control",
                "layout": "0,0,6,2",
                "color": "msx-glass",
                "alignment": "center"
            },
            "items": [
                {"title": big_text("YouTube TV"), "action": "link:https://www.youtube." + "com/tv"},
                {"title": big_text("YouTube (Очиқ)"), "action": "link:https://www.youtube." + "com"}
            ]
        }
    })

    os.makedirs("msx", exist_ok=True)
    with open("msx/menu.json", "w", encoding="utf-8") as f:
        json.dump({
            "type": "menu",
            "headline": big_text("DIYORBEK TV"),
            "background": BG,
            "menu": menu
        }, f, ensure_ascii=False, indent=2)
    print("Тайёр! Жами каналлар:", len(seen))


if __name__ == "__main__":
    main()
