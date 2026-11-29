#!/usr/bin/env python3
"""MSX menu.json автоматик генератори (DIYORBEK TV).

Нима қилади:
  1. msx/channels.m3u (сизнинг каналларингиз) ва диний каналларни олади.
  2. iptv-org (очиқ каналлар базаси) дан янги каналларни ўзи топиб қўшади.
  3. Ташқи манбадан келган каналларни ишлашга текширади, ишламаганларини олмайди.
  4. Такрорий каналларни қўшмайди, категорияларни ўзбекчага ўгиради.
  5. Менюни ясайди: Сараланганлар, гуруҳлар, Барчаси А-Я.

Workflow ҳар 6 соатда ишлайди, шунинг учун янги каналлар ўзи пайдо бўлади,
ўчиб кетганлари ўзи йўқолади.

Ишлатиш (репозиторий илдизидан):
    python3 generate_menu.py msx/menu.json

Текширувни ўчириш:
    CHECK_CHANNELS=0 python3 generate_menu.py msx/menu.json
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

# Доим бор каналлар: (номи, линк, гуруҳ)
PINNED = [
    ("Макка ТВ", "https://win.holol.com/live/quran/playlist.m3u8", "Диний"),
    ("Мадина ТВ (24/7)", "https://win.holol.com/live/sunnah/playlist.m3u8", "Диний"),
]

# Манбалар. Ҳар бири учун:
#   url   - файл йўли ёки интернет линки
#   group - канал гуруҳсиз бўлса, қайси бўлимга тушиши
#   auto  - True бўлса: ишлашга текширилади, такрорийлари олинмайди,
#           категориялар ўзбекчага ўгирилади
#   limit - шу манбадан максимал нечта канал олиниши (None = чегарасиз)
SOURCES = [
    # Сизнинг файлингиз: ишончли, текширилмайди, чегарасиз
    {"url": "msx/channels.m3u", "group": "Бошқа", "auto": False, "limit": None},

    # Автоматик топиладиган каналлар (iptv-org)
    {"url": f"{IPTV}/countries/uz.m3u", "group": "Ўзбекистон", "auto": True, "limit": 60},
    {"url": f"{IPTV}/languages/uzb.m3u", "group": "Ўзбекистон", "auto": True, "limit": 60},

    # Қўшимча манбалар: керак бўлса, олдидаги # белгисини олиб ташланг.
    # Давлат учун:  countries/<2 ҳарфли код>.m3u   (kz, ru, tr, kg, tj ...)
    # Категория учун: categories/<ном>.m3u  (news, sports, movies, music, kids, documentary ...)
    # Тил учун:     languages/<3 ҳарфли код>.m3u  (rus, tur, kaz ...)
    # {"url": f"{IPTV}/countries/kz.m3u", "group": "Қозоғистон", "auto": True, "limit": 30},
    # {"url": f"{IPTV}/categories/documentary.m3u", "group": "Бошқа", "auto": True, "limit": 20},
]

# iptv-org категорияларининг ўзбекча номи. Рўйхатда йўқлари "Бошқа" га тушади.
CATEGORY_MAP = {
    "news": "Янгиликлар",
    "sports": "Спорт",
    "sport": "Спорт",
    "movies": "Кино",
    "series": "Кино",
    "classic": "Кино",
    "music": "Мусиқа",
    "kids": "Болалар",
    "animation": "Болалар",
    "family": "Болалар",
    "documentary": "Наука ва Саёхат",
    "science": "Наука ва Саёхат",
    "travel": "Наука ва Саёхат",
    "outdoor": "Наука ва Саёхат",
    "cooking": "Ошхона",
    "religious": "Диний",
    "education": "Таълим",
    "culture": "Маданият",
    "entertainment": "Кўнгилочар",
    "comedy": "Кўнгилочар",
    "lifestyle": "Кўнгилочар",
    "general": "Умумий",
    "public": "Умумий",
    "business": "Бизнес",
}
DEFAULT_AUTO_GROUP = "Бошқа"

# Бу сўзлар гуруҳ номида бўлса, канал умуман олинмайди
BLOCK_WORDS = ("xxx", "adult")

# "Сараланганлар" бўлимига тушадиган каналлар (номидан калит сўз, катта-кичик ҳарф аҳамиятсиз).
# Ҳар бир калит сўз учун биринчи топилган канал олинади.
FAVORITES = [
    "Макка",
    "Мадина",
    "BIZ Cinema",
    "Sport UZ",
    "Futbol TV",
    "Navo",
]

SKIP_MARKS = ("[Geo-blocked]", "[Not 24/7]")   # ишламайдиганлари
MAX_CHANNELS = 400
PER_PAGE = 12

# Текширув созламалари
CHECK_ENABLED = os.environ.get("CHECK_CHANNELS", "1") != "0"
CHECK_TIMEOUT = 8        # сония
CHECK_WORKERS = 20       # бир вақтда нечта канал текширилади
MIN_ALIVE_RATIO = 0.3    # ишлайдиганлар бундан кам бўлса, текширув блокланган деб ҳисобланади

HEAD = OrderedDict([
    ("name", "DIYORBEK TV"),
    ("version", "1.0.27"),
    ("parameter", "menu:https://diyorbektv.github.io/msx/menu.json"),
    ("background", "https://images.unsplash.com/photo-1574375927938-d5a98e8ffe85?auto=format&fit=crop&w=1920&q=80"),
])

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


def norm(name):
    """Номни таққослаш учун: (1080p), [Not 24/7] каби қўшимчалар ва белгилар олиб ташланади."""
    name = re.sub(r"[\(\[].*?[\)\]]", "", name)
    return re.sub(r"[\W_]+", "", name.lower())


def translate_group(group):
    """iptv-org категориясини ўзбекчага ўгиради (биринчи категория олинади)."""
    first = group.split(";")[0].strip().lower()
    return CATEGORY_MAP.get(first, DEFAULT_AUTO_GROUP)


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
    seen_urls, seen_names = set(), set()
    cands = []  # (манба рақами, номи, линк, гуруҳ, auto)
    found = {}  # манба рақами -> топилган каналлар сони

    def add(idx, n, u, g, auto):
        if u in seen_urls or ".m3u8" not in u.lower():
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
            if any(b in g.lower() for b in BLOCK_WORDS):
                continue
            if src["auto"]:
                g = translate_group(g)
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


def pick_favorites(chans):
    fav = []
    for key in FAVORITES:
        for c in chans:
            if key.lower() in c[0].lower():
                if c not in fav:
                    fav.append(c)
                break
    return fav


def build_pages(items, title):
    pages = []
    for p in range(0, len(items), PER_PAGE):
        buttons = []
        for i, (n, u) in enumerate(items[p:p + PER_PAGE]):
            buttons.append(OrderedDict([
                ("type", "button"),
                ("layout", f"{(i % 2) * 6},{i // 2},6,1"),
                ("title", f"{p + i + 1}. {n}"),
                ("alignment", "left"),
                ("color", "msx-glass"),
                ("action", "video:" + u),
            ]))
        pages.append(OrderedDict([
            ("headline", f"{title} — Саҳифа {p // PER_PAGE + 1}"),
            ("items", buttons),
        ]))
    return pages


def section(label, title, items):
    return OrderedDict([
        ("label", f"{label} ({len(items)})"),
        ("data", OrderedDict([("pages", build_pages(items, title))])),
    ])


def build(chans):
    menu = []

    fav = pick_favorites(chans)
    if fav:
        menu.append(section("Сараланганлар", "Сараланганлар", [(n, u) for n, u, g in fav]))

    groups = OrderedDict()  # гуруҳлар биринчи пайдо бўлиш тартибида
    for n, u, g in chans:
        groups.setdefault(g, []).append((n, u))
    for g, items in groups.items():
        menu.append(section(g, g, items))

    all_sorted = sorted(chans, key=lambda c: c[0].lower())
    menu.append(section("Барчаси А-Я", "Барчаси А-Я", [(n, u) for n, u, g in all_sorted]))

    d = OrderedDict(HEAD)
    d["menu"] = menu
    return d


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "menu.json"
    chans = collect()
    if len(chans) < len(PINNED) + 1:
        sys.exit("Манбалардан канал олинмади — эски menu.json сақланди")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(build(chans), f, ensure_ascii=False, indent=2)
    print(f"{len(chans)} канал ёзилди -> {out}")
