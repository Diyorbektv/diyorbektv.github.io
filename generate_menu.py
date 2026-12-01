#!/usr/bin/env python3
import json, os, urllib.request
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

IPTV = "https://raw.githubusercontent." + "com/iptv-org/iptv/master/streams"
API = "https://api.github." + "com/repos/iptv-org/iptv/contents/streams"
ROOT = "https://diyorbektv.github." + "io"
SITE = ROOT + "/msx"


def img(names, default):
    for n in names:
        if os.path.exists(n):
            return ROOT + "/" + n + "?v=7"
    return default


BG = img(["msx/bg.png", "msx/bg.jpg", "bg.png", "bg.jpg"], SITE + "/bg.png")
LOGO = img(["msx/logo.png", "msx/logo.jpg", "logo.png", "logo.jpg"], None)

RU = (
    "кинохит", "кинопремьера", "киносемья", "киномикс", "кинокомедия",
    "tv1000", "тв1000", "hollywood", "fox", "vip ", "amedia",
    "дом кино", "мосфильм", "русский роман", "discovery", "nat geo",
    "national geographic", "моя планета", "наука", "galaxy", "приключения",
    "travel", "охота", "нст", "киноужас", "шокирующее", "россия 24", "рбк", "известия", "мир 24"
)
FOOT = ("setanta", "сетанта", "futbol", "футбол", "football", "sport tv", "матч", "match", "real madrid", "laliga", "uefa", "fifa")
HIDE = ("xxx", "porn", "18+", "[geo-blocked]", "[not 24/7]")


def get_txt(u):
    if not u.startswith("http"):
        return open(u, encoding="utf-8", errors="ignore").read() if os.path.exists(u) else ""
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")


def alive(it):
    u = it["action"].split(":", 1)[-1].replace("plugin:hlsjs:", "").replace("plugin:dashjs:", "")
    try:
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as r:
            return it if r.status < 400 else None
    except Exception:
        return None


def clean_list(items):
    if not items:
        return []
    with ThreadPoolExecutor(max_workers=25) as ex:
        ok = [x for x in ex.map(alive, items) if x]
    return ok if len(ok) >= 3 else items


def big(t):
    return "{col:msx-white}{txt:msx-large:" + t.replace("{", "(").replace("}", ")") + "}"


def act(u):
    l = u.lower()
    if ".m3u8" in l or any(e in l for e in (".mp4", ".mkv", ".webm")):
        return "video:" + u
    if ".ts" in l:
        return "video:plugin:hlsjs:" + u
    if ".mpd" in l:
        return "video:plugin:dashjs:" + u
    return "link:" + u


def urls():
    base = [IPTV + "/int.m3u", IPTV + "/ua.m3u", IPTV + "/kz.m3u", IPTV + "/by.m3u", IPTV + "/ge.m3u", IPTV + "/md.m3u"]
    try:
        data = json.loads(get_txt(API))
        return base + [f["download_url"] for f in data if f.get("name", "").endswith(".m3u") and f.get("download_url") not in base]
    except Exception:
        return base


def page(t, it):
    return {"type": "pages", "headline": big(t), "template": {"type": "control", "layout": "0,0,12,1", "color": "msx-glass"}, "items": it}


def main():
    uz, ru, ua, st, ft, seen = [], [], [], [], [], set()

    def parse(u):
        n = None
        try:
            lines = get_txt(u).splitlines()
        except Exception:
            return
        for s in lines:
            s = s.strip()
            if s.startswith("#EXTINF"):
                n = s.rsplit(",", 1)[-1].strip()
            elif s and not s.startswith("#") and n:
                yield n, s
                n = None

    for u in ["msx/channels.m3u", IPTV + "/uz.m3u", IPTV + "/kg.m3u"]:
        for n, l in parse(u):
            if l not in seen and not any(h in n.lower() for h in HIDE):
                seen.add(l)
                uz.append({"title": big(n), "action": act(l)})

    for n, l in parse(IPTV + "/ru.m3u"):
        low = n.lower()
        if l not in seen and not any(h in low for h in HIDE) and any(k in low for k in RU):
            seen.add(l)
            ru.append({"title": big(n), "action": act(l)})

    for u in urls():
        for n, l in parse(u):
            low = n.lower()
            if l not in seen and not any(h in low for h in HIDE):
                if "setanta" in low or "сетанта" in low:
                    seen.add(l)
                    it = {"title": big(n), "action": act(l)}
                    st.append(it)
                    ua.append(it)
                elif any(f in low for f in FOOT) and len(ft) < 100:
                    seen.add(l)
                    ft.append({"title": big(n), "action": act(l)})

    yt_u = "https://www.youtube." + "com/results?search_query="
    yt = [
        {"title": big("Қисқа шарҳлар (Highlights)"), "action": "link:" + yt_u + "football+highlights+today"},
        {"title": big("Ёзиб олинган ўйинлар (Full Match)"), "action": "link:" + yt_u + "full+football+match+replay"},
        {"title": big("Setanta Sports Шарҳлар"), "action": "link:" + yt_u + "setanta+sports+highlights"},
        {"title": big("Sport TV / Futbol TV Шарҳлар"), "action": "link:" + yt_u + "futbol+sharhlari+uzbek"}
    ]

    folders = OrderedDict([
        ("Ўзбек ТВ", clean_list(uz)),
        ("Рус ТВ", clean_list(ru)[:50]),
        ("Украина ТВ", clean_list(ua)),
        ("Спорт", clean_list(st + ft)[:50]),
        ("YouTube", yt),
    ])

    menu = [{"type": "button", "icon": "folder", "label": big(f"{t} ({len(i)})"), "data": page(t, i)} for t, i in folders.items() if i]
    res = {"type": "menu", "headline": big("DIYORBEK TV"), "background": BG, "menu": menu}
    if LOGO:
        res["logo"] = LOGO

    os.makedirs("msx", exist_ok=True)
    with open("msx/menu.json", "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print("Тайёр:", len(seen))


if __name__ == "__main__":
    main()
    folders = OrderedDict([
        ("Ўзбек ТВ", clean_list(uz)),
        ("Рус ТВ", clean_list(ru)[:50]),
        ("Украина ТВ", clean_list(ua)),
        ("Спорт", clean_list(st + ft)[:50]),
        ("YouTube", yt),
    ])

    menu = [{"type": "button", "icon": "folder", "label": big(f"{t} ({len(i)})"), "data": page(t, i)} for t, i in folders.items() if i]
    res = {"type": "menu", "headline": big("DIYORBEK TV"), "background": BG, "menu": menu}
    if LOGO:
        res["logo"] = LOGO

    os.makedirs("msx", exist_ok=True)
    with open("msx/menu.json", "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print("Тайёр:", len(seen))


if __name__ == "__main__":
    main()
    folders = OrderedDict([
        ("Ўзбек ТВ", clean_list(uz)),
        ("Рус ТВ", clean_list(ru)[:50]),
        ("Украина ТВ", clean_list(ua)),
        ("Спорт", clean_list(st + ft)[:50]),
        ("YouTube", yt),
    ])

    menu = [{"type": "button", "icon": "folder", "label": big(f"{t} ({len(i)})"), "data": page(t, i)} for t, i in folders.items() if i]
    res = {"type": "menu", "headline": big("DIYORBEK TV"), "background": BG, "menu": menu}
    if LOGO:
        res["logo"] = LOGO

    os.makedirs("msx", exist_ok=True)
    with open("msx/menu.json", "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print("Тайёр:", len(seen))


if __name__ == "__main__":
    main()
