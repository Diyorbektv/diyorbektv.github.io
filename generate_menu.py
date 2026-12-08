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
HEAVY = ("4k", "2160", "uhd", "8k", "youtube", "screensaver", "fifa+", "fifa plus", "fifaplus")
VOD_RE = re.compile(r"\bvod\b")
# 18+: номга, group-title га, tvg-id га ва URL га қаралади
ADULT_RE = re.compile(
    r"(xxx|porn|adult|erotic|nsfw|playboy|brazzers|hustler|dorcel|penthouse|redlight|babes|"
    r"\bsex\w*|18\+|\+18|\b18\s?plus|эрот|порно|для взрослых|ночн\w* кан|yeti[sş]kin|\bhot\s?(tv|club|bird))"
)
# "any" манбаларда фақат шу давлатлар рўйхати олинади (қолган дунё каналлари кераксиз)
KEEP_CC = None  # None = давлат/тил чекловисиз (футбол бутун дунёдан)

BAD_URL = (
    "xxx", "porn", "adult", "erotic", "playboy", "brazzers", "hustler", "dorcel",
    "expired=", "ottclub", "edem", "ilook", "shara", "pluto.tv", "wurl.tv",
    "rtbcdn", "youtube.com", "youtu.be", "googlevideo", "vimeo", "dailymotion",
    "twitch.tv", "facebook.com", "t.me/", "bit.ly", "/vod/", "/vod_",
    "://localhost", "://127.", "://192.168.", "://10.0.",
)
TOKEN_KEYS = ("token=", "wmsauthsign=", "auth=", "session=", "hdnts=", "hdnea=", "sig=", "signature=")
EXP_KEYS = ("expires", "expire", "exp", "expiry", "validto", "valid_until", "validuntil", "endtime")
PAGE_EXT = (".html", ".htm", ".php", ".asp", ".aspx", ".jsp", ".txt", ".json", ".xml",
            ".jpg", ".jpeg", ".png", ".gif", ".css", ".js", ".svg", ".m3u")

MIN_CHANNELS = 30  # шундан кам бўлса меню ёзилмайди
MIN_UZ = 8
SLOW_SEC = 4.0  # шундан секин уланадиган сервер чиқариб ташланади

KINO_RU_KW = (
    "нст", "настоящее страшное", "тв-3", "тв3", "tv3", "tv-3",
    "перец", "peretz", "че!", "че ", "че(", "стс", "тнт",
    "кинохит", "кинопремьера", "киносемья", "киномикс", "кинокомедия",
    "киноужас", "шокирующее", "tv1000", "тв1000", "hollywood", "fox",
    "amedia", "дом кино", "мосфильм", "русский роман", "кино", "cinema", "фильм"
)
KINO_ANY = ("кино", "kino", "cinema", "movie", "фильм", "filmbox", "hbo", "cinemax", "amedia", "tv1000", "hollywood",
            "сериал", "serial", "series", "комеди", "детектив", "мелодрам", "боевик", "sinema", "film ")
LIFE_KW = ("lifehack", "life hack", "life-hack", "hacks", "5-minute", "5 minute", "diy", "do it yourself", "crafts",
           "crafty", "handmade", "how to", "howto", "tutorial", "this old house", "home improvement",
           "лайфхак", "своими руками", "сделай сам", "рукодел")
# ишончли-ёзув: бу каналлар IP/токенга боғлиқ бўлгани учун alive() дан ўтказилмайди
NOCHECK_KEYS = ("itvcinema", "itvkino")
SPORT_KW = ("futbol", "футбол", "football", "sport", "спорт", "матч", "boxing", "tennis", "wrestling")
SPORT_WORD = re.compile(r"\b(f1|ufc|nba|euro|match|golf|arena)\b")
KIDS_KW = ("bolalar", "болалар", "kids", "детск", "детям", "мульт", "cartoon", "disney", "nickelodeon",
           "nick jr", "baby", "children", "карусел", "gulli", "tiji", "boomerang", "cbeebies", "toon", "multik")
MUSIC_KW = ("music", "muzik", "музык", "муз-тв", "муз тв", "mtv", "vh1", "клип", "clip", "mezzo",
            "bridge tv", "ru.tv", "europa plus", "dance", "hits", " hit", "hit ", "trace")
MECCA_KW = ("quran", "sunnah", "makkah", "mecca", "madina", "madinah", "haram")

