#!/usr/bin/env python3
"""MSX каналлар рўйхати генератори (DIYORBEK TV — Папкали меню, Setanta, YouTube Янгиликлар & Футбол)."""
import json
import os
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

IPTV = "https://raw.githubusercontent.com/Diyorbektv/iptv/master/streams"
STREAMS_API = "https://api.github.com/repos/Diyorbektv/iptv/contents/streams"
BASE_URL = "https://diyorbektv.github.io/msx"

# Доим бор каналлар: (номи, линк, папка, лого_линк)
PINNED = [
    ("BIZ TV (TAS-IX)", "https://stream8.cinerama.uz/1211/tracks-v1a1/mono.m3u8", "Ўзбек ТВ", ""),
    ("BIZ Cinema HD", "https://fl.biztv.media/cinema_720_EMfSyXgoRdiIHgldXTZICucKTIeCKO/index.m3u8", "Ўзбек ТВ", ""),
    ("BIZ Music (TAS-IX)", "https://stream8.cinerama.uz/1212/tracks-v1a1/mono.m3u8", "Ўзбек ТВ", ""),
    ("Макка ТВ (Қуръон)", "https://cdn-globecast.akamaized.net/live/eds/saudi_quran/hls_roku/index.m3u8", "Ўзбек ТВ", ""),
    ("Мадина ТВ (Сунна)", "https://cdn-globecast.akamaized.net/live/eds/saudi_sunnah/hls_roku/index.m3u8", "Ўзбек ТВ", ""),
    ("Qazaqstan (1080p)", "https://vs137.vcdn.biz/6aa0d03eb8d337c5a12c8275477af53a_megogo/live/hls/b/700_2490_4000/u_sid/0/o/229009131/rsid/15fbd560-a86a-45ca-8058-baf9f5f61c8e/u_uid/0/u_vod/0/u_device/cms_webandroid/u_devicekey/_site_mobile/lip/45.80.208.174*asn/u_srvc/84416/u_did/web_MjE7M10AtBKsWN3CHzhzNBgiG7LkULPx/type.live/chunklist-sid8840242905769027046-b4000000.m3u8", "Ўзбек ТВ", ""),
]

# Қўшимча очиқ IPTV манбалар (Setanta ва спорт каналларини кўпроқ йиғиш учун)
EXTRA_SPORTS_M3U = [
    "https://iptv-org.github.io/iptv/categories/sports.m3u",
    "https://iptv-org.github.io/iptv/countries/ua.m3u",
    "https://iptv-org.github.io/iptv/countries/kz.m3u",
    "https://iptv-org.github.io/iptv/countries/ge.m3u",
    "https://iptv-org.github.io/iptv/countries/md.m3u",
]

# Setanta Спорт папкасига тушадиган устувор давлат кодлари (Ўзбек, Рус, Украина, Европа/МДҲ)
SETANTA_PRIORITY = ["UZ", "RU", "UA", "KZ", "KG", "TJ", "GE", "MD", "AZ", "BY", "LT", "LV", "EE", "IE", "UK", "EU"]

# YouTube саҳифалари учун каналлар рўйхати (RSS орқали API калитсиз ишлайди)
YT_NEWS_CHANNELS = [
    ("Kun.uz", "UCVPst_iSyaVYpuOP4ogRhlw"),
    ("Kun.uz News", "UC8PzWiXm2M8mTTMi4Jq-wKQ"),
]

YT_FOOTBALL_CHANNELS = [
    ("Championat.asia", "UCZM-BXS5DOWUWDDwoS22_qw"),
    ("Setanta Sports Extra (UZ)", "UCymd_e-N67UbbOZX4mtZCAQ"),
    ("Okko Спорт", "UChy3QOSo02flf8Ztq_R8q3A"),
    ("Матч ТВ", "UCtetJiD_llxdGL4Uh5-Oe2w"),
]

