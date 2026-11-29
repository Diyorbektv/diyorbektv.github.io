#!/usr/bin/env python3
"""MSX menu.json автоматик генератори (DIYORBEK TV).

Плейлистлардан каналларни олиб, менюни қуйидаги бўлимлар билан ясайди:
  1. Сараланганлар  - FAVORITES рўйхатидаги каналлар
  2. group-title бўйича алоҳида бўлимлар
  3. Барчаси А-Я    - ҳамма каналлар алифбо тартибида (қидирув ўрнига)

Ташқи манбалардан (CHECK=True) олинган каналлар ишлаш-ишламаслигига
текширилади, ишламаганлари менюга киритилмайди.

Ишлатиш (репозиторий илдизидан):
    python3 generate_menu.py msx/menu.json

Текширувни ўчириш:
    CHECK_CHANNELS=0 python3 generate_menu.py msx/menu.json
"""
import json
import os
import re
import sys
import urllib.request
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

# Доим бор каналлар: (номи, линк, гуруҳ)
PINNED = [
    ("Макка ТВ", "https://win.holol.com/live/quran/playlist.m3u8", "Диний"),
    ("Мадина ТВ (24/7)", "https://win.holol.com/live/sunnah/playlist.m3u8", "Диний"),
]

# Плейлист манбалари: (йўл ёки URL, гуруҳ бўлмаса қўйиладиган ном, текширилсинми)
# Ўз файлингиз (msx/channels.m3u) ишончли, шунинг учун текширилмайди.
SOURCES = [
    ("msx/channels.m3u", "Бошқа", False),
    ("https://iptv-org.github.io/iptv/countries/uz.m3u", "Ўзбекистон", True),  # керак бўлмаса ўчиринг
]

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
MAX_CHANNELS = 300
PER_PAGE = 12

# Текширув созламалари
CHECK_ENABLED = os.environ.get("CHECK_CHANNELS", "1") != "0"
CHECK_TIMEOUT = 8        # сония
CHECK_WORKERS = 20       # бир вақтда нечта канал текширилади
MIN_ALIVE_RATIO = 0.3    # ишлайдиганлар бундан кам бўлса, текширув блокланган деб ҳисобланади

HEAD = OrderedDict([
    ("name", "DIYORBEK TV"),
    ("version", "1.0.26"),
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


def is_alive(url):
    """Линк очилса ва жавоб #EXTM3U билан бошланса, канал ишлайди деб ҳисобланади."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=CHECK_TIMEOUT) as r:
            if r.status >= 400:
                return False
            head = r.read(2048).decode("utf-8", "replace")
            return "#EXTM3U" in head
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
    seen, chans, to_check = set(), [], set()

    def add(n, u, g, check=False):
        if u in seen or ".m3u8" not in u.lower():
            return
        seen.add(u)
        chans.append((n, u, g))
        if check:
            to_check.add(u)

    for n, u, g in PINNED:
        add(n, u, g)
    for url, default_group, check in SOURCES:
        try:
            items = parse_m3u(fetch(url), default_group)
        except Exception as e:
            print("ХАТО манба:", url, e, file=sys.stderr)
            continue
        for n, u, g in items:
            if any(m in n for m in SKIP_MARKS):
                continue
            add(n, u, g, check)

    dead = find_dead(to_check)
    chans = [c for c in chans if c[1] not in dead]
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