# Ўзбек ТВ да тепада турадиган каналлар (тартиб билан). Номлар нормаллаштирилган: кичик ҳарф, белгисиз.
UZ_TOP = (
    "biztv", "бизтв", "itvcinema", "itvkino", "bizcinema", "бизсинема", "bizmusic", "бизмузик", "aqlvoy",
    "zortv", "зўртв", "зортв", "sevimli", "севимли", "milliy", "миллий", "my5", "май5",
    "futboltv", "футболтв", "sporttv", "спорттв", "ozbekiston24", "ozbekiston", "uzbekistan", "ўзбекистон",
    "yoshlar", "ёшлар", "mahalla", "маҳалла", "dunyo", "madaniyat", "navo", "uzreport", "kinoteatr",
    "bolajon", "dasturxon", "muztv", "cheksiz", "taraqqiyot", "renessans", "toshkent", "nurafshon", "makon",
    "qaraqalpaq", "navoiy", "fargona", "andijon", "buxoro", "jizzax", "namangan", "samarqand", "qashqadaryo",
    "surxondaryo", "xorazm", "sirdaryo", "mtrk", "ftv", "sport",
)

# Менюда қайси бўлимлар бор (қолганлари ўчирилган; қайтариш учун номини қўшинг: "tr","kz","kids","music","kino","ru")
ENABLED = {"uz", "mecca", "st", "sport", "life"}  # "kino": фақат ўзбек кино каналлари (Ўзбек ТВ дан нусхаланади)
FOOT_KW = ("futbol", "футбол", "football", "soccer", "fútbol", "futebol", "calcio", "fussball", "fußball",
           "premier league", "laliga", "la liga", "bundesliga", "serie a", "ligue 1", "champions league", "uefa",
           "europa league", "eredivisie", "super lig", "süper lig", "liga portugal", "futsal", "футзал",
           "матч премьер", "match premier", "премьер-лига", "премьер лига", "лига чемпионов", "лига европы",
           "barca tv", "barça tv", "real madrid tv", "chelsea tv", "arsenal tv", "liverpool fc tv", "bayern tv",
           "psg tv", "juventus tv", "milan tv", "benfica tv", "sporting tv", "galatasaray tv", "fenerbahce tv",
           "fenerbahçe tv", "besiktas tv", "beşiktaş tv", "trabzonspor tv", "dinamo tv", "динамо тв",
           "shakhtar tv", "шахтар", "зенит тв", "спартак тв", "цска тв", "pakhtakor", "пахтакор", "bunyodkor", "бунёдкор")
# Сиз сўраган каналлар: қайси давлат файлида бўлмасин олинади
FOOT_ANYWHERE = ("alligator", "europliga", "evropliga")
FOOT_KW = FOOT_KW + FOOT_ANYWHERE
# Футбол эмас (масалан "Strongman Champions League", америка футболи, регби) — номида "league/football" бўлса ҳам кирмайди
NOT_FOOT = ("strongman", "american football", "college football", "nfl", "ncaa", "gridiron", "aussie rules",
            "afl ", "rugby", "cricket", "basketball", "baseball", "hockey", "volleyball", "handball", "esport",
            "poker", "fantasy", "darts", "snooker", "wrestling", "boxing", "ufc", "mma")
FOOT_WORD = re.compile(r"\b(mutv|lfc ?tv|tudn|gstv|bjk ?tv|fb ?tv|tff ?tv|nasaf)\b")
# Футбол фақат шу давлатлардан: рус тили (МДҲ), Европа, Туркия, Ўзбекистон. Setanta ва ўзбекча номлар чекловсиз.
FOOT_CC = {
    "ru", "ua", "by", "kz", "md", "ge", "am", "az", "kg", "tj", "tm", "uz", "lv", "lt", "ee",
    "al", "ad", "at", "ba", "be", "bg", "ch", "cy", "cz", "de", "dk", "es", "fi", "fr", "gb", "uk", "gr",
    "hr", "hu", "ie", "is", "it", "li", "lu", "mc", "me", "mk", "mt", "nl", "no", "pl", "pt", "ro", "rs",
    "se", "si", "sk", "sm", "va", "xk", "tr", "int",
}


def src_cc(u):
    """iptv-org файл номидан давлат коди (ru.m3u -> ru). Бошқа манбалар учун None."""
    f = u.rsplit("/", 1)[-1].lower()
    return f[:-4].split("_")[0] if f.endswith(".m3u") else None


