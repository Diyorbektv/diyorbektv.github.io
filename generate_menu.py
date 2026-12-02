#!/usr/bin/env python3
import json, os, urllib.request
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

IPTV = "https://raw.githubusercontent." + "com/iptv-org/iptv/master/streams"
API = "https://api.github." + "com/repos/iptv-org/iptv/contents/streams"
FREETV = "https://raw.githubusercontent." + "com/Free-TV/IPTV/master/playlists"
UZ_TASIX = "https://raw.githubusercontent." + "com/multizero88/uzpc/refs/heads/main/done.m3u"
ROOT = "https://diyorbektv.github." + "io"
SITE = ROOT + "/msx"


def img(names, default):
    for n in names:
        if os.path.exists(n):
            return ROOT + "/" + n + "?v=7"
    return default


BG = img(["msx/bg.png", "msx/bg.jpg", "bg.png", "bg.jpg"], SITE + "/bg.png")
LOGO = img(["msx/logo.png", "msx/logo.jpg", "logo.png", "logo.jpg"], None)

HIDE = ("xxx", "porn", "18+", "[geo-blocked]", "[not 24/7]")
BAD_URL = ("wmsauthsign=", "expired=", "ottclub", "edem", "ilook", "shara", "pluto.tv", "wurl.tv")

# НСТ, ТВ-3, Перец ва дубляж кино каналлари учун калит сўзлар
KINO_RU_KW = (
    "нст", "настоящее страшное", "тв-3", "тв3", "tv3", "tv-3",
    "перец", "peretz", "че!", "че ", "стс", "тнт4",
    "кинохит", "кинопремьера", "киносемья", "киномикс", "кинокомедия",
    "киноужас", "шокирующее", "tv1000", "тв1000", "hollywood", "fox",
    "amedia", "дом кино", "мосфильм", "русский роман", "кино", "cinema", "фильм"
)


def get_txt(u):
    if not u.startswith("http"):
        return open(u, encoding="utf-8", errors="ignore").read() if os.path.exists(u) else ""
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")


def is_stable_url(u, allow_http=False):
    low = u.lower()
    if any(b in low for b in BAD_URL):
        return False
    if allow_http:
        return low.startswith("http://") or low.startswith("https://")
    if any(t in low for t in ("token=", "auth=", "session=")):
        return False
    return low.startswith("https://")


def alive(it):
    u = it["action"].replace("video:plugin:hlsjs:", "").replace("video:", "")
    try:
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=6) as r:
            if r.status >= 400:
                return None
            body = r.read(2048).decode("utf-8", "ignore")
            if ".m3u8" in u.lower() and "#EXTM3U" not in body:
                return None
            if any(w in body.lower() for w in ("subscribe", "blocked", "error", "forbidden")):
                return None
            return it
    except Exception:
        return None


def clean_list(items):
    if not items:
        return []
    with ThreadPoolExecutor(max_workers=30) as ex:
        ok = [x for x in ex.map(alive, items) if x]
    return ok if len(ok) >= 2 else items


def big(t):
    return "{col:msx-white}{txt:msx-large:" + t.replace("{", "(").replace("}", ")") + "}"


def make_item(title, u):
    return {
        "title": big(title),
        "action": "video:" + u,
        "player": "html5",
        "properties": {
            "video:type": "application/x-mpegURL"
        }
    }


def all_iptv_urls():
    base = [
        IPTV + "/uz.m3u", IPTV + "/kz.m3u", IPTV + "/ua.m3u",
        IPTV + "/ge.m3u", IPTV + "/md.m3u", IPTV + "/ee.m3u",
        IPTV + "/lv.m3u", IPTV + "/lt.m3u", IPTV + "/int.m3u"
    ]
    try:
        data = json.loads(get_txt(API))
        return base + [f["download_url"] for f in data if f.get("name", "").endswith(".m3u") and f.get("download_url") not in base]
    except Exception:
        return base


def page(t, it):
    return {
        "type": "pages",
        "headline": big(t),
        "template": {
            "type": "control",
            "layout": "0,0,12,1",
            "color": "msx-glass"
        },
        "items": it
    }


def main():
    my_uz, uz, kino_ru, ru, st, ft, seen = [], [], [], [], [], [], set()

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

    # 1. Шахсий channels.m3u
    for n, l in parse("msx/channels.m3u"):
        if l not in seen:
            seen.add(l)
            my_uz.append(make_item(n, l))

    # 2. Ўзбекистон очиқ ва TAS-IX каналлари
    for u in [UZ_TASIX, FREETV + "/playlist_uzbekistan.m3u8", IPTV + "/uz.m3u"]:
        for n, l in parse(u):
            if l not in seen and is_stable_url(l, allow_http=True) and not any(h in n.lower() for h in HIDE):
                seen.add(l)
                uz.append(make_item(n, l))

    # 3. Рус ТВ (Умумий) ва НСТ / ТВ-3 / Перец / Дубляж кино (Алоҳида папка)
    for u in [FREETV + "/playlist_russia.m3u8", IPTV + "/ru.m3u", IPTV + "/by.m3u", IPTV + "/kz.m3u"]:
        for n, l in parse(u):
            low = n.lower()
            if l not in seen and not any(h in low for h in HIDE):
                if any(k in low for k in KINO_RU_KW) and is_stable_url(l, allow_http=True):
                    seen.add(l)
                    kino_ru.append(make_item(n, l))
                elif is_stable_url(l):
                    seen.add(l)
                    ru.append(make_item(n, l))

    # 4. Setanta ва Спорт каналлари
    sport_kw = ("futbol", "футбол", "football", "sport", "спорт", "матч", "match", "euro", "boxing", "ufc", "f1", "tennis")

    for u in all_iptv_urls():
        for n, l in parse(u):
            low = n.lower()
            if l not in seen and not any(h in low for h in HIDE):
                if "setanta" in low or "сетанта" in low:
                    if is_stable_url(l, allow_http=True):
                        seen.add(l)
                        st.append(make_item(n, l))
                elif any(k in low for k in sport_kw) and is_stable_url(l, allow_http=True) and len(ft) < 150:
                    seen.add(l)
                    ft.append(make_item(n, l))

    st_clean = clean_list(st)
    st_clean.sort(key=lambda x: x["title"])

    folders = OrderedDict([
        ("Ўзбек ТВ", my_uz + uz[:60]),
        ("Кино ва Дубляж (НСТ, ТВ-3)", clean_list(kino_ru)[:60]),
        ("Рус ТВ", clean_list(ru)[:60]),
        ("Setanta", st_clean),
        ("Спорт", clean_list(ft)[:50]),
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
