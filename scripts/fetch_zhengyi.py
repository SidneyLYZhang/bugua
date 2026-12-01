#!/usr/bin/env python3
"""Build the 周易正義 hexagram->page map and cache the 64 pages.

Source: zh.wikisource.org, via the MediaWiki API.
The repository drive is read-only for command-line processes, so HTML/metadata
are cached under %TEMP%/yijing_notes/zhengyi/ and the map is printed to stdout.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "assets" / "The_Classic_of_Changes"
TEMP = Path(os.environ.get("TEMP") or os.environ.get("TMP") or "/tmp")
WORK = TEMP / "yijing_notes"
CACHE = WORK / "zhengyi"
MAP_JSON = WORK / "zhengyi_map.json"
VARIANT = "hant"


def cache_dir() -> Path:
    """hans 缓存单独放，避免覆盖 hant 原文。"""
    return WORK / "zhengyi_hans" if VARIANT == "hans" else CACHE

API = "https://zh.wikisource.org/w/api.php"
UA = "YijingNotes/0.1 (personal study; MediaWiki API)"
PREFIX = "周易正義/"
SLEEP = 1.8

# Traditional page suffixes -> simplified local names. Only differing chars.
TRAD2SIMP = {
    "師": "师", "訟": "讼", "謙": "谦", "隨": "随", "剝": "剥",
    "無妄": "无妄", "蠱": "蛊", "觀": "观", "賁": "贲", "離": "离",
    "頤": "颐", "大壯": "大壮", "晉": "晋", "遯": "遁", "歸妹": "归妹",
    "漸": "渐", "兌": "兑", "渙": "涣", "節": "节", "豐": "丰",
    "既濟": "既济", "未濟": "未济", "大過": "大过", "復": "复",
    "臨": "临", "損": "损", "小過": "小过",
}


def curl_json(url: str, attempts: int = 5) -> tuple[int, dict | None, str]:
    last_code, last_body = 0, ""
    for i in range(attempts):
        proc = subprocess.run(
            ["curl", "-sSL", "-m", "45", "-A", UA, "-w", "\n%{http_code}", url],
            capture_output=True,
        )
        raw = proc.stdout.decode("utf-8", "replace")
        body, _, code_s = raw.rpartition("\n")
        try:
            code = int(code_s.strip())
        except ValueError:
            code, body = 0, raw
        last_code, last_body = code, body
        if code == 200:
            try:
                return code, json.loads(body), body
            except json.JSONDecodeError:
                return code, None, body
        if code == 429:
            time.sleep(6 * (i + 1))
        else:
            time.sleep(2 * (i + 1))
    return last_code, None, last_body


def local_hexagrams() -> list[tuple[int, str, str]]:
    out = []
    for p in sorted(CORPUS.glob("[0-9][0-9]_*.md")):
        m = re.match(r"^(\d{2})_(.+)\.md$", p.name)
        if m:
            out.append((int(m.group(1)), m.group(2), p.name))
    out.sort()
    return out


def simplify(text: str) -> str:
    for trad, simp in sorted(TRAD2SIMP.items(), key=lambda x: -len(x[0])):
        text = text.replace(trad, simp)
    return text


def list_pages() -> dict[str, dict]:
    url = (
        f"{API}?action=query&generator=allpages&gapnamespace=0"
        f"&gapprefix={quote(PREFIX)}&gaplimit=500&prop=info&format=json"
    )
    code, data, _ = curl_json(url)
    if code != 200 or not data:
        raise SystemExit(f"API list failed: HTTP {code}")
    pages = {}
    for v in data["query"]["pages"].values():
        title = v["title"]
        if not title.startswith(PREFIX):
            continue
        pages[title] = {
            "page_id": v.get("pageid"),
            "length": v.get("length", 0),
            "redirect": bool(v.get("redirect")),
        }
    return pages


def build_map(pages: dict[str, dict]) -> list[dict]:
    local = local_hexagrams()
    candidates: dict[str, list[dict]] = {}
    for title, info in pages.items():
        suffix = title[len(PREFIX):]
        m = re.match(r"^(0[1-6])(.+)$", suffix)
        if not m:
            continue
        volume, raw_name = m.group(1), m.group(2)
        name = simplify(raw_name)
        candidates.setdefault(name, []).append(
            {"page_title": title, "volume": volume, "raw_name": raw_name, **info}
        )
    entries = []
    for order, name, filename in local:
        cands = candidates.get(name, [])
        if not cands:
            entries.append(
                {"order": order, "hexagram": name, "file": filename,
                 "page_title": None, "status": "unmapped", "alternates": []}
            )
            continue
        # If a hexagram has duplicate transcriptions, keep the longer page.
        chosen = max(cands, key=lambda x: x["length"])
        alternates = [c["page_title"] for c in cands if c is not chosen]
        entries.append(
            {
                "order": order,
                "hexagram": name,
                "file": filename,
                "page_title": chosen["page_title"],
                "page_id": chosen["page_id"],
                "volume": chosen["volume"],
                "raw_name": chosen["raw_name"],
                "length": chosen["length"],
                "url": "https://zh.wikisource.org/wiki/" + chosen["page_title"].replace(" ", "_"),
                "alternates": alternates,
                "status": "mapped",
            }
        )
    return entries


def fetch_page(entry: dict, refresh: bool = False) -> dict:
    order, name = entry["order"], entry["hexagram"]
    html_path = cache_dir() / f"{order:02d}_{name}.html"
    meta_path = cache_dir() / f"{order:02d}_{name}.json"
    if html_path.exists() and meta_path.exists() and not refresh:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        html = html_path.read_text(encoding="utf-8", errors="replace")
        meta["bytes"] = len(html.encode("utf-8"))
        meta["small"] = html.count("<small")
        a, b = html.count("【疏】"), html.count("[疏]")
        meta["shu"] = a + b
        meta["shu_style"] = "mixed" if a and b else ("【疏】" if a else ("[疏]" if b else ""))
        meta["cache_file"] = html_path.name
        meta["variant"] = VARIANT
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        entry.update(meta)
        return entry
    title = entry["page_title"]
    url = f"{API}?action=parse&page={quote(title)}&prop=text&format=json&formatversion=2"
    if VARIANT == "hans":
        url += "&variant=zh-hans"
    code, data, body = curl_json(url)
    if code != 200 or not data or "parse" not in data:
        entry.update({"status": "failed", "http": code, "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
        return entry
    html = data["parse"]["text"]
    a, b = html.count("【疏】"), html.count("[疏]")
    meta = {
        "http": code,
        "page_id": data["parse"].get("pageid"),
        "revid": data["parse"].get("revid"),
        "bytes": len(html.encode("utf-8")),
        "small": html.count("<small"),
        "shu": a + b,
        "shu_style": "mixed" if a and b else ("【疏】" if a else ("[疏]" if b else "")),
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "cache_file": html_path.name,
        "variant": VARIANT,
        "status": "ok",
    }
    cache_dir().mkdir(parents=True, exist_ok=True)
    html_path.write_text(html, encoding="utf-8")
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    entry.update(meta)
    return entry


def report(entries: list[dict]) -> dict:
    status = {}
    for e in entries:
        status[e.get("status", "unknown")] = status.get(e.get("status", "unknown"), 0) + 1
    missing = [e["hexagram"] for e in entries if e.get("status") != "ok"]
    no_small = [e["hexagram"] for e in entries if e.get("status") == "ok" and not e.get("small")]
    no_shu = [e["hexagram"] for e in entries if e.get("status") == "ok" and not e.get("shu")]
    return {
        "total": len(entries),
        "status": status,
        "missing_or_failed": missing,
        "ok_without_small": no_small,
        "ok_without_shu": no_shu,
        "cached_bytes": sum(e.get("bytes", 0) for e in entries),
        "cache": str(cache_dir()),
    }


def main() -> None:
    global VARIANT, MAP_JSON
    parser = argparse.ArgumentParser()
    parser.add_argument("--map-only", action="store_true")
    parser.add_argument("--missing", action="store_true")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--only", default="")
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--variant", choices=["hant", "hans"], default="hant")
    args = parser.parse_args()
    VARIANT = args.variant
    if VARIANT == "hans":
        MAP_JSON = WORK / "zhengyi_hans_map.json"

    if args.check and MAP_JSON.exists():
        data = json.loads(MAP_JSON.read_text(encoding="utf-8"))
        entries = data["entries"]
        print(json.dumps({"map": str(MAP_JSON), **report(entries)}, ensure_ascii=False, indent=1))
        return

    pages = list_pages()
    entries = build_map(pages)
    if args.only:
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        entries = [e for e in entries if e["hexagram"] in wanted or f"{e['order']:02d}" in wanted]
    if args.limit:
        entries = entries[: args.limit]

    if not args.map_only and not args.report:
        todo = [e for e in entries if e.get("status") != "ok" or args.refresh]
        if args.missing:
            todo = [e for e in todo if not (cache_dir() / f"{e['order']:02d}_{e['hexagram']}.json").exists()]
        print(f"fetch {len(todo)} / {len(entries)}", file=sys.stderr)
        for i, e in enumerate(todo, 1):
            fetch_page(e, refresh=args.refresh)
            if i % 8 == 0 or i == len(todo):
                print(f"  {i}/{len(todo)} {e['order']:02d} {e['hexagram']} {e.get('status')}", file=sys.stderr)
            time.sleep(SLEEP)

    doc = {
        "meta": {
            "source": "维基文库《周易正義》",
            "api": API,
            "generated": datetime.now().strftime("%Y-%m-%d"),
            "total": len(entries),
            "note": "页面编号是卷次，不是卦序；重复页取较长的一版，另记 alternates。",
        },
        "entries": entries,
    }
    MAP_JSON.parent.mkdir(parents=True, exist_ok=True)
    MAP_JSON.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(doc, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
