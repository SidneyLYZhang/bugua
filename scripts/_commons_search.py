import json, subprocess, sys, time, urllib.parse

UA = "BuguaHistoryIllustrator/1.0 (local research project)"

def api(params, retries=4):
    params = dict(params)
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    for i in range(retries):
        out = subprocess.run(
            ["curl", "-s", "-m", "45", "-A", UA, url],
            capture_output=True,
        )
        txt = out.stdout.decode("utf-8", "replace")
        try:
            return json.loads(txt)
        except Exception:
            time.sleep(2 + i * 3)
    return {}

def search(q, limit=10, width=1400):
    d = api({
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": q, "gsrnamespace": "6", "gsrlimit": str(limit),
        "prop": "imageinfo", "iiprop": "url|size|extmetadata|mime",
        "iiurlwidth": str(width),
    })
    ps = d.get("query", {}).get("pages", {})
    res = []
    for p in sorted(ps.values(), key=lambda x: x.get("index", 0)):
        ii = (p.get("imageinfo") or [{}])[0]
        em = ii.get("extmetadata", {})
        res.append({
            "title": p.get("title"),
            "w": ii.get("width"), "h": ii.get("height"),
            "mime": ii.get("mime"),
            "thumb": ii.get("thumburl"),
            "url": ii.get("url"),
            "lic": em.get("LicenseShortName", {}).get("value", "?"),
            "artist": (em.get("Artist", {}).get("value", "") or "")[:100],
            "desc": (em.get("ImageDescription", {}).get("value", "") or "")[:160],
        })
    return res

if __name__ == "__main__":
    for q in sys.argv[1:]:
        print("=" * 72)
        print("QUERY:", q)
        try:
            rs = search(q)
        except Exception as e:
            print("  ERR", e); continue
        if not rs:
            print("  (no results)")
        for r in rs:
            if r["mime"] not in ("image/jpeg", "image/png", "image/gif", "image/svg+xml"):
                continue
            print(f"  * {r['title']} | {r['w']}x{r['h']} | {r['lic']}")
            print(f"    {r['desc']}")
        time.sleep(1.5)