SOURCES = [
    {"url": "msx/channels.m3u", "group": "Ўзбек ТВ", "auto": False, "limit": None},
    {"url": f"{IPTV}/uz.m3u", "group": "Ўзбек ТВ", "auto": True, "limit": None},
    {"url": f"{IPTV}/kg.m3u", "group": "Ўзбек ТВ", "auto": True, "limit": None},
    {"url": f"{IPTV}/ru.m3u", "group": "Рус ТВ", "auto": True, "limit": 180},
    {"url": f"{IPTV}/ua.m3u", "group": "Украина ТВ", "auto": True, "limit": 80},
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
VERSION = "2.3.0"
BACKGROUND = "https://diyorbektv.github.io/msx/bg.png"

GROUP_RE = re.compile(r'group-title="([^"]*)"')
LOGO_RE = re.compile(r'tvg-logo="([^"]*)"')


def fetch(url):
    if not url.startswith("http"):
        with open(url, encoding="utf-8", errors="replace") as f:
            return f.read()
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def parse_m3u(text, default_group):
    out, name, group, logo = [], None, default_group, ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#EXTINF"):
            name = line.rsplit(",", 1)[-1].strip()
            mg = GROUP_RE.search(line)
            group = mg.group(1).strip() if mg and mg.group(1).strip() else default_group
            ml = LOGO_RE.search(line)
            logo = ml.group(1).strip() if ml and ml.group(1).strip().startswith("http") else ""
        elif line and not line.startswith("#") and name:
            out.append((name, line, group, logo))
            name, group, logo = None, default_group, ""
    return out


def is_setanta_or_top_sport(name):
    low = name.lower()
    if "setanta" in low:
        return True
    # Русча, ўзбекча, украинча ва Европа топ спорт каналлари
    sport_keys = ("сетанта", "спорт тв", "sport tv", "futbol tv", "футбол", "eurosport", "евроспорт", "megogo футбол", "упл тв", "upl tv")
    return any(k in low for k in sport_keys)


def fetch_all_setanta():
    """Барча давлат файллардан Setanta ва спорт каналларини йиғади (Ўзбек, Рус, Украина, Европа)."""
    found = []
    m3u_urls = list(EXTRA_SPORTS_M3U)
    try:
        files = json.loads(fetch(STREAMS_API))
        m3u_urls.extend([f["download_url"] for f in files if f.get("name", "").endswith(".m3u")])
    except Exception as e:
        print("Setanta API хато:", e, file=sys.stderr)

    def scan_file(url):
        res = []
        try:
            raw_tag = url.rsplit("/", 1)[-1].replace(".m3u", "").upper()
            tag = "SPORT" if raw_tag == "SPORTS" else raw_tag
            for n, u, _, logo in parse_m3u(fetch(url), "Setanta Спорт"):
                if is_setanta_or_top_sport(n):
                    label_name = n if f"[{tag}]" in n.upper() or tag in n.upper() else f"{n} [{tag}]"
                    res.append((label_name, u, "Setanta Спорт", logo, tag))
        except Exception:
            pass
        return res

    with ThreadPoolExecutor(max_workers=15) as ex:
        for batch in ex.map(scan_file, m3u_urls):
            found.extend(batch)

    # Ўзбек, Рус, Украина ва Европа каналларини рўйхат бошига чиқариш
    def sort_key(item):
        name, _, _, _, tag = item
        is_set = 0 if ("setanta" in name.lower() or "сетанта" in name.lower()) else 1
        prio = SETANTA_PRIORITY.index(tag) if tag in SETANTA_PRIORITY else 99
        return (is_set, prio, name.lower())

    found.sort(key=sort_key)
    print(f"Жами топилган Setanta ва спорт каналлари: {len(found)}")
    return [(n, u, f, l) for n, u, f, l, _ in found]


def fetch_youtube_feed(channels, limit_per_channel=12):
    """YouTube RSS лентасидан энг сўнгги видеоларни API калитсиз йиғади."""
    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "yt": "http://www.youtube.com/xml/schemas/2015",
        "media": "http://search.yahoo.com/mrss/",
    }
    videos = []

    def load_one(ch_info):
        ch_name, ch_id = ch_info
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={ch_id}"
        res = []
        try:
            xml_text = fetch(url)
            root = ET.fromstring(xml_text)
            for entry in root.findall("atom:entry", ns)[:limit_per_channel]:
                vid_el = entry.find("yt:videoId", ns)
                title_el = entry.find("atom:title", ns)
                pub_el = entry.find("atom:published", ns)
                if vid_el is None or title_el is None:
                    continue
                vid = vid_el.text.strip()
                title = title_el.text.strip()
                date_str = pub_el.text[:10] if pub_el is not None and pub_el.text else ""
                thumb = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
                res.append((date_str, title, ch_name, vid, thumb))
        except Exception as e:
            print(f"YouTube RSS хато ({ch_name}):", e, file=sys.stderr)
        return res

    with ThreadPoolExecutor(max_workers=8) as ex:
        for batch in ex.map(load_one, channels):
            videos.extend(batch)

    # Энг янги сана бўйича тепага саралаш
    videos.sort(key=lambda x: x[0], reverse=True)
    return videos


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

    def add(idx, n, u, folder, logo, auto):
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
        cands.append((idx, n, u, folder, logo, auto))
        return True

    for n, u, folder, logo in PINNED:
        add(-1, n, u, folder, logo, False)

    for idx, src in enumerate(SOURCES):
        try:
            items = parse_m3u(fetch(src["url"]), src["group"])
        except Exception as e:
            print("ХАТО манба:", src["url"], e, file=sys.stderr)
            continue
        for n, u, g, logo in items:
            if any(m in n for m in SKIP_MARKS):
                continue
            if any(b in g.lower() for b in BLOCK_WORDS):
                continue
            folder = "Setanta Спорт" if is_setanta_or_top_sport(n) else src["group"]
            add(idx, n, u, folder, logo, src["auto"])

    for n, u, folder, logo in fetch_all_setanta():
        if not any(m in n for m in SKIP_MARKS):
            add(-2, n, u, folder, logo, True)

    # Setanta Спорт каналларини сервердан ўчириб юбормаслик учун текширувдан чиқарамиз
    dead = find_dead({u for _, _, u, folder, _, auto in cands if auto and folder != "Setanta Спорт"})

    folders = OrderedDict([
        ("Ўзбек ТВ", []),
        ("Setanta Спорт", []),
        ("Рус ТВ", []),
        ("Украина ТВ", []),
    ])
    taken = {}
    for idx, n, u, folder, logo, auto in cands:
        if u in dead:
            continue
        if idx >= 0:
            limit = SOURCES[idx]["limit"]
            if limit is not None and taken.get(idx, 0) >= limit:
                continue
            taken[idx] = taken.get(idx, 0) + 1
        folders.setdefault(folder, []).append((n, u, logo))

    return folders


