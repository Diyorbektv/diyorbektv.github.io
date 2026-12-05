#!/usr/bin/env python3
import json, os, re, sys, time, urllib.request
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse, parse_qs

IPTV = "https://raw.githubusercontent." + "com/iptv-org/iptv/master/streams"
API = "https://api.github." + "com/repos/iptv-org/iptv/contents/streams"
FREETV = "https://raw.githubusercontent." + "com/Free-TV/IPTV/master/playlists"
UZ_TASIX = "https://raw.githubusercontent." + "com/multizero88/uzpc/refs/heads/main/done.m3u"

RU_EXTRA = [
    "https://raw.githubusercontent." + "com/Dimonovich/TV/Dimonovich/FREE/TV",
    "https://raw.githubusercontent." + "com/smolnp/IPTVru/gh-pages/IPTVru.m3u",
    "https://raw.githubusercontent." + "com/Baza-net/iptv/main/iptv.m3u"
]

ROOT = "https://tv.diyorbek.workers.dev"
SITE = ROOT + "/msx"


def img(names, default):
    for n in names:
        if os.path.exists(n):
            return ROOT + "/" + n + "?v=8"
    return default


BG = img(["msx/bg.png", "msx/bg.jpg", "bg.png", "bg.jpg"], SITE + "/bg.png")
LOGO = img(["msx/logo.png", "msx/logo.jpg", "logo.png", "logo.jpg"], None)

# ---------------------------------------------------------------- ФИЛЬТРЛАР
HIDE = (
    "xxx", "porn", "18+", "+18", "adult", "erotic", "playboy", "brazzers", "hustler",
    "эрот", "порно", "[geo-blocked]", "[not 24/7]", "[offline]", "(test)", "[test]",
)
# webOS процессорини қийнайдиган 4K / VOD / YouTube турдаги "каналлар"
HEAVY = ("4k", "2160", "uhd", "8k", "youtube", "screensaver")
VOD_RE = re.compile(r"\bvod\b")

BAD_URL = (
    "expired=", "ottclub", "edem", "ilook", "shara", "pluto.tv", "wurl.tv",
    "rtbcdn", "youtube.com", "youtu.be", "googlevideo", "vimeo", "dailymotion",
    "twitch.tv", "facebook.com", "t.me/", "bit.ly", "/vod/", "/vod_",
    "://localhost", "://127.", "://192.168.", "://10.0.",
)
TOKEN_KEYS = ("token=", "wmsauthsign=", "auth=", "session=", "hdnts=", "hdnea=", "sig=", "signature=")
EXP_KEYS = ("expires", "expire", "exp", "expiry", "validto", "valid_until", "validuntil", "endtime")
PAGE_EXT = (".html", ".htm", ".php", ".asp", ".aspx", ".jsp", ".txt", ".json", ".xml",
            ".jpg", ".jpeg", ".png", ".gif", ".css", ".js", ".svg", ".m3u")

SLOW_SEC = 4.0  # шундан секин уланадиган сервер чиқариб ташланади

KINO_RU_KW = (
    "нст", "настоящее страшное", "тв-3", "тв3", "tv3", "tv-3",
    "перец", "peretz", "че!", "че ", "че(", "стс", "тнт",
    "кинохит", "кинопремьера", "киносемья", "киномикс", "кинокомедия",
    "киноужас", "шокирующее", "tv1000", "тв1000", "hollywood", "fox",
    "amedia", "дом кино", "мосфильм", "русский роман", "кино", "cinema", "фильм"
)
KINO_ANY = ("кино", "kino", "cinema", "movie", "фильм", "filmbox", "hbo", "cinemax", "amedia", "tv1000", "hollywood")
SPORT_KW = ("futbol", "футбол", "football", "sport", "спорт", "матч", "boxing", "tennis", "wrestling")
SPORT_WORD = re.compile(r"\b(f1|ufc|nba|euro|match|golf|arena)\b")
KIDS_KW = ("bolalar", "болалар", "kids", "детск", "детям", "мульт", "cartoon", "disney", "nickelodeon",
           "nick jr", "baby", "children", "карусел", "gulli", "tiji", "boomerang", "cbeebies", "toon", "multik")
