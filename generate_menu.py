#!/usr/bin/env python3
"""MSX menu.json автоматик генератори (DIYORBEK TV).

Плейлистлардан каналларни олиб, group-title бўйича алоҳида бўлимлар ясайди.
Ҳар бир бўлимда 12 тадан саҳифа, layout 0,r,6,1 / 6,r,6,1.

Ишлатиш (репозиторий илдизидан):
    python3 generate_menu.py msx/menu.json
"""
import json
import re
import sys
import urllib.request
from collections import OrderedDict

# Доим бор каналлар: (номи, линк, гуруҳ)
PINNED = [
    ("Макка ТВ", "https://win.holol.com/live/quran/playlist.m3u8", "Диний"),
    ("Мадина ТВ (24/7)", "https://win.holol.com/live/sunnah/playlist.m3u8", "Диний"),
]

# Плейлист манбалари: (йўл ёки URL, гуруҳ бўлмаса қўйиладиган ном)
SOURCES = [
    ("msx/channels.m3u", "Бошқа"),                                    # сизнинг файлингиз
    ("https://iptv-org.github.io/iptv/countries/uz.m3u", "Ўзбекистон"),  # керак бўлмаса ўчиринг
]

SKIP_MARKS = ("[Geo-blocked]", "[Not 24/7]")   # ишламайдиганлари
MAX_CHANNELS = 300
PER_PAGE = 12

HEAD = OrderedDict([
    ("name", "DIYORBEK TV"),
    ("version", "1.0.25"),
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


def collect():
    seen, chans = set(), []

    def add(n, u, g):
        if u in seen or ".m3u8" not in u.lower():
            return
        seen.add(u)
        chans.append((n, u, g))

    for n, u, g in PINNED:
        add(n, u, g)
    for url, default_group in SOURCES:
        try:
            items = parse_m3u(fetch(url), default_group)
        except Exception as e:
            print("ХАТО манба:", url, e, file=sys.stderr)
            continue
        for n, u, g in items:
            if any(m in n for m in SKIP_MARKS):
                continue
            add(n, u, g)
    return chans[:MAX_CHANNELS]


def build_pages(chans, title):
    pages = []
    for p in range(0, len(chans), PER_PAGE):
        items = []
        for i, (n, u) in enumerate(chans[p:p + PER_PAGE]):
            items.append(OrderedDict([
                ("type", "button"),
                ("layout", f"{(i % 2) * 6},{i // 2},6,1"),
                ("title", f"{p + i + 1}. {n}"),
                ("alignment", "left"),
                ("color", "msx-glass"),
                ("action", "video:" + u),
            ]))
        pages.append(OrderedDict([
            ("headline", f"{title} — Саҳифа {p // PER_PAGE + 1}"),
            ("items", items),
        ]))
    return pages


def build(chans):
    groups = OrderedDict()  # гуруҳлар биринчи пайдо бўлиш тартибида
    for n, u, g in chans:
        groups.setdefault(g, []).append((n, u))

    menu = [OrderedDict([
        ("label", f"{g} ({len(items)})"),
        ("data", OrderedDict([("pages", build_pages(items, g))])),
    ]) for g, items in groups.items()]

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
