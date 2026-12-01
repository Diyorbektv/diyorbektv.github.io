#!/usr/bin/env python3
import json, os, urllib.request
from collections import OrderedDict

IPTV = "https://raw.githubusercontent." + "com/iptv-org/iptv/master/streams"
API = "https://api.github." + "com/repos/iptv-org/iptv/contents/streams"
ROOT = "https://diyorbektv.github." + "io"
SITE = ROOT + "/msx"


def find_img(names, default):
    for n in names:
        if os.path.exists(n):
            return ROOT + "/" + n + "?v=3"
    return default


BG = find_img(["msx/bg.png", "msx/bg.jpg", "bg.png", "bg.jpg"], SITE + "/bg.png")
LOGO = find_img(["msx/logo.png", "msx/logo.jpg", "logo.png", "logo.jpg"], None)

SOURCES = [
    ("msx/channels.m3u", "Ўзбек ТВ", None),
    (IPTV + "/uz.m3u", "Ўзбек ТВ", None),
    (IPTV + "/kg.m3u", "Ўзбек ТВ", None),
    (IPTV + "/ru.m3u", "Рус ТВ", 180),
    (IPTV + "/ua.m3u", "Украина ТВ", 150),
    (IPTV + "/uk.m3u", "Янгиликлар", 60),
    (IPTV + "/us.m3u", "Янгиликлар", 60),
]

SPORT = (
    "setanta", "сетанта", "sport", "спорт", "futbol", "футбол",
    "match", "матч", "eurosport", "евроспорт", "bein", "sky sports",
    "tnt sports", "bt sport", "espn", "dazn", "khl", "кхл", "ufc",
    "viasat sport", "старт", "arena", "арена", "премьер", "боец"
)
NEWS = ("news", "euronews", "jazeera", "bbc", "cnn", "dw ", "24", "рбк", "вести", "мир 24")
HIDE = ("wildearth", "tastemade", "b4u", "cgtn", "cctv", "arte", "nhk", "xxx", "porn", "18+", "[geo-blocked]", "[not 24/7]")


def get_txt(url):
    if not url.startswith("http"):
        return open(url, encoding="utf-8", errors="ignore").read() if os.path.exists(url) else ""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")


def big(t):
    return "{col:msx-white}{txt:msx-large:" + t.replace("{", "(").replace("}", ")") + "}"


def action(u):
    l = u.lower()
    if ".m3u8" in l or any(e in l for e in (".mp4", ".mkv", ".webm")):
        return "video:" + u
    if ".ts" in l:
        return "video:plugin:hlsjs:" + u
    if ".mpd" in l:
        return "video:plugin:dashjs:" + u
    return "link:" + u


def extra_urls():
    try:
        data = json.loads(get_txt(API))
        known = {s[0] for s in SOURCES}
        return [(f["download_url"], "Спорт", None) for f in data if f.get("name", "").endswith(".m3u") and f.get("download_url") not in known]
    except Exception:
        return []


def page(title, items):
    return {
        "type": "pages",
        "headline": big(title),
        "template": {"type": "control", "layout": "0,0,6,2", "color": "msx-glass", "alignment": "center"},
        "items": items
    }


def main():
    folders = OrderedDict([("Ўзбек ТВ", []), ("Рус ТВ", []), ("Украина ТВ", []), ("Спорт", []), ("Янгиликлар", [])])
    seen = set()

    for url, grp, lim in SOURCES + extra_urls():
        name, cnt = None, 0
        try:
            lines = get_txt(url).splitlines()
        except Exception:
            continue
        for line in lines:
            line = line.strip()
            if line.startswith("#EXTINF"):
                name = line.rsplit(",", 1)[-1].strip()
            elif line and not line.startswith("#") and name:
                low = name.lower()
                if line not in seen and not any(h in low for h in HIDE):
                    tgt = "Спорт" if any(s in low for s in SPORT) else ("Янгиликлар" if any(n in low for n in NEWS) else grp)
                    if grp in ("Спорт", "Янгиликлар") and tgt != grp:
                        name = None
                        continue
                    seen.add(line)
                    folders[tgt].append({"title": big(name), "action": action(line)})
                    cnt += 1
                    if lim and cnt >= lim:
                        break
                name = None

    menu = [{"type": "button", "icon": "search", "label": big("Қидирув"), "data": "search:" + SITE + "/menu.json"}]
    for t, it in folders.items():
        if it:
            menu.append({"type": "button", "icon": "folder", "label": big(f"{t} ({len(it)})"), "data": page(t, it)})

    yt = [
        {"title": big("YouTube TV"), "action": "link:https://www.youtube." + "com/tv"},
        {"title": big("YouTube (Очиқ)"), "action": "link:https://www.youtube." + "com"}
    ]
    menu.append({"type": "button", "icon": "smart-display", "label": big("YouTube"), "data": page("YouTube", yt)})

    res = {"type": "menu", "headline": big("DIYORBEK TV"), "background": BG, "menu": menu}
    if LOGO:
        res["logo"] = LOGO

    os.makedirs("msx", exist_ok=True)
    with open("msx/menu.json", "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print("Тайёр:", len(seen), "| Спорт:", len(folders["Спорт"]))


if __name__ == "__main__":
    main()