# Ўзбек тилидаги каналлар қайси рўйхатда бўлмасин, Ўзбек ТВ га тушади
UZ_ANY = ("uzbek", "ozbek", "ўзбек", "узбек", "biztv", "bizcinema", "bizmusic", "aqlvoy", "zortv", "зўртв",
          "sevimli", "севимли", "milliy", "миллий", "my5", "itvcinema", "itvkino", "uzreport", "bolajon",
          "dasturxon", "kinoteatr", "madaniyat", "mahalla", "yoshlar", "dunyoboylab", "taraqqiyot", "cheksiz",
          "muztvuz", "nurafshon", "makontv", "renessans", "navoiy", "fargona", "qaraqalpaq", "futboltv",
          "toshkent", "navo", "mtrk", "andijon", "buxoro", "jizzax", "namangan", "samarqand", "qashqadaryo",
          "surxondaryo", "xorazm", "sirdaryo", "амтрк", "андижон", "бухоро", "жиззах", "наманган", "самарқанд",
          "қашқадарё", "сурхондарё", "хоразм", "сирдарё")
# ITV Cinema ёки бошқа ўзбекча рўйхат ҳаволаларини шу ерга қўшинг:
EXTRA_UZ_SOURCES = []

# Setanta Sports Eurasia (Ўзбекистон ва МДҲ учун рус тилидаги версия). iptv-org га очиқ юборилган ҳавола;
# alive() ўтмаса менюга тушмайди.
SETANTA_EXTRA = [
    ("Setanta Sports 1 Eurasia", "http://str2.iptvhd.ru:8080/SetantaEurasia/index.m3u8"),
]

MECCA_STATIC = [
    ("Макка Жонли (Масжидул Ҳаром - Quran TV)", "https://cdn-globecast.akamaized.net/live/eds/saudi_quran/hls_roku/index.m3u8"),
    ("Мадина Жонли (Масжидун Набавий - Sunnah TV)", "https://cdn-globecast.akamaized.net/live/eds/saudi_sunnah/hls_roku/index.m3u8"),
]

# (allow_http, allow_token)
URLMODE = {
    "life": (True, False), "kino": (True, False),
    "uz": (True, True), "kino": (True, True), "st": (True, True),
    "ru": (False, False), "sport": (True, False), "kids": (True, False),
    "music": (True, False), "tr": (True, False), "kz": (True, False), "mecca": (True, False),
}
RAW_CAP = {"life": 300, "kino": 300, "ru": 200, "sport": 400, "kids": 200, "music": 200, "tr": 150, "kz": 100, "mecca": 30}
FINAL_CAP = {"life": 40, "kino": 80, "ru": 80, "sport": 200, "kids": 60, "music": 60, "tr": 60, "kz": 50}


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


UZ_ID_RE = re.compile(r'tvg-id="[^"]*\.uz(?:@[^"]*)?"')
UZ_URLS = set()  # tvg-id си ".uz" билан тугайдиган каналларнинг ҳаволалари


def parse(u):
    n, uz = None, False
    for s in fetch(u).splitlines():
        s = s.strip()
        if s.startswith("#EXTINF"):
            n = None if ADULT_RE.search(s.lower()) else s.rsplit(",", 1)[-1].strip()
            uz = bool(UZ_ID_RE.search(s))
        elif s and not s.startswith("#") and n:
            if uz:
                UZ_URLS.add(s)
            yield n, s
            n, uz = None, False
        elif s and not s.startswith("#"):
            n, uz = None, False


# ---------------------------------------------------------------- ХАВФСИЗЛИК / ТЕКШИРУВ
def name_ok(n):
    low = n.lower()
    if not n.strip():
        return False
    if any(h in low for h in HIDE) or any(h in low for h in HEAVY) or ADULT_RE.search(low):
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


PATH_EXP_RE = re.compile(r"/(?:e|exp|expires?)/(\d{10})(?:/|$)")


def is_expired(u):
    try:
        q = parse_qs(urlparse(u).query)
        pm = PATH_EXP_RE.search(urlparse(u).path)
    except Exception:
        return False
    now = time.time()
    if pm and int(pm.group(1)) < now + 600:  # токен йўлда: .../t/<токен>/e/<вақт>/... (itv.uz услуби)
        return True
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
                if "#EXTINF" in body and ("group-title" in body or "tvg-" in body):
                    return None  # битта оқим эмас, каналлар рўйхати (плейлист) — ёт канал чиқиб қолади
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
    manual = [i for i in items if i.get("_nocheck")]
    with ThreadPoolExecutor(max_workers=40) as ex:
        ok = [x for x in ex.map(alive, [i for i in items if not i.get("_nocheck")]) if x] + manual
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


