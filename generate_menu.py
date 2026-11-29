#!/usr/bin/env python3
"""MSX каналлар рўйхати генератори (DIYORBEK TV).

Бўлимлар (папкалар) йўқ: барча каналлар битта рўйхатда, саҳифама-саҳифа.
Ҳар бир саҳифада 10 тадан канал ва пастда "Олдинги" / "Кейинги" тугмалари бор.

Нима қилади:
  1. Доим бор каналлар (PINNED) ва msx/channels.m3u дан каналларни олади.
  2. Ихтиёрий: iptv-org дан янги каналларни ўзи топиб қўшади (SOURCES ичида ёқилади).
  3. Ташқи (auto) манбадан келган каналларни ишлашга текширади, такрорийларини олмайди.
  4. msx/menu.json ни MSX "content" форматида ёзади.

Ишлатиш (репозиторий илдизидан):
    python3 generate_menu.py msx/menu.json

Текширувни ўчириш:
    CHECK_CHANNELS=0 python3 generate_menu.py msx/menu.json

start.json да parameter шундай бўлиши керак (menu: эмас, content:):
    "parameter": "content:https://diyorbektv.github.io/msx/menu.json"
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

IPTV = "https://iptv-org.github.io/iptv"

# Доим бор каналлар (рўйхатнинг бошида туради): (номи, линк, гуруҳ)
PINNED = [
    ("BIZ TV (TAS-IX)", "https://stream8.cinerama.uz/1211/tracks-v1a1/mono.m3u8", "BIZ TV"),
    ("BIZ Cinema HD", "https://fl.biztv.media/cinema_720_EMfSyXgoRdiIHgldXTZICucKTIeCKO/index.m3u8", "BIZ TV"),
    ("BIZ Music (TAS-IX)", "https://stream8.cinerama.uz/1212/tracks-v1a1/mono.m3u8", "BIZ TV"),
    ("Макка ТВ", "https://win.holol.com/live/quran/playlist.m3u8", "Диний"),
    ("Мадина ТВ (24/7)", "https://win.holol.com/live/sunnah/playlist.m3u8", "Диний"),
]

# Манбалар. Ҳар бири учун:
#   url   - файл йўли ёки интернет линки
#   group - канал гуруҳсиз бўлса, қайси гуруҳга тушиши (фақат ички ҳисоб учун)
#   auto  - True бўлса: ишлашга текширилади ва номи такрорий бўлса олинмайди
#   limit - шу манбадан максимал нечта канал олиниши (None = чегарасиз)
SOURCES = [
    # Сизнинг файлингиз: ишончли, текширилмайди, чегарасиз
    {"url": "msx/channels.m3u", "group": "Бошқа", "auto": False, "limit": None},

    # Янги каналларни автоматик топиш (iptv-org): ҳар 6 соатда янги каналлар қўшилади.
    {"url": f"{IPTV}/languages/rus.m3u", "group": "Рус тилида", "auto": True, "limit": 40},
    {"url": f"{IPTV}/categories/movies.m3u", "group": "Кино", "auto": True, "limit": 30},

    # Бошқа манбалар қўшиш учун қатор нусхаланиб, # олиб ташланади:
    # Давлат:    countries/<2 ҳарфли код>.m3u   (uz, kz, ru, tr, kg, tj ...)
    # Категория: categories/<ном>.m3u           (news, sports, movies, music, kids, documentary ...)
    # Тил:       languages/<3 ҳарфли код>.m3u   (uzb, rus, tur, kaz ...)
    # {"url": f"{IPTV}/categories/sports.m3u", "group": "Спорт", "auto": True, "limit": 20},
]

# Менюда КЎРСАТИЛМАЙДИГАН каналлар: телевизорингизда очилмаганлари.
# Номидан калит сўз ёзилади (катта-кичик ҳарф аҳамиятсиз). Қайтариш учун қаторни ўчиринг.
HIDE = [
    "BIZ Cinema",
    "Макка",
    "Мадина",
    "Euronews",
    "Al Jazeera",
    "DW English",
    "BBC News",
    "NASA",
    "WildEarth",
    "Tastemade",
    "B4U",
    "CGTN",
    "CCTV",
    "ARTE",
    "NHK",
]

# Қўшимча яшириш файли: msx/hide.txt (ихтиёрий). Ҳар қаторда битта калит сўз, # билан бошланса изоҳ.
# Скриптни ўзгартирмасдан, фақат шу файлга канал номини ёзиб яшириш мумкин.
HIDE_FILE = "msx/hide.txt"

# Гуруҳ ёки канал номида шу сўзлар бўлса, канал умуман олинмайди
BLOCK_WORDS = ("xxx", "adult", "porn", "erotic", "playboy", "18+")

SKIP_MARKS = ("[Geo-blocked]", "[Not 24/7]")   # ишламайдиганлари
MAX_CHANNELS = 400      # MSX да "pages" учун максимум 56 саҳифа: 400 / 10 = 40 саҳифа
PER_PAGE = 10           # бир саҳифада 10 канал (2 устун x 5 қатор), 6-қатор тугмалар учун

# Текширув созламалари
CHECK_ENABLED = os.environ.get("CHECK_CHANNELS", "1") != "0"
CHECK_TIMEOUT = 8        # сония
CHECK_WORKERS = 20       # бир вақтда нечта канал текширилади
MIN_ALIVE_RATIO = 0.3    # ишлайдиганлар бундан кам бўлса, текширув блокланган деб ҳисобланади

TITLE = "DIYORBEK TV"
VERSION = "1.0.31"
BACKGROUND = "https://images.unsplash.com/photo-1574375927938-d5a98e8ffe85?auto=format&fit=crop&w=1920&q=80"

GROUP_RE = re.compile(r'group-title="([^"]*)"')


def fetch(url):
    if not url.startswith("http"):  # репозиторийдаги локал файл
        with open(url, encoding="utf-8", errors="replace") as f:
            return f.read()
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def parse_m3u(text, default_group):
    """[(номи, линк, гуруҳ), ...] қайтаради."""
    out, name, group = [], None, default_group
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#EXTINF"):
            name = line.rsplit(",", 1)[-1].strip()
            m = GROUP_RE.search(line)
            group = m.group(1).strip() if m and m.group(1).strip() else default_group
        elif line and not line.startswith("#") and name:
            out.append((name, line, group))
            name, group = None, default_group
    return out


def load_hide():
    """Яшириладиган калит сўзлар: скриптдаги HIDE + msx/hide.txt (бўлса)."""
    words = list(HIDE)
    try:
        with open(HIDE_FILE, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    words.append(line)
    except FileNotFoundError:
        pass
    return words


def norm(name):
    """Номни таққослаш учун: (1080p), [Not 24/7] каби қўшимчалар ва белгилар олиб ташланади."""
    name = re.sub(r"[\(\[].*?[\)\]]", "", name)
    return re.sub(r"[\W_]+", "", name.lower())


def is_alive(url):
    """Линк очилса ва жавоб #EXTM3U билан бошланса, канал ишлайди деб ҳисобланади."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=CHECK_TIMEOUT) as r:
            if r.status >= 400:
                return False
            head = r.read(2048).decode("utf-8", "replace")
            return "#EXTM3U" in head
    except urllib.error.HTTPError as e:
        # 401/403/451 одатда гео-блок: бошқа мамлакатдан ишламайди, лекин Ўзбекистонда ишлаши мумкин
        return e.code in (401, 403, 451)
    except Exception:
        return False


