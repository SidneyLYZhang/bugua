import json, subprocess, sys, time, urllib.parse

UA = "BuguaHistoryIllustrator/1.0 (local research project)"

def api(host, params, retries=4):
    url = f"https://{host}/w/api.php?" + urllib.parse.urlencode(params)
    for i in range(retries):
        out = subprocess.run(["curl", "-s", "-m", "45", "-A", UA, url], capture_output=True)
        try:
            return json.loads(out.stdout.decode("utf-8", "replace"))
        except Exception:
            time.sleep(2 + i * 3)
    return {}

def page_images(host, title, limit=60):
    d = api(host, {
        "action": "query", "format": "json", "titles": title,
        "generator": "images", "gimlimit": str(limit),
        "prop": "imageinfo", "iiprop": "url|size|extmetadata|mime",
        "iiurlwidth": "1400",
    })
    ps = d.get("query", {}).get("pages", {})
    res = []
    for p in ps.values():
        if "imageinfo" not in p:
            continue
        ii = (p.get("imageinfo") or [{}])[0]
        em = ii.get("extmetadata", {})
        res.append({
            "title": p.get("title"), "w": ii.get("width"), "h": ii.get("height"),
            "mime": ii.get("mime"), "thumb": ii.get("thumburl"), "url": ii.get("url"),
            "lic": em.get("LicenseShortName", {}).get("value", "?"),
            "desc": (em.get("ImageDescription", {}).get("value", "") or "")[:140],
            "artist": (em.get("Artist", {}).get("value", "") or "")[:90],
        })
    return res

if __name__ == "__main__":
    host = sys.argv[1]
    for t in sys.argv[2:]:
        print("=" * 72)
        print("PAGE:", host, "|", t)
        rs = page_images(host, t)
        if not rs:
            print("  (none)")
        for r in rs:
            if r["mime"] not in ("image/jpeg", "image/png", "image/gif", "image/svg+xml"):
                continue
            print(f"  * {r['title']} | {r['w']}x{r['h']} | {r['lic']}")
            print(f"    {r['desc']}")
        time.sleep(1.2)