MUSIC_KW = ("music", "muzik", "музык", "муз-тв", "муз тв", "mtv", "vh1", "клип", "clip", "mezzo",
            "bridge tv", "ru.tv", "europa plus", "dance", "hits", " hit", "hit ", "trace")
MECCA_KW = ("quran", "sunnah", "makkah", "mecca", "madina", "madinah", "haram")

# Ўзбек ТВ да тепада турадиган каналлар (тартиб билан). Номлар нормаллаштирилган: кичик ҳарф, белгисиз.
UZ_TOP = (
    "biztv", "бизтв", "bizcinema", "бизсинема", "bizmusic", "бизмузик", "aqlvoy", "аqлвой",
    "zortv", "зўртв", "зортв", "sevimli", "севимли", "milliy", "миллий", "my5", "май5",
    "futboltv", "футболтв", "sporttv", "спорттв", "uzbekistan", "ўзбекистон", "yoshlar", "ёшлар",
    "mahalla", "маҳалла", "dunyo", "madaniyat", "navo", "uzreport", "kinoteatr",
)

MECCA_STATIC = [
    ("Макка Жонли (Масжидул Ҳаром - Quran TV)", "https://cdn-globecast.akamaized.net/live/eds/saudi_quran/hls_roku/index.m3u8"),
    ("Мадина Жонли (Масжидун Набавий - Sunnah TV)", "https://cdn-globecast.akamaized.net/live/eds/saudi_sunnah/hls_roku/index.m3u8"),
]

# (allow_http, allow_token)
URLMODE = {
    "uz": (True, True), "kino": (True, True), "st": (True, True),
    "ru": (False, False), "sport": (True, False), "kids": (True, False),
    "music": (True, False), "tr": (True, False), "kz": (True, False), "mecca": (True, False),
}
RAW_CAP = {"kino": 300, "ru": 200, "sport": 400, "kids": 200, "music": 200, "tr": 150, "kz": 100, "mecca": 30}
FINAL_CAP = {"kino": 120, "ru": 80, "sport": 120, "kids": 60, "music": 60, "tr": 60, "kz": 50}


