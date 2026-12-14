import json, subprocess, sys, time, urllib.parse

UA = "BuguaHistoryIllustrator/1.0 (local research project)"

def api(params, retries=4):
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    for i in range(retries):
        out = subprocess.run(["curl", "-s", "-m", "45", "-A", UA, url], capture_output=True)
        try:
            return json.loads(out.stdout.decode("utf-8", "replace"))
        except Exception:
            time.sleep(2 + i * 3)
    return {}

def catmembers(cat, limit=60):
    d = api({
        "action": "query", "format": "json", "generator": "categorymembers",
        "gcmtitle": "Category:" + cat, "gcmtype": "file", "gcmlimit": str(limit),
        "prop": "imageinfo", "iiprop": "url|size|extmetadata|mime",
        "iiurlwidth": "1400",
    })
    ps = d.get("query", {}).get("pages", {})
    res = []
    for p in ps.values():
        ii = (p.get("imageinfo") or [{}])[0]
        em = ii.get("extmetadata", {})
        res.append({
            "title": p.get("title"), "w": ii.get("width"), "h": ii.get("height"),
            "mime": ii.get("mime"), "thumb": ii.get("thumburl"),
            "lic": em.get("LicenseShortName", {}).get("value", "?"),
            "desc": (em.get("ImageDescription", {}).get("value", "") or "")[:130],
        })
    return res

def subcats(cat, limit=60):
    d = api({
        "action": "query", "format": "json", "list": "categorymembers",
        "cmtitle": "Category:" + cat, "cmtype": "subcat", "cmlimit": str(limit),
    })
    return [m["title"] for m in d.get("query", {}).get("categorymembers", [])]

if __name__ == "__main__":
    mode = sys.argv[1]
    for c in sys.argv[2:]:
        print("=" * 72)
        print("CATEGORY:", c, "| mode:", mode)
        try:
            if mode == "sub":
                for s in subcats(c):
                    print("  -", s)
            else:
                rs = catmembers(c)
                if not rs:
                    print("  (empty)")
                for r in rs:
                    if r["mime"] not in ("image/jpeg", "image/png", "image/gif", "image/svg+xml"):
                        continue
                    print(f"  * {r['title']} | {r['w']}x{r['h']} | {r['lic']}")
                    print(f"    {r['desc']}")
        except Exception as e:
            print("  ERR", e)
        time.sleep(1.2)
