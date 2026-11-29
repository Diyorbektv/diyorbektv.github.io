import os
import re
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor

TITLE = "DIYORBEK TV"
PER_PAGE = 10
BASE_URL = "https://diyorbektv.github.io"

PINNED = [
    {"label": "BIZ TV (TAS-IX)", "action": "video:https://stream8.cinerama.uz/1211/tracks-v1a1/playlist.m3u8"},
    {"label": "BIZ Music (TAS-IX)", "action": "video:https://fl.biztv.media/bizmusic_720_EMfSyXgoRdiIHgldXTZICucKTIeCKO/index.m3u8"}
]

SOURCES = [
    {"url": "https://iptv-org.github.io/iptv/countries/uz.m3u", "limit": None},
    {"url": "https://iptv-org.github.io/iptv/languages/uzb.m3u", "limit": None},
    {"url": "https://iptv-org.github.io/iptv/countries/kg.m3u", "limit": None},
    {"url": "https://iptv-org.github.io/iptv/languages/kir.m3u", "limit": None},
    {"url": "https://iptv-org.github.io/iptv/languages/rus.m3u", "limit": None}
]

BLOCK_WORDS = (
    "xxx", "adult", "porn", "erotic", "playboy", "18+", "sexy", "nude",
    "night", "brazzers", "hustler", "penthouse", "vivid", "эротика",
    "секс", "ночной", "для взрослых", "клубничка", "интим", "беҳаё", "шаҳвоний"
)

KINO_WORDS = ("кино", "синема", "cinema", "фильм", "сериал", "дом кино", "кинохит", "кинопремьера", "мосфильм")

def get_html_pages():
    pages = []
    for root, dirs, files in os.walk("."):
        dirs[:] = [d for d in dirs if d not in (".git", ".github", "msx")]
        for f in sorted(files):
            if f.endswith(".html") and f != "index.html":
                rel_path = os.path.relpath(os.path.join(root, f), ".").replace("\\", "/")
                title = f.replace(".html", "").capitalize()
                try:
                    with open(os.path.join(root, f), "r", encoding="utf-8", errors="ignore") as fp:
                        m = re.search(r"<title>(.*?)</title>", fp.read(), re.I | re.S)
                        if m and m.group(1).strip():
                            title = m.group(1).strip()
                except Exception:
                    pass
                pages.append({"label": title, "action": "web:" + BASE_URL + "/" + rel_path})
    return pages

def load_hide():
    hide = set()
    if os.path.exists("msx/hide.txt"):
        with open("msx/hide.txt", "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                s = line.strip().lower()
                if s and not s.startswith("#"):
                    hide.add(s)
    return hide

def parse_m3u(text):
    items = []
    name = ""
    group = ""
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("#EXTINF"):
            g = re.search(r'group-title="([^"]*)"', line)
            group = g.group(1).lower() if g else ""
            name = line.split(",")[-1].strip()
        elif not line.startswith("#") and line.startswith("http"):
            if name:
                items.append({"label": name, "url": line, "group": group})
            name = ""
            group = ""
    return items

def check_stream(item):
    try:
        req = urllib.request.Request(item["url"], headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=4) as r:
            if r.status in (200, 206):
                return item
    except Exception:
        pass
    return None

def main():
    hide = load_hide()
    seen_urls = set()
    seen_names = set()
    final_items = []

    for p in get_html_pages():
        final_items.append({"label": p["label"], "action": p["action"]})

    for p in PINNED:
        final_items.append({"label": p["label"], "action": p["action"]})
        seen_names.add(p["label"].lower())

    if os.path.exists("msx/channels.m3u"):
        with open("msx/channels.m3u", "r", encoding="utf-8", errors="ignore") as f:
            for it in parse_m3u(f.read()):
                low = it["label"].lower()
                if any(w in low or w in it["group"] for w in BLOCK_WORDS) or low in hide:
                    continue
                if it["url"] not in seen_urls and low not in seen_names:
                    seen_urls.add(it["url"])
                    seen_names.add(low)
                    final_items.append({"label": it["label"], "action": "video:" + it["url"]})

    candidates = []
    for src in SOURCES:
        try:
            req = urllib.request.Request(src["url"], headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as r:
                raw = r.read().decode("utf-8", errors="ignore")
            parsed = parse_m3u(raw)
            count = 0
            for it in parsed:
                low = it["label"].lower()
                if any(w in low or w in it["group"] for w in BLOCK_WORDS) or low in hide:
                    continue
                if it["url"] not in seen_urls and low not in seen_names:
                    seen_urls.add(it["url"])
                    seen_names.add(low)
                    candidates.append(it)
                    count += 1
                    if src["limit"] and count >= src["limit"]:
                        break
        except Exception:
            pass

    with ThreadPoolExecutor(max_workers=25) as ex:
        working = [x for x in ex.map(check_stream, candidates) if x]

    kino_list = [x for x in working if any(k in x["label"].lower() or k in x["group"] for k in KINO_WORDS)]
    other_list = [x for x in working if x not in kino_list]

    for it in kino_list + other_list:
        final_items.append({"label": it["label"], "action": "video:" + it["url"]})

    menu = []
    for i in range(0, len(final_items), PER_PAGE):
        chunk = final_items[i:i + PER_PAGE]
        page_num = (i // PER_PAGE) + 1
        menu.append({
            "title": f"{TITLE} ({page_num})",
            "items": [{"label": x["label"], "action": x["action"]} for x in chunk]
        })

    os.makedirs("msx", exist_ok=True)
    with open("msx/menu.json", "w", encoding="utf-8") as f:
        json.dump({"headline": TITLE, "menu": menu}, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