# ---------------------------------------------------------------- ЮКЛАШ
def get_txt(u):
    if not u.startswith("http"):
        return open(u, encoding="utf-8", errors="ignore").read() if os.path.exists(u) else ""
    h = {"User-Agent": "Mozilla/5.0"}
    if "api.github" in u and os.environ.get("GITHUB_TOKEN"):
        h["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    req = urllib.request.Request(u, headers=h)
    return urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")


CACHE = {}


def fetch(u):
    if u not in CACHE:
        try:
            CACHE[u] = get_txt(u)
        except Exception:
            CACHE[u] = ""
    return CACHE[u]


def prefetch(urls):
    todo = list(dict.fromkeys(u for u in urls if u not in CACHE))
    with ThreadPoolExecutor(max_workers=16) as ex:
        list(ex.map(fetch, todo))


def parse(u):
    n = None
    for s in fetch(u).splitlines():
        s = s.strip()
        if s.startswith("#EXTINF"):
            n = s.rsplit(",", 1)[-1].strip()
        elif s and not s.startswith("#") and n:
            yield n, s
            n = None
        elif s and not s.startswith("#"):
            n = None


# ---------------------------------------------------------------- ХАВФСИЗЛИК / ТЕКШИРУВ
def name_ok(n):
    low = n.lower()
    if not n.strip():
        return False
    if any(h in low for h in HIDE) or any(h in low for h in HEAVY):
        return False
    return not VOD_RE.search(low)


def is_video_url(u):
    """Оддий веб-саҳифа (https://biztv.media) эмас, ҳақиқий оқимга ўхшаш манзил."""
    try:
        p = urlparse(u.strip())
    except Exception:
        return False
    if p.scheme not in ("http", "https") or not p.netloc:
        return False
    path = p.path.lower()
    if path in ("", "/"):
        return False
    return not path.endswith(PAGE_EXT)


def is_expired(u):
    try:
        q = parse_qs(urlparse(u).query)
    except Exception:
        return False
    now = time.time()
    for k, vals in q.items():
        if k.lower() in EXP_KEYS:
            for v in vals:
                if v.isdigit() and len(v) >= 10:
                    t = int(v)
                    if t > 1e12:
                        t /= 1000.0
                    if t < now + 600:  # тугаган ёки 10 дақиқада тугайди
                        return True
    return False


def is_stable_url(u, allow_http=False, allow_token=False):
    u = u.strip()
    low = u.lower()
    if len(u) > 600 or " " in u or "|" in u or "{" in u or "#" in u:
        return False
    if any(b in low for b in BAD_URL):
        return False
    if not allow_token and any(t in low for t in TOKEN_KEYS):
        return False
    if not is_video_url(u) or is_expired(u):
        return False
    if allow_http:
        return low.startswith("http://") or low.startswith("https://")
    return low.startswith("https://")


PREFIXES = ("video:plugin:hlsjs:", "video:plugin:dashjs:", "video:")


def item_url(it):
    u = it["action"]
    for p in PREFIXES:
        if u.startswith(p):
            return u[len(p):]
    return u


def alive(it):
    u = item_url(it)
    t0 = time.time()
    try:
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=SLOW_SEC) as r:
            if r.status >= 400:
                return None
            if "text/html" in (r.headers.get("Content-Type") or "").lower():
                return None
            path = urlparse(u).path.lower()
            if ".m3u8" in u.lower():
                body = r.read(8192).decode("utf-8", "ignore")
                if "#EXTM3U" not in body:
                    return None
                if any(w in body.lower() for w in ("subscribe", "blocked", "error", "forbidden")):
                    return None
                if "#EXT-X-ENDLIST" in body:  # жонли эфир эмас, VOD
                    return None
                hs = [int(h) for h in re.findall(r"RESOLUTION=\d+x(\d+)", body)]
                if hs and min(hs) > 1440:  # фақат 4K оқим — ТВ кўтармайди
                    return None
            elif path.endswith(".mpd"):
                if "<mpd" not in r.read(4096).decode("utf-8", "ignore").lower():
                    return None
            else:
                b = r.read(1024)
                if not b or b.lstrip()[:5].lower() in (b"<!doc", b"<html"):
                    return None
            ms = time.time() - t0
            if ms > SLOW_SEC:
                return None
            it["_ms"] = int(ms * 1000)
            return it
    except Exception:
        return None


def clean_list(items, soft_min=0):
    """Фақат тез ва тирик оқимлар. soft_min: тирик сони шундан кам бўлса (runner блоклангани белгиси)
    URL-фильтрдан ўтган рўйхат сақланади."""
    if not items:
        return []
    with ThreadPoolExecutor(max_workers=40) as ex:
        ok = [x for x in ex.map(alive, items) if x]
    if soft_min and len(ok) < soft_min:
        print("  ! огоҳлантириш: тирик каналлар %d та (<%d), текширилмаган рўйхат сақланди" % (len(ok), soft_min))
        return items
    return ok


# ---------------------------------------------------------------- ЭЛЕМЕНТЛАР
def big(t):
    return "{col:msx-white}{txt:msx-large:" + t.replace("{", "(").replace("}", ")") + "}"


def norm_key(n):
    s = n.lower()
    s = re.sub(r"[\(\[].*?[\)\]]", " ", s)
    s = re.sub(r"\b(hd|fhd|sd|uhd|\d{3,4}p)\b", " ", s)
    return re.sub(r"[\W_]+", "", s)


