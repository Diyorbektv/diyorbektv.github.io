#!/usr/bin/env python3
"""MSX каналлар рўйхати генератори (DIYORBEK TV — Папкали меню)."""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

IPTV = "https://raw.githubusercontent.com/Diyorbektv/iptv/master/streams"
STREAMS_API = "https://api.github.com/repos/Diyorbektv/iptv/contents/streams"

# Доим бор каналлар: (номи, линк, папка)
PINNED = [
    ("BIZ TV (TAS-IX)", "https://stream8.cinerama.uz/1211/tracks-v1a1/mono.m3u8", "Ўзбек ТВ"),
    ("BIZ Cinema HD", "https://fl.biztv.media/cinema_720_EMfSyXgoRdiIHgldXTZICucKTIeCKO/index.m3u8", "Ўзбек ТВ"),
    ("BIZ Music (TAS-IX)", "https://stream8.cinerama.uz/1212/tracks-v1a1/mono.m3u8", "Ўзбек ТВ"),
    ("Макка ТВ (Қуръон)", "https://cdn-globecast.akamaized.net/live/eds/saudi_quran/hls_roku/index.m3u8", "Ўзбек ТВ"),
    ("Мадина ТВ (Сунна)", "https://cdn-globecast.akamaized.net/live/eds/saudi_sunnah/hls_roku/index.m3u8", "Ўзбек ТВ"),
    ("Qazaqstan (1080p)", "https://vs137.vcdn.biz/6aa0d03eb8d337c5a12c8275477af53a_megogo/live/hls/b/700_2490_4000/u_sid/0/o/229009131/rsid/15fbd560-a86a-45ca-8058-baf9f5f61c8e/u_uid/0/u_vod/0/u_device/cms_webandroid/u_devicekey/_site_mobile/lip/45.80.208.174*asn/u_srvc/84416/u_did/web_MjE7M10AtBKsWN3CHzhzNBgiG7LkULPx/type.live/chunklist-sid8840242905769027046-b4000000.m3u8", "Ўзбек ТВ"),
]

SOURCES = [
    {"url": "msx/channels.m3u", "group": "Ўзбек ТВ", "auto": False, "limit": None},
    {"url": f"{IPTV}/uz.m3u", "group": "Ўзбек ТВ", "auto": True, "limit": None},
    {"url": f"{IPTV}/kg.m3u", "group": "Ўзбек ТВ", "auto": True, "limit": None},
    {"url": f"{IPTV}/ru.m3u", "group": "Рус ТВ", "auto": True, "limit": 180},
]

HIDE = [
    "Euronews", "Al Jazeera", "DW English", "BBC News",
    "WildEarth", "Tastemade", "B4U", "CGTN", "CCTV", "ARTE", "NHK",
]
HIDE_FILE = "msx/hide.txt"
BLOCK_WORDS = ("xxx", "adult", "porn", "erotic", "playboy", "18+")
SKIP_MARKS = ("[Geo-blocked]", "[Not 24/7]")

CHECK_ENABLED = os.environ.get("CHECK_CHANNELS", "1") != "0"
CHECK_TIMEOUT = 8
CHECK_WORKERS = 25
MIN_ALIVE_RATIO = 0.25

TITLE = "DIYORBEK TV"
VERSION = "2.0.0"
BACKGROUND = "https://diyorbektv.github.io/msx/bg.png"

GROUP_RE = re.compile(r'group-title="([^"]*)"')


def fetch(url):
    if not url.startswith("http"):
        with open(url, encoding="utf-8", errors="replace") as f:
            return f.read()
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def parse_m3u(text, default_group):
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


def fetch_all_setanta():
    """Diyorbektv/iptv ичидаги барча давлат файллардан Setanta каналларини йиғади."""
    found = []
    try:
        files = json.loads(fetch(STREAMS_API))
        m3u_urls = [f["download_url"] for f in files if f.get("name", "").endswith(".m3u")]
    except Exception as e:
        print("Setanta API хато:", e, file=sys.stderr)
        return found

    def scan_file(url):
        res = []
        try:
            country = url.rsplit("/", 1)[-1].replace(".m3u", "").upper()
            for n, u, _ in parse_m3u(fetch(url), "Setanta Спорт"):
                if "setanta" in n.lower():
                    label_name = n if country in n.upper() else f"{n} [{country}]"
                    res.append((label_name, u, "Setanta Спорт"))
        except Exception:
            pass
        return res

    with ThreadPoolExecutor(max_workers=15) as ex:
        for batch in ex.map(scan_file, m3u_urls):
            found.extend(batch)
    print(f"Барча давлатлардан топилган Setanta каналлари: {len(found)}")
    return found


