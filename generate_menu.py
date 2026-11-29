import os
import re
import json
import urllib.request
import ssl

SITE_URL = "https://diyorbektv.github.io"
TITLE = "DIYORBEK TV"
PER_PAGE = 10

PINNED = [
    ("BIZ TV (TAS-IX)", "https://stream8.cinerama.uz/1211/tracks-v1a1/playlist.m3u8"),
    ("BIZ Cinema HD", "https://fl.biztv.media/cinema_720_EMfSyXgoRdiIHgldXTZICucKTIeCKO/index.m3u8"),
    ("BIZ Music (TAS-IX)", "https://stream8.cinerama.uz/1212/tracks-v1a1/playlist.m3u8"),
]

SOURCES = [
    {"url": "https://iptv-org.github.io/iptv/countries/uz.m3u", "group": "O'zbekiston", "limit": None},
    {"url": "https://iptv-org.github.io/iptv/languages/uzb.m3u", "group": "O'zbekiston", "limit": None},
    {"url": "https://iptv-org.github.io/iptv/countries/kg.m3u", "group": "Qirg'iziston", "limit": None},
    {"url": "https://iptv-org.github.io/iptv/languages/kir.m3u", "group": "Qirg'iziston", "limit": None},
    {"url": "https://iptv-org.github.io/iptv/languages/rus.m3u", "group": "Rossiya", "limit": None},
]

BLOCK_WORDS = (
    "xxx", "adult", "porn", "erotic", "playboy", "18+", "sexy", "nude",
    "night", "brazzers", "hustler", "penthouse", "vivid",
    "эротика", "секс", "ночной", "для взрослых", "клубничка", "интим",
    "беҳаё", "шаҳвоний"
)

KINO_WORDS = (
    "кино", "синема", "cinema", "фильм", "сериал", "дом кино",
    "кинохит", "кинопремьера", "мосфильм", "tv1000", "viju", "премьера"
)

def is_blocked(text):
    t = text.lower()
    return any(w in t for w in BLOCK_WORDS)

def is_kino(text):
    t = text.lower()
    return any(w in t for w in KINO_WORDS)

def load_hide():
    hide_path = os.path.join("msx", "hide.txt")
    if not os.path.exists(hide_path):
        return set()
    with open(hide_path, "r", encoding="utf-8") as f:
        return {line.strip().lower() for line in f if line.strip() and not line.startswith("#")}

def scan_html_apps():
    apps = []
    ignore_dirs = {".git", ".github", "msx", "generated", "temp", "__pycache__"}
    for root, dirs, files in os.walk("."):
        dirs[:] = [d for d in dirs if d not in ignore_dirs and not d.startswith(".")]
        for fname in sorted(files):
            if fname.lower().endswith(".html") and fname.lower() != "index.html":
                full_path = os.path.join(root, fname)
                rel_path = os.path.relpath(full_path, ".").replace("\\", "/")
                title = os.path.splitext(fname)[0].capitalize()
                try:
                    with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                        content = f.read(4096)
                        m = re.search(r"<title>(.*?)</title>", content, re.IGNORECASE | re.DOTALL)
                        if m and m.group(1).strip():
                            title = m.group(1).strip()
                except Exception:
                    pass
                url = f"web:{SITE_URL}/{rel_path}"
                apps.append((title, url, "Ilovalar"))
    return apps

def parse_m3u_text(text, default_group="Boshqa"):
    items = []
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    cur_name = None
    cur_group = default_group
    for line in lines:
        if line.startswith("#EXTINF"):
            g_match = re.search(r'group-title="([^"]*)"', line)
            cur_group = g_match.group(1).strip() if g_match and g_match.group(1).strip() else default_group
            parts = line.split(",", 1)
            cur_name = parts[1].strip() if len(parts) > 1 else "Kanal"
        elif not line.startswith("#") and cur_name:
            if not is_blocked(cur_name) and not is_blocked(cur_group):
                items.append((cur_name, line, cur_group))
            cur_name = None
            cur_group = default_group
    return items

def load_local_m3u():
    path = os.path.join("msx", "channels.m3u")
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return parse_m3u_text(f.read(), "Shaxsiy")

def fetch_url(url):
    ctx = ssl._create_unverified_context()
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, context=ctx, timeout=15) as resp:
        return resp.read().decode("utf-8", errors="ignore")

def main():
    os.makedirs("msx", exist_ok=True)
    hidden = load_hide()
    seen_urls = set()
    all_items = []

    def add_item(name, url, label=""):
        if name.lower() in hidden or url in seen_urls or is_blocked(name):
            return
        seen_urls.add(url)
        all_items.append({
            "title": name,
            "label": label,
            "action": url if url.startswith("web:") else f"video:{url}"
        })

    # 1. Avtomatik topilgan barcha .html sahifalar (obhavo.html va boshqa papkalar)
    for app_title, app_url, app_group in scan_html_apps():
        add_item(app_title, app_url, app_group)

    # 2. Doimiy yuqori kanallar
    for name, url in PINNED:
        add_item(name, url, "Asosiy")

    # 3. Shaxsiy channels.m3u
    for name, url, grp in load_local_m3u():
        add_item(name, url, grp)

    # 4. Tashqi manbalar (Kino kanallar yuqoriroqda)
    kino_bucket = []
    other_bucket = []
    for src in SOURCES:
        try:
            raw = fetch_url(src["url"])
            parsed = parse_m3u_text(raw, src["group"])
            if src["limit"]:
                parsed = parsed[:src["limit"]]
            for name, url, grp in parsed:
                if is_kino(name) or is_kino(grp):
                    kino_bucket.append((name, url, "Kino"))
                else:
                    other_bucket.append((name, url, grp))
        except Exception as e:
            print(f"Xato ({src['url']}): {e}")

    for name, url, grp in kino_bucket:
        add_item(name, url, grp)

    for name, url, grp in other_bucket:
        add_item(name, url, grp)

    pages = [all_items[i:i + PER_PAGE] for i in range(0, len(all_items), PER_PAGE)]
    if not pages:
        pages = [[]]

    menu = {
        "headline": TITLE,
        "menu": []
    }

    for idx, page_items in enumerate(pages, start=1):
        page_file = f"page_{idx}.json"
        page_data = {
            "type": "list",
            "headline": f"{TITLE} ({idx}/{len(pages)})",
            "template": {
                "type": "separate",
                "layout": "0,0,2,2",
                "color": "msx-glass"
            },
            "items": page_items
        }
        with open(os.path.join("msx", page_file), "w", encoding="utf-8") as f:
            json.dump(page_data, f, ensure_ascii=False, indent=2)

        menu["menu"].append({
            "label": f"Sahifa {idx}",
            "data": f"{SITE_URL}/msx/{page_file}"
        })

    with open(os.path.join("msx", "menu.json"), "w", encoding="utf-8") as f:
        json.dump(menu, f, ensure_ascii=False, indent=2)

    print(f"Tayyor! Jami {len(all_items)} ta element, {len(pages)} ta sahifa yaratildi.")

if __name__ == "__main__":
    main()