HLS_PROPS = {
    "video:type": "application/x-mpegURL",
    "hlsjs:startLevel": "-1",
    "hlsjs:capLevelToPlayerSize": "true",
    "hlsjs:maxBufferLength": "20",
    "hlsjs:maxMaxBufferLength": "30",
    "hlsjs:maxBufferSize": "30000000",
    "hlsjs:backBufferLength": "10",
    "hlsjs:liveSyncDurationCount": "3",
    "hlsjs:liveMaxLatencyDurationCount": "8",
    "hlsjs:manifestLoadingMaxRetry": "6",
    "hlsjs:manifestLoadingRetryDelay": "1000",
    "hlsjs:levelLoadingMaxRetry": "6",
    "hlsjs:levelLoadingRetryDelay": "1000",
    "hlsjs:fragLoadingMaxRetry": "6",
    "hlsjs:fragLoadingRetryDelay": "1000",
    "hlsjs:fragLoadingMaxRetryTimeout": "8000",
    "hlsjs:nudgeMaxRetry": "10",
}


def make_item(title, u):
    u = u.strip()
    ext = os.path.splitext(urlparse(u).path.lower())[1]
    meta = {"_name": title, "_key": norm_key(title)}
    if ext == ".mpd":
        it = {"title": big(title), "action": "video:plugin:dashjs:" + u}
    elif ext in (".ts", ".flv"):
        props = dict(HLS_PROPS)
        props.pop("video:type")
        it = {"title": big(title), "action": "video:plugin:hlsjs:" + u, "properties": props}
    elif ext in (".mp4", ".mkv", ".webm", ".avi"):
        it = {"title": big(title), "action": "video:" + u, "player": "html5"}
    else:  # .m3u8, портли ва токенли оқимлар
        it = {"title": big(title), "action": "video:" + u, "player": "html5", "properties": dict(HLS_PROPS)}
    it.update(meta)
    return it


def stream_rank(it):
    u = item_url(it)
    return (0 if ".m3u8" in urlparse(u).path.lower() else 2) + (0 if u.lower().startswith("https") else 1)


def dedupe(items, keep=1):
    groups = OrderedDict()
    for it in items:
        groups.setdefault(it["_key"], []).append(it)
    out = []
    for g in groups.values():
        g.sort(key=lambda x: (stream_rank(x), x.get("_ms", 99999)))
        for i, it in enumerate(g[:keep]):
            if i:
                it["title"] = big(it["_name"] + " · " + str(i + 1))
            out.append(it)
    return out


def uz_rank(it):
    for i, kw in enumerate(UZ_TOP):
        if kw in it["_key"]:
            return i
    return len(UZ_TOP)


def strip(it):
    return {k: v for k, v in it.items() if not k.startswith("_")}


def finish(items, soft_min=0, keep=1, cap=None, order="alpha"):
    items = dedupe(clean_list(items, soft_min), keep)
    if cap and len(items) > cap:
        items = sorted(items, key=lambda x: x.get("_ms", 99999))[:cap]
    if order == "uz":
        items.sort(key=lambda x: (uz_rank(x), x["_key"], stream_rank(x)))
    elif order == "alpha":
        items.sort(key=lambda x: (x["_key"], stream_rank(x)))
    return [strip(i) for i in items]


# ---------------------------------------------------------------- МАНБАЛАР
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


def classify(n, hint):
    low = n.lower()
    if hint in ("uz", "tr", "kz"):
        return hint
    if hint == "sa":
        return "mecca" if any(k in low for k in MECCA_KW) else None
    if "setanta" in low or "сетанта" in low:
        return "st"
    if any(k in low for k in KIDS_KW):
        return "kids"
    if any(k in low for k in MUSIC_KW):
        return "music"
    if any(k in low for k in SPORT_KW) or SPORT_WORD.search(low):
        return "sport"
    if hint == "ru" and any(k in low for k in KINO_RU_KW):
        return "kino"
    if hint == "any" and any(k in low for k in KINO_ANY):
        return "kino"
    return "ru" if hint == "ru" else None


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


def count_items(menu):
    return sum(len(b.get("data", {}).get("items", [])) for b in menu.get("menu", []))