def find_dead(urls):
    """Ишламайдиган линклар тўпламини қайтаради."""
    urls = list(urls)
    if not urls or not CHECK_ENABLED:
        return set()
    with ThreadPoolExecutor(max_workers=CHECK_WORKERS) as ex:
        results = list(ex.map(is_alive, urls))
    alive = sum(results)
    print(f"Текширилди: {len(urls)} канал, ишлайди: {alive}, ишламайди: {len(urls) - alive}")
    if alive / len(urls) < MIN_ALIVE_RATIO:
        print("ОГОҲЛАНТИРИШ: каналларнинг кўпи жавоб бермади, текширув блокланган бўлиши мумкин. "
              "Текширув натижаси ҳисобга олинмади.", file=sys.stderr)
        return set()
    return {u for u, ok in zip(urls, results) if not ok}


def collect():
    hide_words = [h.lower() for h in load_hide()]
    seen_urls, seen_names = set(), set()
    cands = []  # (манба рақами, номи, линк, гуруҳ, auto)
    found = {}  # манба рақами -> топилган каналлар сони

    def add(idx, n, u, g, auto):
        if u in seen_urls or ".m3u8" not in u.lower():
            return False
        if any(h in n.lower() for h in hide_words):
            return False
        key = norm(n)
        if auto and key and key in seen_names:   # бор канални такрор қўшмаймиз
            return False
        seen_urls.add(u)
        seen_names.add(key)
        cands.append((idx, n, u, g, auto))
        return True

    for n, u, g in PINNED:
        add(-1, n, u, g, False)

    for idx, src in enumerate(SOURCES):
        try:
            items = parse_m3u(fetch(src["url"]), src["group"])
        except Exception as e:
            print("ХАТО манба:", src["url"], e, file=sys.stderr)
            continue
        found[idx] = 0
        for n, u, g in items:
            if any(m in n for m in SKIP_MARKS):
                continue
            if any(b in g.lower() or b in n.lower() for b in BLOCK_WORDS):
                continue
            if add(idx, n, u, g, src["auto"]):
                found[idx] += 1

    dead = find_dead({u for _, _, u, _, auto in cands if auto})

    chans, taken = [], {}
    for idx, n, u, g, auto in cands:
        if u in dead:
            continue
        if idx >= 0:
            limit = SOURCES[idx]["limit"]
            if limit is not None and taken.get(idx, 0) >= limit:
                continue
            taken[idx] = taken.get(idx, 0) + 1
        chans.append((n, u, g))

    for idx, src in enumerate(SOURCES):
        if idx in found:
            print(f"Манба: {src['url']} -> топилди {found[idx]}, қўшилди {taken.get(idx, 0)}")

    if len(chans) > MAX_CHANNELS:
        print(f"ОГОҲЛАНТИРИШ: {len(chans)} канал топилди, фақат {MAX_CHANNELS} таси олинди.", file=sys.stderr)
    return chans[:MAX_CHANNELS]


