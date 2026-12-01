#!/usr/bin/env python3
"""MSX каналлар рўйхати генератори (DIYORBEK TV v2.0.2 — Бир файлли MSX стандарти)."""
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

# Доим бор каналлар: (номи, линк, папка, лого_линк)
PINNED = [
    ("BIZ TV (TAS-IX)", "https://stream8.cinerama.uz/1211/tracks-v1a1/mono.m3u8", "Ўзбек ТВ", ""),
    ("BIZ Cinema HD", "https://fl.biztv.media/cinema_720_EMfSyXgoRdiIHgldXTZICucKTIeCKO/index.m3u8", "Ўзбек ТВ", ""),
    ("BIZ Music (TAS-IX)", "https://stream8.cinerama.uz/1212/tracks-v1a1/mono.m3u8", "Ўзбек ТВ", ""),
    ("Макка ТВ (Қуръон)", "https://cdn-globecast.akamaized.net/live/eds/saudi_quran/hls_roku/index.m3u8", "Ўзбек ТВ", ""),
    ("Мадина ТВ (Сунна)", "https://cdn-globecast.akamaized.net/live/eds/saudi_sunnah/hls_roku/index.m3u8", "Ўзбек ТВ", ""),
    ("Qazaqstan (1080p)", "https://vs137.vcdn.biz/6aa0d03eb8d337c5a12c8275477af53a_megogo/live/hls/b/700_2490_4000/u_sid/0/o/229009131/rsid/15fbd560-a86a-45ca-8058-baf9f5f61c8e/u_uid/0/u_vod/0/u_device/cms_webandroid/u_devicekey/_site_mobile/lip/45.80.208.174*asn/u_srvc/84416/u_did/web_MjE7M10AtBKsWN3CHzhzNBgiG7LkULPx/type.live/chunklist-sid8840242905769027046-b4000000.m3u8", "Ўзбек ТВ", ""),
]

SOURCES = [
    {"url": "msx/channels.m3u", "group": "Ўзбек ТВ", "auto": False, "limit": None},
    {"url": f"{IPTV}/uz.m3u", "group": "Ўзбек ТВ", "auto": True, "limit": None},
    {"url": f"{IPTV}/kg.m3u", "group": "Ўзбек ТВ", "auto": True, "limit": None},
    {"url": f"{IPTV}/ru.m3u", "group": "Рус ТВ", "auto": True, "limit": 180},
    {"url": f"{IPTV}/ua.m3u", "group": "Украина ТВ", "auto": True, "limit": 80},
]

# YouTube RSS каналлар
YT_NEWS_CHANNELS = [
    ("Kun.uz", "UC8PzWiXm2M8mTTMi4Jq-wKQ"),
    ("Daryo.uz", "UCm45g54261k9_pC2b8uR9gA"),
    ("Qalampir.uz", "UC_3T_tB3c_M3H4R2i4m1x_A"),
]

YT_FOOTBALL_CHANNELS = [
    ("Championat.asia", "UCZM-BXS5DOWUWDDwoS22_qw"),
    ("Setanta Sports Extra", "UCymd_e-N67UbbOZX4mtZCAQ"),
    ("Матч ТВ", "UCtetJiD_llxdGL4Uh5-Oe2w"),
]

HIDE = [
    "Euronews", "Al Jazeera", "DW English", "BBC News",
    "WildEarth", "Tastemade", "B4U", "CGTN", "CCTV", "ARTE", "NHK",
]
HIDE_FILE = "msx/hide.txt"
BLOCK_WORDS = ("xxx", "adult", "porn", "erotic", "playboy", "18+")
SKIP_MARKS = ("[Geo-blocked]", "[Not 24/7]")
SPORT_KEYWORDS = ("setanta", "сетанта", "eurosport", "megogo футбол", "упл тв", "futbol tv", "sport", "спорт")

CHECK_ENABLED = os.environ.get("CHECK_CHANNELS", "1") != "0"
CHECK_TIMEOUT = 8
CHECK_WORKERS = 25
MIN_ALIVE_RATIO = 0.25

