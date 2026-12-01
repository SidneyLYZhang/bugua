#!/usr/bin/env python3
"""Fetch the 34 周易正義 四传 pages (hant + hans) and build a page map.

Source: zh.wikisource.org MediaWiki API.  Cache and map live under %TEMP%;
the repository drive is read-only for command-line processes.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
TEMP = Path(os.environ.get("TEMP") or os.environ.get("TMP") or "/tmp")
WORK = TEMP / "yijing_notes"
CACHE = WORK / "sishu"
CACHE_HANS = WORK / "sishu_hans"
MAP_JSON = WORK / "sishu_map.json"

sys.path.insert(0, str(ROOT / "scripts"))
from fetch_zhengyi import API, UA, curl_json  # noqa: E402

SLEEP = 1.8
PAGES = (
    [f"07.{i:02d}" for i in range(1, 13)]
    + [f"08.{i}" for i in range(1, 10)]
    + [f"09.{i:02d}" for i in range(1, 12)]
    + ["10", "11"]
)

BOOK = {
    "07": ("系辞上", "The_Great_Treatise.md", "七"),
    "08": ("系辞下", "The_Great_Treatise.md", "八"),
    "09": ("说卦", "Treatise_on_the_Trigrams.md", "九"),
    "10": ("序卦", "Sequence_of_the_Hexagrams.md", "十"),
    "11": ("杂卦", "Miscellaneous_Notes_on_the_Hexagrams.md", "十一"),
}


def page_title(key: str) -> str:
    return f"周易正義/{key}"


def stats(html: str) -> dict:
    a, b = html.count("【疏】"), html.count("[疏]")
    navy = len(re.findall(r'style="[^"]*color\s*:\s*navy', html))
    return {
        "bytes": len(html.encode("utf-8")),
        "small": html.count("<small"),
        "shu": a + b,
        "navy": navy,
        "p": html.count("<p"),
        "style": html.count("<style"),
    }


def fetch(key: str, variant: str) -> tuple[int, str, dict]:
    url = f"{API}?action=parse&page={quote(page_title(key))}&prop=text&format=json&formatversion=2"
    if variant == "hans":
        url += "&variant=zh-hans"
    code, data, body = curl_json(url)
    if code == 200 and data and "parse" in data:
        return code, data["parse"]["text"], {
            "page_id": data["parse"].get("pageid"),
            "revid": data["parse"].get("revid"),
        }
    return code, "", {}


def load_or_fetch(key: str, variant: str, refresh: bool) -> tuple[dict, dict]:
    cache = CACHE_HANS if variant == "hans" else CACHE
    hp, jp = cache / f"{key}.html", cache / f"{key}.json"
    if hp.exists() and jp.exists() and not refresh:
        html = hp.read_text(encoding="utf-8", errors="replace")
        meta = json.loads(jp.read_text(encoding="utf-8"))
        meta.update(stats(html))
        return html, meta
    code, html, extra = fetch(key, variant)
    meta = {
        "http": code,
        "variant": variant,
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "cache_file": hp.name,
        **extra,
        **stats(html),
        "status": "ok" if code == 200 and len(html) > 500 else "failed",
    }
    if code == 200 and len(html) > 500:
        cache.mkdir(parents=True, exist_ok=True)
        hp.write_text(html, encoding="utf-8")
        jp.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return html, meta


def build_entry(key: str, hant: dict, hans: dict | None) -> dict:
    prefix = key.split(".")[0]
    book, md_file, volume = BOOK[prefix]
    parity = None
    if hans is not None:
        parity = all(hant.get(k) == hans.get(k) for k in ("p", "small", "shu"))
    status = hant.get("status", "failed")
    if hans is not None and not parity:
        status = "variant_mismatch"
    return {
        "page": key,
        "page_title": page_title(key),
        "url": "https://zh.wikisource.org/wiki/" + page_title(key),
        "book": book,
        "volume": prefix,
        "source_ref": f"《周易正义》卷{volume}·{book}",
        "md_file": md_file,
        "bytes": hant.get("bytes", 0),
        "small": hant.get("small", 0),
        "shu": hant.get("shu", 0),
        "navy": hant.get("navy", 0),
        "p": hant.get("p", 0),
        "style": hant.get("style", 0),
        "cache_file": hant.get("cache_file", f"{key}.html"),
        "cache_hans": hans.get("cache_file") if hans else None,
        "parity": parity,
        "status": status,
        "fetched_at": hant.get("fetched_at"),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--missing", action="store_true")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--only", default="")
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--no-hans", action="store_true")
    args = parser.parse_args()

    pages = PAGES
    if args.only:
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        pages = [p for p in pages if p in wanted]
    if args.missing:
        pages = [p for p in pages if not (CACHE / f"{p}.json").exists()]

    entries = []
    if not args.report:
        for i, key in enumerate(pages, 1):
            hant_html, hant = load_or_fetch(key, "hant", args.refresh)
            hans = None
            if not args.no_hans:
                hans_html, hans = load_or_fetch(key, "hans", args.refresh)
                if hant.get("status") == "ok" and hans.get("status") == "ok":
                    parity = all(hant.get(k) == hans.get(k) for k in ("p", "small", "shu"))
                    if not parity:
                        print(f"warn: variant mismatch {key}: hant={ {k: hant.get(k) for k in ('p','small','shu')} } hans={ {k: hans.get(k) for k in ('p','small','shu')} }", file=sys.stderr)
            entries.append(build_entry(key, hant, hans))
            if i % 6 == 0 or i == len(pages):
                print(f"fetch {i}/{len(pages)} {key} {entries[-1]['status']}", file=sys.stderr)
            time.sleep(SLEEP)
    else:
        for key in pages:
            hp, jp = CACHE / f"{key}.html", CACHE / f"{key}.json"
            if not jp.exists():
                entries.append({"page": key, "status": "missing"})
                continue
            hant = json.loads(jp.read_text(encoding="utf-8"))
            hans = None
            hjp = CACHE_HANS / f"{key}.json"
            if hjp.exists():
                hans = json.loads(hjp.read_text(encoding="utf-8"))
            entries.append(build_entry(key, hant, hans))

    doc = {
        "meta": {
            "source": "维基文库《周易正義》四传",
            "api": API,
            "generated": datetime.now().strftime("%Y-%m-%d"),
            "total": len(entries),
            "note": "四传 34 页；07=系辞上，08=系辞下，09=说卦，10=序卦，11=杂卦。",
        },
        "entries": entries,
    }
    MAP_JSON.parent.mkdir(parents=True, exist_ok=True)
    MAP_JSON.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(doc, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