# BIZ каналлари учун ишончли ҳостлар: бошқа манбалардан келган, номи "BIZ TV" лекин ёт канал кўрсатадиган ҳаволалар рад этилади
BIZ_KEYS = ("biztv", "bizcinema", "bizmusic", "бизтв")
BIZ_HOSTS = ("cinerama.uz", "biztv.media")


def host_ok(it):
    if not any(k in it["_key"] for k in BIZ_KEYS):
        return True
    h = (urlparse(item_url(it)).hostname or "").lower()
    return any(h == d or h.endswith("." + d) for d in BIZ_HOSTS)


def strip(it):
    return {k: v for k, v in it.items() if not k.startswith("_")}


def finish(items, soft_min=0, keep=1, cap=None, order="alpha"):
    items = [i for i in items if host_ok(i)]
    for i in items:
        if any(k in i["_key"] for k in NOCHECK_KEYS):
            i["_nocheck"] = True
    items = dedupe(clean_list(items, soft_min), keep)
    if order == "life":  # энг тез ва лотин ёзувли (инглизча) номлар биринчи, тил чекланмаган
        items = sorted(items, key=lambda x: (not x["_name"].isascii(), x.get("_ms", 99999)))[:cap or None]
        items.sort(key=lambda x: (not x["_name"].isascii(), x["_key"]))
        return [strip(i) for i in items]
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
        return base + [f["download_url"] for f in data
                       if f.get("name", "").endswith(".m3u") and f.get("download_url") not in base
                       and (KEEP_CC is None or f["name"].rsplit(".", 1)[0].split("_")[0] in KEEP_CC)]
    except Exception:
        return base


def classify(n, hint):
    low = n.lower()
    if hint in ("uz", "tr", "kz"):
        sec = hint
    elif hint == "uzx":
        key = norm_key(n)
        if any(k in key for k in UZ_ANY):
            sec = "uz"
        elif (any(k in low for k in FOOT_KW) or FOOT_WORD.search(low)) and not any(x in low for x in NOT_FOOT):
            sec = "sport"
        else:
            sec = None
    elif hint == "sa":
        sec = "mecca" if any(k in low for k in MECCA_KW) else None
    else:
        key = norm_key(n)
        if any(k in key for k in UZ_ANY):
            sec = "uz"
        elif "setanta" in low or "сетанта" in low:
            sec = "st"
        elif (any(k in low for k in FOOT_KW) or FOOT_WORD.search(low)) and not any(x in low for x in NOT_FOOT):
            sec = "sport"
        elif any(k in low for k in KINO_ANY):
            sec = "kino"
        elif any(k in low for k in LIFE_KW):
            sec = "life"
        else:
            sec = None
    return sec if sec in ENABLED else None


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


CH_FILE = "msx/channels.m3u"
# Қўлда қўшиладиган рўйхат: alive() текширувидан ЎТМАЙДИ (IP/токенга боғлиқ шахсий ҳаволалар учун),
# фақат веб-саҳифа/муддати ўтган/18+ дан тозаланади. Скрипт бу файлга тегмайди.
MANUAL_FILE = "msx/channels_manual.m3u"