TITLE = "DIYORBEK TV"
VERSION = "2.0.2"
BACKGROUND = "https://diyorbektv.github.io/msx/bg.png"

GROUP_RE = re.compile(r'group-title="([^"]*)"')
LOGO_RE = re.compile(r'tvg-logo="([^"]*)"')


def fetch(url):
    if not url.startswith("http"):
        with open(url, encoding="utf-8", errors="replace") as f:
            return f.read()
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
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


def fetch_all_sports():
    """Барча давлат файллардан Setanta ва топ спорт каналларини йиғади."""
    found = []
    try:
        files = json.loads(fetch(STREAMS_API))
        m3u_urls = [f["download_url"] for f in files if f.get("name", "").endswith(".m3u")]
    except Exception as e:
        print("Sports API хато:", e, file=sys.stderr)
        return found

    priority_countries = {"UZ": 0, "RU": 1, "UA": 2, "KZ": 3, "GE": 4, "MD": 5, "BY": 6}

    def scan_file(url):
        res = []
        try:
            country = url.rsplit("/", 1)[-1].replace(".m3u", "").upper()
            for n, u, _, logo in parse_m3u(fetch(url), "Setanta Спорт"):
                low = n.lower()
                if "setanta" in low or "сетанта" in low or (country in ("UZ", "UA", "RU", "KZ") and any(k in low for k in SPORT_KEYWORDS)):
                    label_name = n if country in n.upper() else f"{n} [{country}]"
                    prio = 0 if ("setanta" in low or "сетанта" in low) else 10
                    c_prio = priority_countries.get(country, 99)
                    res.append((prio, c_prio, label_name, u, logo))
        except Exception:
            pass
        return res

    with ThreadPoolExecutor(max_workers=15) as ex:
        for batch in ex.map(scan_file, m3u_urls):
            found.extend(batch)

    found.sort(key=lambda x: (x[0], x[1], x[2]))
    print(f"Топилган Setanta ва спорт каналлари: {len(found)}")
    return [(n, u, "Setanta Спорт", logo) for _, _, n, u, logo in found]


def fetch_youtube_rss(channels, limit_per_channel=12):
    """YouTube каналларнинг RSS лентасидан сўнгги видеоларни олади."""
    videos = []
    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "yt": "http://www.youtube.com/xml/schemas/2015",
        "media": "http://search.yahoo.com/mrss/",
    }

    def get_feed(ch_info):
        ch_name, ch_id = ch_info
        items = []
        try:
            xml_data = fetch(f"https://www.youtube.com/feeds/videos.xml?channel_id={ch_id}")
            root = ET.fromstring(xml_data)
            for entry in root.findall("atom:entry", ns)[:limit_per_channel]:
                vid_el = entry.find("yt:videoId", ns)
                title_el = entry.find("atom:title", ns)
                if vid_el is not None and title_el is not None:
                    vid = vid_el.text.strip()
                    title = title_el.text.strip()
                    thumb = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
                    items.append((f"{title} ({ch_name})", vid, thumb))
        except Exception as e:
            print(f"YouTube RSS хато ({ch_name}):", e, file=sys.stderr)
        return items

    with ThreadPoolExecutor(max_workers=6) as ex:
        for batch in ex.map(get_feed, channels):
            videos.extend(batch)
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

    for n, u, folder, logo in fetch_all_sports():
        if not any(m in n for m in SKIP_MARKS):
            add(-2, n, u, folder, logo, False)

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
            low = n.lower()
            folder = "Setanta Спорт" if ("setanta" in low or "сетанта" in low) else src["group"]
            add(idx, n, u, folder, logo, src["auto"])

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


def make_channel_item(item_id, title, url, logo=""):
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


def make_yt_item(item_id, title, video_id, thumb):
    return OrderedDict([
        ("id", item_id),
        ("title", title),
        ("image", thumb),
        ("action", f"video:plugin:http://msx.benzac.de/plugins/youtube.html?id={video_id}"),
    ])


