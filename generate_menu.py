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
BAD_URL = ("token=", "wmsauthsign=", "auth=", "session=", "expired=", "cinerama.uz", "ottclub", "edem", "ilook", "shara")


def get_txt(u):
    if not u.startswith("http"):
        return open(u, encoding="utf-8", errors="ignore").read() if os.path.exists(u) else ""
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")


def is_stable_url(u):
    low = u.lower()
    # webOS браузери http:// оқимларни блоклагани учун фақат https:// олинади
    if not low.startswith("https://"):
        return False
    return not any(b in low for b in BAD_URL)


def alive(it):
    u = it["action"].replace("video:plugin:hlsjs:", "").replace("video:plugin:dashjs:", "").replace("video:", "")
    if not is_stable_url(u):
        return None
    try:
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=6) as r:
            if r.status >= 400:
                return None
            body = r.read(2048).decode("utf-8", "ignore")
            if ".m3u8" in u.lower() and "#EXTM3U" not in body:
                return None
            if "subscribe" in body.lower() or "blocked" in body.lower() or "error" in body.lower():
                return None
            return it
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
    if ".mpd" in l:
        return "video:plugin:dashjs:" + u
    # LG / Avalon webOS ички плеери учун тўғридан-тўғри video: энг барқарор ишлайди
    return "video:" + u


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
    my_uz, uz, ru, ua, st, ft, seen = [], [], [], [], [], [], set()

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

    for n, l in parse("msx/channels.m3u"):
        if l not in seen and l.lower().startswith("https://"):
            seen.add(l)
            my_uz.append({"title": big(n), "action": act(l)})

    for u in [IPTV + "/uz.m3u", IPTV + "/kg.m3u"]:
        for n, l in parse(u):
            if l not in seen and is_stable_url(l) and not any(h in n.lower() for h in HIDE):
                seen.add(l)
                uz.append({"title": big(n), "action": act(l)})

    for n, l in parse(IPTV + "/ru.m3u"):
        low = n.lower()
        if l not in seen and is_stable_url(l) and not any(h in low for h in HIDE) and any(k in low for k in RU):
            seen.add(l)
            ru.append({"title": big(n), "action": act(l)})

    for u in urls():
        for n, l in parse(u):
            low = n.lower()
            if l not in seen and is_stable_url(l) and not any(h in low for h in HIDE):
                if "setanta" in low or "сетанта" in low:
                    seen.add(l)
                    it = {"title": big(n), "action": act(l)}
                    st.append(it)
                    ua.append(it)
                elif any(f in low for f in FOOT) and len(ft) < 100:
                    seen.add(l)
                    ft.append({"title": big(n), "action": act(l)})

    folders = OrderedDict([
        ("Ўзбек ТВ", my_uz + clean_list(uz)),
        ("Рус ТВ", clean_list(ru)[:50]),
        ("Украина ТВ", clean_list(ua)),
        ("Спорт", clean_list(st + ft)[:50]),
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