def refresh_channels_m3u():
    """msx/channels.m3u ни ЎЗИ янгилайди: мавжуд + янги ўзбек каналларини йиғади, тез ва тирикларини қолдиради,
    http ни https га алмаштиришга уринади, дубликатни тозалайди. Тирик 8 тадан кам бўлса файлга тегмайди."""
    srcs = [CH_FILE, UZ_TASIX, FREETV + "/playlist_uzbekistan.m3u8", IPTV + "/uz.m3u"] + EXTRA_UZ_SOURCES
    prefetch(srcs)
    items, got = [], set()
    for u in srcs:
        for n, l in parse(u):
            l = l.strip()
            if l in got or not name_ok(n) or not is_stable_url(l, True, True):
                continue
            if u == UZ_TASIX and classify(n, "uzx") != "uz":
                continue  # TAS-IX рўйхатидан фақат ўзбек каналлари
            got.add(l)
            items.append(make_item(n, l))
    items = [i for i in items if host_ok(i)]
    ok = clean_list(items)
    alive_urls = {item_url(i) for i in ok}
    dead = [i["_name"] for i in items if item_url(i) not in alive_urls]
    if dead:
        print("  ўлик/секин деб чиқарилди (%d): %s" % (len(dead), ", ".join(dead[:40])))
    if len(ok) < 8:
        print("  ! channels.m3u янгиланмади: тирик каналлар %d та (<8)" % len(ok))
        return
    # http → https (webOS да аралаш контент муаммоси бўлмаслиги учун)
    twins = [make_item(i["_name"], "https" + item_url(i)[4:]) for i in ok if item_url(i).lower().startswith("http://")]
    up = {item_url(t): t for t in clean_list(twins)}
    final = []
    for i in ok:
        u = item_url(i)
        t = up.get("https" + u[4:]) if u.lower().startswith("http://") else None
        final.append(t or i)
    uniq, su = [], set()
    for i in final:
        if item_url(i) not in su:
            su.add(item_url(i))
            uniq.append(i)
    final = dedupe(uniq, 2)
    final.sort(key=lambda x: (uz_rank(x), x["_key"], stream_rank(x)))
    lines = ["#EXTM3U"]
    for i in final:
        lines.append('#EXTINF:-1 group-title="Ўзбекистон",%s' % i["_name"])
        lines.append(item_url(i))
    try:
        old = [l for l in open(CH_FILE, encoding="utf-8").read().splitlines() if l.strip() and not l.startswith("# ")]
    except Exception:
        old = []
    if old == lines:  # ўзгариш йўқ: файлга тегмаймиз (Git'да бекор commit бўлмаслиги учун)
        print("  channels.m3u ўзгармади: %d канал" % len(final))
        return
    os.makedirs("msx", exist_ok=True)
    with open(CH_FILE, "w", encoding="utf-8") as f:
        f.write(lines[0] + "\n# Автоматик янгиланган: %s (generate_menu.py)\n" % time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()))
        f.write("\n".join(lines[1:]) + "\n")
    CACHE.pop(CH_FILE, None)
    print("  channels.m3u янгиланди: %d канал" % len(final))