def build_menu(folders):
    """Барча папкалар ва YouTube бўлимлари битта MSX menu.json ичида."""
    menu_items = []
    all_search_items = []
    icons = {
        "Ўзбек ТВ": "live-tv",
        "Setanta Спорт": "sports-soccer",
        "Рус ТВ": "tv",
        "Украина ТВ": "tv",
    }

    for folder_name, chans in folders.items():
        if not chans:
            continue
        list_items = []
        for i, (n, u, logo) in enumerate(chans):
            list_items.append(make_channel_item(f"{folder_name[:2]}_{i+1}", f"{i+1}. {n}", u, logo))
            all_search_items.append(make_channel_item(f"srch_{len(all_search_items)+1}", f"{n} ({folder_name})", u, logo))

        menu_items.append(OrderedDict([
            ("type", "button"),
            ("icon", icons.get(folder_name, "folder")),
            ("label", f"{folder_name} ({len(chans)})"),
            ("data", OrderedDict([
                ("type", "pages"),
                ("headline", f"{folder_name} — {len(chans)} канал"),
                ("template", OrderedDict([
                    ("type", "button"),
                    ("layout", "0,0,12,1"),
                    ("alignment", "left"),
                    ("imageFiller", "height-left"),
                    ("color", "msx-glass"),
                ])),
                ("items", list_items),
            ])),
        ]))

    # YouTube Янгиликлар
    yt_news = fetch_youtube_rss(YT_NEWS_CHANNELS, limit_per_channel=10)
    if yt_news:
        news_items = [make_yt_item(f"ytn_{i+1}", t, vid, th) for i, (t, vid, th) in enumerate(yt_news)]
        menu_items.append(OrderedDict([
            ("type", "button"),
            ("icon", "newspaper"),
            ("label", f"Янгиликлар ({len(news_items)})"),
            ("data", OrderedDict([
                ("type", "pages"),
                ("headline", "YouTube — Сўнгги янгиликлар"),
                ("template", OrderedDict([
                    ("type", "separate"),
                    ("layout", "0,0,4,3"),
                    ("imageFiller", "cover"),
                    ("color", "msx-glass"),
                ])),
                ("items", news_items),
            ])),
        ]))

    # YouTube Футбол янгиликлари
    yt_foot = fetch_youtube_rss(YT_FOOTBALL_CHANNELS, limit_per_channel=12)
    if yt_foot:
        foot_items = [make_yt_item(f"ytf_{i+1}", t, vid, th) for i, (t, vid, th) in enumerate(yt_foot)]
        menu_items.append(OrderedDict([
            ("type", "button"),
            ("icon", "sports-soccer"),
            ("label", f"Футбол янгиликлари ({len(foot_items)})"),
            ("data", OrderedDict([
                ("type", "pages"),
                ("headline", "YouTube — Футбол янгиликлари ва шарҳлар"),
                ("template", OrderedDict([
                    ("type", "separate"),
                    ("layout", "0,0,4,3"),
                    ("imageFiller", "cover"),
                    ("color", "msx-glass"),
                ])),
                ("items", foot_items),
            ])),
        ]))

    # Қидирув
    if all_search_items:
        menu_items.append(OrderedDict([
            ("type", "button"),
            ("icon", "search"),
            ("label", "Қидирув"),
            ("data", OrderedDict([
                ("type", "pages"),
                ("headline", "Барча каналлардан қидириш"),
                ("dictionary", "https://msx.benzac.de/interaction/dictionary.json"),
                ("template", OrderedDict([
                    ("type", "button"),
                    ("layout", "0,0,12,1"),
                    ("alignment", "left"),
                    ("imageFiller", "height-left"),
                    ("color", "msx-glass"),
                ])),
                ("items", all_search_items),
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
    out = sys.argv[1] if len(sys.argv) > 1 else "msx/menu.json"
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    folders = collect()
    total = sum(len(v) for v in folders.values())
    if not total:
        sys.exit("Манбалардан канал олинмади — эски menu.json сақланди")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(build_menu(folders), f, ensure_ascii=False, indent=2)
    print(f"Жами {total} канал + YouTube бўлимлари ёзилди -> {out}")