def main():
    seen = set()
    B = {k: [] for k in URLMODE}

    # 1. Макка ва Мадина (статик)
    for n, l in MECCA_STATIC:
        seen.add(l)
        B["mecca"].append(make_item(n, l))

    # 2. Шахсий channels.m3u (ҳам веб-саҳифа/ёмон ҳаволалардан тозаланади)
    for n, l in parse("msx/channels.m3u"):
        l = l.strip()
        if l not in seen and name_ok(n) and is_stable_url(l, True, True):
            seen.add(l)
            B["uz"].append(make_item(n, l))

    # 3. Барча манбалар (тартиб муҳим: аввал Ўзбек, Туркия, Қозоғистон, кейин қолгани)
    sources = [
        (UZ_TASIX, "uz"), (FREETV + "/playlist_uzbekistan.m3u8", "uz"), (IPTV + "/uz.m3u", "uz"),
        (IPTV + "/tr.m3u", "tr"), (FREETV + "/playlist_turkey.m3u8", "tr"),
        (IPTV + "/kz.m3u", "kz"), (FREETV + "/playlist_kazakhstan.m3u8", "kz"),
        (IPTV + "/sa.m3u", "sa"),
    ]
    sources += [(u, "ru") for u in RU_EXTRA]
    sources += [(FREETV + "/playlist_russia.m3u8", "ru"), (IPTV + "/ru.m3u", "ru"), (IPTV + "/by.m3u", "ru")]
    sources += [(u, "any") for u in all_iptv_urls()]
    prefetch([u for u, _ in sources])

    for u, hint in sources:
        for n, l in parse(u):
            l = l.strip()
            if l in seen or not name_ok(n):
                continue
            sec = classify(n, hint)
            if not sec:
                continue
            ah, at = URLMODE[sec]
            if not is_stable_url(l, allow_http=ah, allow_token=at):
                continue
            if RAW_CAP.get(sec) and len(B[sec]) >= RAW_CAP[sec]:
                continue
            seen.add(l)
            B[sec].append(make_item(n, l))

    # 4. alive() барча бўлимларга + дубликат тозалаш + тартиб
    folders = OrderedDict([
        ("Ўзбек ТВ", finish(B["uz"], soft_min=8, keep=2, order="uz")),
        ("Макка ва Мадина", finish(B["mecca"], soft_min=1, keep=1, order=None)),
        ("Кино ва Дубляж (НСТ, ТВ-3)", finish(B["kino"], cap=FINAL_CAP["kino"])),
        ("Рус ТВ", finish(B["ru"], cap=FINAL_CAP["ru"])),
        ("Setanta", finish(B["st"])),
        ("Спорт", finish(B["sport"], cap=FINAL_CAP["sport"])),
        ("Туркия ТВ", finish(B["tr"], cap=FINAL_CAP["tr"])),
        ("Қозоғистон ТВ", finish(B["kz"], cap=FINAL_CAP["kz"])),
        ("Болалар / Мультфильмлар", finish(B["kids"], cap=FINAL_CAP["kids"])),
        ("Мусиқа", finish(B["music"], cap=FINAL_CAP["music"])),
    ])
    for t, i in folders.items():
        print("  %-32s %d" % (t, len(i)))

    menu = [{"type": "button", "icon": "folder", "label": big(f"{t} ({len(i)})"), "data": page(t, i)} for t, i in folders.items() if i]
    res = {"type": "menu", "headline": big("DIYORBEK TV"), "background": BG, "menu": menu}
    if LOGO:
        res["logo"] = LOGO

    # 5. Ҳимоя: янги меню эскисидан кескин кичик бўлса (тармоқ муаммоси) устига ёзмаймиз
    new_n = count_items(res)
    try:
        old_n = count_items(json.load(open("msx/menu.json", encoding="utf-8")))
    except Exception:
        old_n = 0
    if old_n > 20 and new_n < old_n * 0.5:
        print("ХАТО: янги меню (%d) эскисидан (%d) икки баравар кичик — файл ўзгартирилмади" % (new_n, old_n))
        sys.exit(1)

    os.makedirs("msx", exist_ok=True)
    with open("msx/menu.json", "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print("Тайёр:", new_n, "канал,", len(seen), "ҳавола кўрилди")


if __name__ == "__main__":
    main()