def main():
    try:
        refresh_channels_m3u()
    except Exception as e:
        print("  ! channels.m3u янгилашда хато:", e)
    seen = set()
    B = {k: [] for k in URLMODE}

    # 1. Макка ва Мадина (статик)
    for n, l in MECCA_STATIC:
        seen.add(l)
        B["mecca"].append(make_item(n, l))

    # 2. Шахсий channels.m3u (ҳам веб-саҳифа/ёмон ҳаволалардан тозаланади)
    for n, l in parse(CH_FILE):
        l = l.strip()
        if l in seen:
            continue
        if not name_ok(n) or not is_stable_url(l, True, True):
            print("  ! channels.m3u: '%s' ташлаб юборилди (оқим эмас/яроқсиз ҳавола): %s" % (n, l))
            continue
        seen.add(l)
        B["uz"].append(make_item(n, l))

    # 2б. Қўлда қўшилган рўйхат (текширувсиз)
    for n, l in parse(MANUAL_FILE):
        l = l.strip()
        if l in seen:
            continue
        if not name_ok(n) or not is_video_url(l) or "|" in l or " " in l or is_expired(l):
            print("  ! channels_manual.m3u: '%s' ташлаб юборилди (оқим эмас/муддати ўтган/яроқсиз)" % n)
            continue
        seen.add(l)
        it = make_item(n, l)
        it["_nocheck"] = True
        low = n.lower()
        B["sport" if (any(k in low for k in FOOT_KW) or FOOT_WORD.search(low)) else "uz"].append(it)

    # 3. Барча манбалар (тартиб муҳим: аввал Ўзбек, Туркия, Қозоғистон, кейин қолгани)
    sources = [
        (UZ_TASIX, "uzx"), (FREETV + "/playlist_uzbekistan.m3u8", "uz"), (IPTV + "/uz.m3u", "uz"),
        (IPTV + "/tr.m3u", "tr"), (FREETV + "/playlist_turkey.m3u8", "tr"),
        (IPTV + "/kz.m3u", "kz"), (FREETV + "/playlist_kazakhstan.m3u8", "kz"),
        (IPTV + "/sa.m3u", "sa"),
    ]
    sources += [(u, "uz") for u in EXTRA_UZ_SOURCES]
    # рус рўйхатлари фақат футбол / Setanta / ўзбекча номлар учун қаралади
    sources += [(u, "any") for u in RU_EXTRA]
    sources += [(FREETV + "/playlist_russia.m3u8", "any"), (IPTV + "/ru.m3u", "any"), (IPTV + "/by.m3u", "any")]
    sources += [(u, "any") for u in all_iptv_urls()]
    prefetch([u for u, _ in sources])

    for u, hint in sources:
        for n, l in parse(u):
            l = l.strip()
            if l in seen or not name_ok(n):
                continue
            sec = "uz" if l in UZ_URLS else classify(n, hint)
            if not sec:
                continue
            if sec in ("sport", "kino") and hint == "any":
                cc = src_cc(u)
                if cc and cc not in FOOT_CC and not any(k in n.lower() for k in FOOT_ANYWHERE):
                    continue
            ah, at = URLMODE[sec]
            if not is_stable_url(l, allow_http=ah, allow_token=at):
                continue
            if RAW_CAP.get(sec) and len(B[sec]) >= RAW_CAP[sec]:
                continue
            seen.add(l)
            B[sec].append(make_item(n, l))

    for n, l in SETANTA_EXTRA:
        if l not in seen and is_stable_url(l, True, True):
            seen.add(l)
            B["st"].append(make_item(n, l))
    print("  хом ҳаволалар (alive текширувидан олдин):", {k: len(v) for k, v in B.items() if v})

    # 4. alive() барча бўлимларга + дубликат тозалаш + тартиб
    folders = OrderedDict([
        ("Ўзбек ТВ", finish(B["uz"], soft_min=8, keep=2, order="uz")),
        ("Макка ва Мадина", finish(B["mecca"], soft_min=1, keep=1, order=None)),
        ("Футбол", finish(B["sport"], cap=FINAL_CAP["sport"])),
        ("Setanta (футбол)", finish(B["st"])),
        ("Кино", finish(B["kino"], cap=FINAL_CAP["kino"])),
        ("Lifehacks", finish(B["life"], cap=FINAL_CAP["life"], order="life")),
        ("Туркия ТВ", finish(B["tr"], cap=FINAL_CAP["tr"])),
        ("Қозоғистон ТВ", finish(B["kz"], cap=FINAL_CAP["kz"])),
        ("Болалар / Мультфильмлар", finish(B["kids"], cap=FINAL_CAP["kids"])),
        ("Мусиқа", finish(B["music"], cap=FINAL_CAP["music"])),
    ])
    # Ўзбек кино каналлари (BIZ Cinema, iTV Cinema, Kinoteatr...) Кино папкасининг тепасига ҳам қўйилади
    uz_cin = [i for i in folders["Ўзбек ТВ"] if any(k in i["title"].lower() for k in ("cinema", "kino", "кино", "film", "фильм"))]
    have = {x["action"] for x in folders["Кино"]}
    folders["Кино"] = [i for i in uz_cin if i["action"] not in have] + folders["Кино"]
    for t, i in folders.items():
        print("  %-32s %d" % (t, len(i)))
    for it in folders.get("Ўзбек ТВ", [])[:12]:  # диагностика: энг юқоридаги каналлар ҳаволалари
        print("    UZ:", it["title"].split("msx-large:", 1)[-1].rstrip("}"), "->", item_url(it))

    menu = [{"type": "button", "icon": "folder", "label": big(f"{t} ({len(i)})"), "data": page(t, i)} for t, i in folders.items() if i]
    res = {"type": "menu", "headline": big("DIYORBEK TV"), "background": BG, "menu": menu}
    if LOGO:
        res["logo"] = LOGO

    # 5. Ҳимоя: меню деярли бўш чиқса (тармоқ муаммоси) эски файл сақланади.
    # Қасддан торайтирилган меню (87 канал) тўсилмаслиги учун нисбат эмас, мутлақ минимум текширилади.
    new_n = count_items(res)
    uz_n = len(folders.get("Ўзбек ТВ", []))
    try:
        old_n = count_items(json.load(open("msx/menu.json", encoding="utf-8")))
    except Exception:
        old_n = 0
    if old_n and (new_n < MIN_CHANNELS or uz_n < MIN_UZ) and not os.environ.get("FORCE_WRITE"):
        print("ХАТО: янги меню жуда кичик (жами %d, ўзбек %d) — файл ўзгартирилмади. Қасддан бўлса FORCE_WRITE=1 қўйинг" % (new_n, uz_n))
        sys.exit(1)

    os.makedirs("msx", exist_ok=True)
    with open("msx/menu.json", "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print("Тайёр:", new_n, "канал,", len(seen), "ҳавола кўрилди")


if __name__ == "__main__":
    main()
