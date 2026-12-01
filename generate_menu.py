#!/usr/bin/env python3
import json, os, re, urllib.request
from collections import OrderedDict

IPTV = "https://raw.githubusercontent.com/iptv-org/iptv/master/streams"
LOGO = "https://raw.githubusercontent.com/benzac-de/msx/master/images/tv.png"

SOURCES = [
    ("msx/channels.m3u", "Ўзбек ТВ", None),
    (f"{IPTV}/uz.m3u", "Ўзбек ТВ", None),
    (f"{IPTV}/kg.m3u", "Ўзбек ТВ", None),
    (f"{IPTV}/ru.m3u", "Рус ТВ", 180),
    (f"{IPTV}/ua.m3u", "Украина ТВ", 150),
]

HIDE = (
    "euronews", "al jazeera", "dw ", "bbc", "wildearth",
    "tastemade", "b4u", "cgtn", "cctv", "arte", "nhk",
    "xxx", "porn", "18+", "[geo-blocked]", "[not 24/7]"
)


def get_text(url):
    if not url.startswith("http"):
        return open(url, encoding="utf-8", errors="ignore").read() if os.path.exists(url) else ""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")


def main():
    folders = OrderedDict([("Ўзбек ТВ", []), ("Рус ТВ", []), ("Украина ТВ", []), ("Спорт", [])])
    seen = set()

    for url, group, limit in SOURCES:
        name, img, count = None, LOGO, 0
        try:
            text = get_text(url)
        except Exception:
            continue
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("#EXTINF"):
                name = line.rsplit(",", 1)[-1].strip()
                m = re.search(r'tvg-logo="([^"]+)"', line)
                img = m.group(1) if m and m.group(1).startswith("http") else LOGO
            elif line and not line.startswith("#") and name:
                if line not in seen and not any(h in name.lower() for h in HIDE):
                    seen.add(line)
                    prefix = "video:" if (".m3u8" in line or ".ts" in line) else "link:"
                    target = "Спорт" if "setanta" in name.lower() else group
                    folders[target].append({
                        "title": name,
                        "image": img,
                        "imageFiller": "fit",
                        "action": f"{prefix}{line}"
                    })
                    count += 1
                    if limit and count >= limit:
                        break
                name = None

    menu = []
    for title, items in folders.items():
        if items:
            menu.append({
                "type": "button",
                "icon": "folder",
                "label": f"{title} ({len(items)})",
                "data": {
                    "type": "pages",
                    "headline": title,
                    "template": {"type": "separate", "layout": "0,0,3,2", "color": "msx-glass"},
                    "items": items
                }
            })

    os.makedirs("msx", exist_ok=True)
    with open("msx/menu.json", "w", encoding="utf-8") as f:
        json.dump({"type": "menu", "headline": "DIYORBEK TV", "menu": menu}, f, ensure_ascii=False, indent=2)
    print("Тайёр! Жами каналлар:", len(seen))


if __name__ == "__main__":
    main()