def make_item(item_id, title, url, logo=""):
    item = OrderedDict([
        ("id", item_id),
        ("title", title),
        ("action", "video:" + url),
    ])
    if logo:
        item["image"] = logo
    else:
        item["icon"] = "live-tv"
    return item


def build_page_json(headline, items, is_search=False, is_youtube=False):
    if is_youtube:
        template = OrderedDict([
            ("type", "separate"),
            ("layout", "0,0,4,3"),
            ("color", "msx-glass"),
            ("imageFiller", "cover"),
        ])
    else:
        template = OrderedDict([
            ("type", "button"),
            ("layout", "0,0,12,1"),
            ("alignment", "left"),
            ("imageFiller", "height-left"),
            ("color", "msx-glass"),
        ])

    page = OrderedDict([
        ("type", "pages"),
        ("headline", headline),
        ("template", template),
        ("items", items),
    ])
    if is_search:
        page["dictionary"] = "https://msx.benzac.de/interaction/dictionary.json"
    return page


def build_all(folders, out_dir):
    """Асосий menu.json ва ҳар бир папка (ТВ + YouTube Янгиликлар & Футбол) учун алоҳида JSON яратади."""
    os.makedirs(out_dir, exist_ok=True)
    menu_items = []
    all_search_items = []

    folder_meta = {
        "Ўзбек ТВ": ("live-tv", "uzbek.json"),
        "Setanta Спорт": ("sports-soccer", "setanta.json"),
        "Рус ТВ": ("tv", "russian.json"),
        "Украина ТВ": ("tv", "ukrainian.json"),
    }

    for folder_name, chans in folders.items():
        if not chans:
            continue
        icon, filename = folder_meta.get(folder_name, ("folder", f"{norm(folder_name)}.json"))
        list_items = []
        for i, (n, u, logo) in enumerate(chans):
            list_items.append(make_item(f"{filename[:2]}_{i+1}", f"{i+1}. {n}", u, logo))
            all_search_items.append(make_item(f"srch_{len(all_search_items)+1}", f"{n} ({folder_name})", u, logo))

        page_data = build_page_json(f"{folder_name} — {len(chans)} канал", list_items)
        with open(os.path.join(out_dir, filename), "w", encoding="utf-8") as f:
            json.dump(page_data, f, ensure_ascii=False, indent=2)

        menu_items.append(OrderedDict([
            ("type", "button"),
            ("icon", icon),
            ("label", f"{folder_name} ({len(chans)})"),
            ("data", f"content:{BASE_URL}/{filename}"),
        ]))

    # YouTube Янгиликлар саҳифаси
    yt_news = fetch_youtube_feed(YT_NEWS_CHANNELS, limit_per_channel=12)
    if yt_news:
        news_items = [
            OrderedDict([
                ("id", f"yt_news_{i+1}"),
                ("title", title),
                ("label", f"{ch_name} • {date_str}"),
                ("image", thumb),
                ("action", f"video:plugin:http://msx.benzac.de/plugins/youtube.html?id={vid}"),
            ])
            for i, (date_str, title, ch_name, vid, thumb) in enumerate(yt_news)
        ]
        with open(os.path.join(out_dir, "yt_news.json"), "w", encoding="utf-8") as f:
            json.dump(build_page_json("Янгиликлар (YouTube)", news_items, is_youtube=True), f, ensure_ascii=False, indent=2)
        menu_items.append(OrderedDict([
            ("type", "button"),
            ("icon", "article"),
            ("label", f"Янгиликлар ({len(news_items)})"),
            ("data", f"content:{BASE_URL}/yt_news.json"),
        ]))

    # YouTube Футбол янгиликлари ва шарҳлар саҳифаси
    yt_football = fetch_youtube_feed(YT_FOOTBALL_CHANNELS, limit_per_channel=10)
    if yt_football:
        fb_items = [
            OrderedDict([
                ("id", f"yt_fb_{i+1}"),
                ("title", title),
                ("label", f"{ch_name} • {date_str}"),
                ("image", thumb),
                ("action", f"video:plugin:http://msx.benzac.de/plugins/youtube.html?id={vid}"),
            ])
            for i, (date_str, title, ch_name, vid, thumb) in enumerate(yt_football)
        ]
        with open(os.path.join(out_dir, "yt_football.json"), "w", encoding="utf-8") as f:
            json.dump(build_page_json("Футбол янгиликлари (YouTube)", fb_items, is_youtube=True), f, ensure_ascii=False, indent=2)
        menu_items.append(OrderedDict([
            ("type", "button"),
            ("icon", "sports-soccer"),
            ("label", f"Футбол янгиликлари ({len(fb_items)})"),
            ("data", f"content:{BASE_URL}/yt_football.json"),
        ]))

    # Қидирув (Search) бўлими
    if all_search_items:
        search_data = build_page_json("Барча каналлардан қидириш", all_search_items, is_search=True)
        with open(os.path.join(out_dir, "search.json"), "w", encoding="utf-8") as f:
            json.dump(search_data, f, ensure_ascii=False, indent=2)

        menu_items.append(OrderedDict([
            ("type", "button"),
            ("icon", "search"),
            ("label", "Қидирув"),
            ("data", f"content:{BASE_URL}/search.json"),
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
    out = sys.argv[1] if len(sys.argv) > 1 else "msx/menu.json"
    out_dir = os.path.dirname(out) or "msx"
    folders = collect()
    total = sum(len(v) for v in folders.values())
    if not total:
        sys.exit("Манбалардан канал олинмади — эски menu.json сақланди")
    menu_obj = build_all(folders, out_dir)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(menu_obj, f, ensure_ascii=False, indent=2)
    print(f"Жами {total} ТВ канал + YouTube янгиликлар ва футбол саҳифалари ёзилди -> {out_dir}/")