def build(chans):
    """MSX Content Root Object (type: pages): ҳар бир саҳифада каналлар ва "Олдинги/Кейинги" тугмалари."""
    total = len(chans)
    pages_n = (total + PER_PAGE - 1) // PER_PAGE

    def first_id(page):               # саҳифадаги биринчи каналнинг id си
        return f"c{page * PER_PAGE + 1}"

    pages = []
    for p in range(pages_n):
        items = []
        for i, (n, u, g) in enumerate(chans[p * PER_PAGE:(p + 1) * PER_PAGE]):
            num = p * PER_PAGE + i + 1
            items.append(OrderedDict([
                ("id", f"c{num}"),
                ("type", "button"),
                ("layout", f"{(i % 2) * 6},{i // 2},6,1"),   # 2 устун, 12x6 тўрнинг 0-4 қаторлари
                ("title", f"{num}. {n}"),
                ("alignment", "left"),
                ("color", "msx-glass"),
                ("action", "video:" + u),
            ]))
        if pages_n > 1:   # 6-қаторда саҳифа тугмалари (охиргидан биринчига ва аксинча айланади)
            prev_p = (p - 1) % pages_n
            next_p = (p + 1) % pages_n
            items.append(OrderedDict([
                ("type", "button"),
                ("layout", "0,5,6,1"),
                ("title", f"« {prev_p + 1}-саҳифа"),
                ("alignment", "center"),
                ("color", "msx-white-soft"),
                ("action", "focus:" + first_id(prev_p)),
            ]))
            items.append(OrderedDict([
                ("type", "button"),
                ("layout", "6,5,6,1"),
                ("title", f"{next_p + 1}-саҳифа »"),
                ("alignment", "center"),
                ("color", "msx-white-soft"),
                ("action", "focus:" + first_id(next_p)),
            ]))
        pages.append(OrderedDict([
            ("headline", f"{TITLE} — {p + 1} / {pages_n}"),
            ("items", items),
        ]))

    return OrderedDict([
        ("type", "pages"),
        ("name", TITLE),
        ("version", VERSION),
        ("headline", TITLE),
        ("background", BACKGROUND),
        ("pages", pages),
    ])


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "menu.json"
    chans = collect()
    if not chans:
        sys.exit("Манбалардан канал олинмади — эски menu.json сақланди")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(build(chans), f, ensure_ascii=False, indent=2)
    print(f"{len(chans)} канал ёзилди -> {out}")