def load_hide():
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
    name = re.sub(r"[\(\[].*?[\)\]]", "", name)
    return re.sub(r"[\W_]+", "", name.lower())


def is_alive(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=CHECK_TIMEOUT) as r:
            if r.status >= 400:
                return False
            head = r.read(2048).decode("utf-8", "replace")
            return "#EXTM3U" in head
    except urllib.error.HTTPError as e:
        return e.code in (401, 403, 451)
    except Exception:
        return False


def find_dead(urls):
    urls = list(urls)
    if not urls or not CHECK_ENABLED:
        return set()
    with ThreadPoolExecutor(max_workers=CHECK_WORKERS) as ex:
        results = list(ex.map(is_alive, urls))
    alive = sum(results)
    print(f"Текширилди: {len(urls)} канал, ишлайди: {alive}")
    if alive / len(urls) < MIN_ALIVE_RATIO:
        return set()
    return {u for u, ok in zip(urls, results) if not ok}


def collect():
    hide_words = [h.lower() for h in load_hide()]
    seen_urls, seen_names = set(), set()
    cands = []

    def add(idx, n, u, folder, auto):
        if u in seen_urls or ".m3u8" not in u.lower():
            return False
        if any(h in n.lower() for h in hide_words):
            return False
        if any(b in n.lower() for b in BLOCK_WORDS):
            return False
        key = norm(n)
        if auto and folder != "Setanta Спорт" and key and key in seen_names:
            return False
        seen_urls.add(u)
        seen_names.add(key)
        cands.append((idx, n, u, folder, auto))
        return True

    for n, u, folder in PINNED:
        add(-1, n, u, folder, False)

    for idx, src in enumerate(SOURCES):
        try:
            items = parse_m3u(fetch(src["url"]), src["group"])
        except Exception as e:
            print("ХАТО манба:", src["url"], e, file=sys.stderr)
            continue
        for n, u, g in items:
            if any(m in n for m in SKIP_MARKS):
                continue
            if any(b in g.lower() for b in BLOCK_WORDS):
                continue
            folder = "Setanta Спорт" if "setanta" in n.lower() else src["group"]
            add(idx, n, u, folder, src["auto"])

    for n, u, folder in fetch_all_setanta():
        if not any(m in n for m in SKIP_MARKS):
            add(-2, n, u, folder, True)

    dead = find_dead({u for _, _, u, _, auto in cands if auto})

    folders = OrderedDict([
        ("Ўзбек ТВ", []),
        ("Setanta Спорт", []),
        ("Рус ТВ", []),
    ])
    taken = {}
    for idx, n, u, folder, auto in cands:
        if u in dead:
            continue
        if idx >= 0:
            limit = SOURCES[idx]["limit"]
            if limit is not None and taken.get(idx, 0) >= limit:
                continue
            taken[idx] = taken.get(idx, 0) + 1
        folders.setdefault(folder, []).append((n, u))

    return folders


def build_menu(folders):
    """Чап томонда алоҳида папкалар, ичида пастга тушадиган 1 устунли рўйхат."""
    menu_items = []
    icons = {
        "Ўзбек ТВ": "live-tv",
        "Setanta Спорт": "sports-soccer",
        "Рус ТВ": "tv",
    }
    for folder_name, chans in folders.items():
        if not chans:
            continue
        list_items = [
            OrderedDict([
                ("id", f"{folder_name[:2]}_{i+1}"),
                ("type", "button"),
                ("layout", f"0,{i},12,1"),
                ("title", f"{i+1}. {n}"),
                ("alignment", "left"),
                ("color", "msx-glass"),
                ("action", "video:" + u),
            ])
            for i, (n, u) in enumerate(chans)
        ]
        menu_items.append(OrderedDict([
            ("icon", icons.get(folder_name, "folder")),
            ("label", f"{folder_name} ({len(chans)})"),
            ("data", OrderedDict([
                ("type", "list"),
                ("headline", f"{folder_name} — {len(chans)} канал"),
                ("items", list_items),
            ])),
        ]))

    return OrderedDict([
        ("type", "menu"),
        ("name", TITLE),
        ("version", VERSION),
        ("headline", TITLE),
        ("background", BACKGROUND),
        ("menu", menu_items),
    ])


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "menu.json"
    folders = collect()
    total = sum(len(v) for v in folders.values())
    if not total:
        sys.exit("Манбалардан канал олинмади — эски menu.json сақланди")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(build_menu(folders), f, ensure_ascii=False, indent=2)
    print(f"Жами {total} канал 3 та папкага ёзилди -> {out}")
