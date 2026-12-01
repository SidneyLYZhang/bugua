#!/usr/bin/env python3
"""Fetch and parse zdic.net pages for the 281-character vocabulary.

The repository drive is read-only for command-line processes, so every cache
and parsed result is written under %TEMP%/yijing_notes/zdic/.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
ROSTER = ROOT / "doc" / "plan" / "字表明细.tsv"

TEMP = Path(os.environ.get("TEMP") or os.environ.get("TMP") or "/tmp")
WORK = TEMP / "yijing_notes"
CACHE = WORK / "zdic"
INDEX = WORK / "zdic_index.json"
UNIHAN = TEMP / "Unihan.zip"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
SLEEP = 1.5
KANGXI_KEYS = ("易", "卦", "彖", "象", "說文", "释名", "本義", "正義", "注")

sys.path.insert(0, str(ROOT / "scripts"))
from build_roster import build_stats, first_context, load_unihan_mandarin  # noqa: E402


def load_roster() -> list[dict]:
    with ROSTER.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    for r in rows:
        r["freq"] = int(r["freq"])
    return rows


def load_traditional() -> dict[str, str]:
    if not UNIHAN.exists():
        return {}
    out: dict[str, str] = {}
    with zipfile.ZipFile(UNIHAN) as z:
        for line in z.read("Unihan_Variants.txt").decode("utf-8").splitlines():
            if line.startswith("#") or "\t" not in line:
                continue
            cp, field, value = line.split("\t", 2)
            if field != "kTraditionalVariant":
                continue
            codes = [x for x in value.split() if x.startswith("U+")]
            if codes:
                out[chr(int(cp[2:], 16))] = chr(int(codes[0][2:], 16))
    return out


def clean_text(el) -> str:
    if el is None:
        return ""
    for bad in el.select("img, style, script, .audio-btn, .mw-editsection"):
        bad.decompose()
    text = el.get_text("", strip=True)
    text = re.sub(r"[\u200b\ufeff]+", "", text)
    text = text.replace("编辑", "")
    return text.strip()


def excerpt(text: str, limit: int, keywords: tuple[str, ...] = ()) -> tuple[str, bool]:
    """Keep the sentences most relevant to the Yijing, up to limit chars."""
    text = re.sub(r"\s+", "", text or "")
    if len(text) <= limit:
        return text, False
    parts = re.split(r"(?<=[。；])", text)
    out: list[str] = []
    total = 0
    for part in parts:
        if not part:
            continue
        if keywords and out and not any(k in part for k in keywords):
            continue
        if total + len(part) > limit:
            break
        out.append(part)
        total += len(part)
    if not out:
        out = [text[:limit]]
    return "".join(out), True


def parse_html(html: str, char: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    readings = []
    jb = soup.select_one("section#jbjs")
    if jb:
        for block in jb.select(".jbjs-reading"):
            py = block.select_one(".jbjs-reading__py")
            defs = [clean_text(d) for d in block.select(".jbjs-item__def")]
            defs = [d for d in defs if d]
            if py or defs:
                readings.append({"pinyin": clean_text(py), "defs": defs})

    def blocks(sec_id: str):
        sec = soup.select_one(f"section#{sec_id}")
        if not sec:
            return None, []
        return sec, [clean_text(e) for e in sec.select(".dict-ancient")]

    sw_sec, sw_blocks = blocks("swjz")
    sw = ""
    for t in sw_blocks:
        if not t or "未收录" in t or t.startswith("说文解字注"):
            continue
        if t.startswith("说文解字"):
            sw = t
            break
        if not sw:
            sw = t
    sw_ref = ""
    if sw_sec:
        m = re.search(r"请参考[「“'\"]?([\u4e00-\u9fff])", sw_sec.get_text("", strip=True))
        if m:
            sw_ref = m.group(1)

    kx_sec, kx_blocks = blocks("kxzd")
    kx_candidates = [t for t in kx_blocks if t and "未收录" not in t]
    kx = max(kx_candidates, key=len) if kx_candidates else ""
    kx_ref = ""
    if kx_sec:
        m = re.search(r"请参考[「“'\"]?([\u4e00-\u9fff])", kx_sec.get_text("", strip=True))
        if m:
            kx_ref = m.group(1)

    return {"readings": readings, "shuowen": sw, "swjz_ref": sw_ref, "kangxi": kx, "kx_ref": kx_ref}


def fetch_html(url: str, attempts: int = 3) -> tuple[int, str]:
    last = (0, "")
    for i in range(attempts):
        proc = subprocess.run(
            ["curl", "-sSL", "-m", "40", "-A", UA, "-w", "\n%{http_code}", url],
            capture_output=True,
        )
        raw = proc.stdout.decode("utf-8", "replace")
        if "\n" in raw:
            body, code = raw.rsplit("\n", 1)
            try:
                last = (int(code.strip()), body)
            except ValueError:
                last = (0, body)
        else:
            last = (0, raw)
        if last[0] == 200 and len(last[1]) > 500:
            return last
        if i + 1 < attempts:
            time.sleep(1.5 * (i + 1))
    return last


def parse_one(char: str, html: str | None = None) -> dict:
    url = f"https://www.zdic.net/hans/{char}"
    if html is None:
        code, html = fetch_html(url)
    else:
        code = 200
    result = {
        "char": char,
        "source_url": url,
        "http": code,
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "readings": [],
        "dict": {"modern": "", "shuowen": "", "kangxi": "", "swjz_ref": "", "kx_ref": "", "shuowen_from": None, "kangxi_from": None},
        "status": "not_found",
    }
    if code != 200 or len(html) < 500:
        return result

    parsed = parse_html(html, char)
    result["readings"] = parsed["readings"]
    result["dict"]["shuowen"] = parsed["shuowen"]
    result["dict"]["swjz_ref"] = parsed["swjz_ref"]
    result["dict"]["kangxi"] = parsed["kangxi"]
    result["dict"]["kx_ref"] = parsed["kx_ref"]
    if parsed["shuowen"] and parsed["swjz_ref"] and parsed["swjz_ref"] != char:
        result["dict"]["shuowen_from"] = parsed["swjz_ref"]
    if parsed["kangxi"] and parsed["kx_ref"] and parsed["kx_ref"] != char:
        result["dict"]["kangxi_from"] = parsed["kx_ref"]
    modern = []
    for r in parsed["readings"]:
        for d in r["defs"]:
            if d not in modern:
                modern.append(d)
    result["dict"]["modern"] = "；".join(modern)[:600]

    # 说文未收：按页内“参考 X”补抓
    if not result["dict"]["shuowen"] and parsed["swjz_ref"] and parsed["swjz_ref"] != char:
        ref = parsed["swjz_ref"]
        code2, html2 = fetch_html(f"https://www.zdic.net/hans/{ref}")
        time.sleep(SLEEP)
        if code2 == 200:
            p2 = parse_html(html2, ref)
            if p2["shuowen"]:
                result["dict"]["shuowen"] = p2["shuowen"]
                result["dict"]["shuowen_from"] = ref

    # 康熙未收：先回退页内参考字，再回退繁体
    if not result["dict"]["kangxi"]:
        candidates = [x for x in (parsed["kx_ref"], TRADITIONAL.get(char)) if x and x != char]
        for trad in candidates:
            code3, html3 = fetch_html(f"https://www.zdic.net/hans/{trad}")
            time.sleep(SLEEP)
            if code3 == 200:
                p3 = parse_html(html3, trad)
                if p3["kangxi"]:
                    result["dict"]["kangxi"] = p3["kangxi"]
                    result["dict"]["kangxi_from"] = trad

    if result["dict"]["shuowen"] and result["dict"]["kangxi"]:
        result["status"] = "ok"
    elif result["readings"] or result["dict"]["shuowen"] or result["dict"]["kangxi"]:
        result["status"] = "partial"
    return result


def cache_paths(char: str) -> tuple[Path, Path]:
    return CACHE / f"{char}.html", CACHE / f"{char}.json"


def load_cached(char: str) -> dict | None:
    _, jp = cache_paths(char)
    if jp.exists():
        try:
            return json.loads(jp.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None


def write_cached(char: str, html: str, parsed: dict) -> None:
    hp, jp = cache_paths(char)
    hp.write_text(html, encoding="utf-8")
    jp.write_text(json.dumps(parsed, ensure_ascii=False, indent=1), encoding="utf-8")


def select_rows(rows: list[dict], only: str, limit: int | None) -> list[dict]:
    if only:
        tokens = [t.strip() for t in only.split(",") if t.strip()]
        batches = {t for t in tokens if re.fullmatch(r"[AB]\d{2}", t)}
        chars = {t for t in tokens if t not in batches}
        rows = [r for r in rows if r["batch"] in batches or r["char"] in chars]
    if limit:
        rows = rows[:limit]
    return rows


def fetch_rows(rows: list[dict], refresh: bool) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    todo = [r for r in rows if refresh or not cache_paths(r["char"])[1].exists()]
    print(f"fetch: {len(todo)} / {len(rows)}", file=sys.stderr)
    for i, r in enumerate(todo, 1):
        ch = r["char"]
        hp, jp = cache_paths(ch)
        if hp.exists() and not refresh:
            html = hp.read_text(encoding="utf-8", errors="replace")
            data = parse_one(ch, html)
            jp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            continue
        code, html = fetch_html(f"https://www.zdic.net/hans/{ch}")
        if code == 200 and len(html) > 500:
            hp.write_text(html, encoding="utf-8")
            data = parse_one(ch, html)
        else:
            data = {
                "char": ch,
                "source_url": f"https://www.zdic.net/hans/{ch}",
                "http": code,
                "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "readings": [],
                "dict": {"modern": "", "shuowen": "", "kangxi": "", "swjz_ref": "", "kx_ref": "", "shuowen_from": None, "kangxi_from": None},
                "status": "not_found",
            }
        jp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        if i % 20 == 0 or i == len(todo):
            print(f"  {i}/{len(todo)} last={ch} status={data['status']}", file=sys.stderr)
        time.sleep(SLEEP)


def summarize(rows: list[dict]) -> dict:
    status = {"ok": 0, "partial": 0, "not_found": 0, "missing": 0}
    no_sw, no_kx, fallbacks = [], [], []
    for r in rows:
        data = load_cached(r["char"])
        if not data:
            status["missing"] += 1
            continue
        status[data.get("status", "not_found")] = status.get(data.get("status", "not_found"), 0) + 1
        d = data.get("dict", {})
        if not d.get("shuowen"):
            no_sw.append(r["char"])
        if not d.get("kangxi"):
            no_kx.append(r["char"])
        if d.get("kangxi_from") or d.get("shuowen_from"):
            fallbacks.append(
                {
                    "char": r["char"],
                    "kangxi_from": d.get("kangxi_from"),
                    "shuowen_from": d.get("shuowen_from"),
                }
            )
    return {
        "total": len(rows),
        "status": status,
        "no_shuowen": no_sw,
        "no_kangxi": no_kx,
        "fallbacks": fallbacks,
        "cache": str(CACHE),
    }


def build_pack(rows: list[dict]) -> list[dict]:
    freq, files, bodies = build_stats()
    mandarin = load_unihan_mandarin()
    pack = []
    for r in rows:
        ch = r["char"]
        data = load_cached(ch) or {}
        name, ctx = first_context(bodies, files, ch)
        d = data.get("dict", {})
        is_a = r["grade"] == "A"
        sw, sw_cut = excerpt(d.get("shuowen", ""), 300 if is_a else 150)
        kx, kx_cut = excerpt(d.get("kangxi", ""), 500 if is_a else 200, KANGXI_KEYS)
        pack.append(
            {
                "char": ch,
                "bucket": r["bucket"],
                "grade": r["grade"],
                "batch": r["batch"],
                "freq": r["freq"],
                "file": name,
                "n_files": len(files.get(ch, [])),
                "context": ctx,
                "pinyin_hint": mandarin.get(ch, ""),
                "readings": data.get("readings", []),
                "dict": {
                    **d,
                    "shuowen": sw,
                    "kangxi": kx,
                    "excerpt": sw_cut or kx_cut,
                    "truncated": kx_cut,
                    "full_kangxi_len": len(d.get("kangxi", "")),
                },
                "status": data.get("status", "missing"),
                "source_url": data.get("source_url", f"https://www.zdic.net/hans/{ch}"),
            }
        )
    return pack


TRADITIONAL = load_traditional()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--pack", default="")
    parser.add_argument("--stdout", default="")
    args = parser.parse_args()

    rows = load_roster()
    if args.stdout:
        data = load_cached(args.stdout)
        if not data:
            raise SystemExit(f"no cache for {args.stdout}")
        print(json.dumps(data, ensure_ascii=False, indent=1))
        return

    if args.pack:
        selected = [r for r in rows if r["batch"] == args.pack]
        if not selected:
            raise SystemExit(f"unknown batch {args.pack}")
        if not args.check:
            fetch_rows(selected, args.refresh)
        print(json.dumps({"batch": args.pack, "entries": build_pack(selected)}, ensure_ascii=False, indent=1))
        return

    selected = select_rows(rows, args.only, args.limit)
    if not args.check:
        fetch_rows(selected, args.refresh)
    print(json.dumps(summarize(selected), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
