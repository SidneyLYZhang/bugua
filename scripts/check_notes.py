#!/usr/bin/env python3
"""Validate 注疏候选/短名单 against the local corpus and quotas."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "assets" / "The_Classic_of_Changes"
EXISTING = ROOT / "assets" / "注释" / "注疏表.jsonl"

sys.path.insert(0, str(ROOT / "scripts"))
from extract_notes import index_hexagram, index_sishu  # noqa: E402

SOURCES = {"王弼注", "韩康伯注", "孔颖达疏", "朱熹本义", "今注"}
HEX_YAO = r"(?:初[六九]|[六九][二三四五]|上[六九]|用[六九])"
HEX_SECTION = re.compile(rf"^(卦辞|彖传|象传|文言|爻辞·{HEX_YAO}|象传·{HEX_YAO})$")
SISHU_SECTION = re.compile(r"^(系辞[上下]·第[一二三四五六七八九十]+章|说卦|序卦·[上下]篇|杂卦)$")
BOOKS = ("系辞上", "系辞下", "说卦", "序卦", "杂卦")
QUOTAS = {"系辞上": 9, "系辞下": 7, "说卦": 9, "序卦": 5, "杂卦": 4}


def infer_book(r: dict) -> str:
    f = r.get("file", "")
    if re.match(r"^\d{2}_", f):
        return "hex"
    sec = r.get("section", "")
    if f == "The_Great_Treatise.md":
        return "系辞上" if sec.startswith("系辞上") else "系辞下"
    if f == "Treatise_on_the_Trigrams.md":
        return "说卦"
    if f == "Sequence_of_the_Hexagrams.md":
        return "序卦"
    if f == "Miscellaneous_Notes_on_the_Hexagrams.md":
        return "杂卦"
    return "?"


def units_for(r: dict, cache: dict):
    f = r["file"]
    book = infer_book(r)
    key = (f, book)
    if key not in cache:
        p = CORPUS / f
        cache[key] = index_hexagram(p) if book == "hex" else index_sishu(p, book)
    return cache[key]


def check(rows: list[dict], mode: str, strict: bool, expect: int = 0,
          require_complete: bool = False, allow_existing: bool = False) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    cache: dict = {}
    existing_ids = set()
    if EXISTING.exists() and mode != "annotations" and not allow_existing:
        for line in EXISTING.read_text(encoding="utf-8").splitlines():
            if line.strip():
                existing_ids.add(json.loads(line).get("id"))

    ids = [r.get("id", "") for r in rows]
    if len(set(ids)) != len(ids):
        errors.append("E04 duplicate id")
    if expect and len(rows) != expect:
        errors.append(f"E09 row count {len(rows)} != {expect}")
    quote_translations: dict[tuple, str] = {}
    for r in rows:
        rid = r.get("id", "")
        if mode == "shortlist" and not re.match(r"^A\d{4}$", rid):
            errors.append(f"E04 bad id {rid}")
        if rid in existing_ids:
            errors.append(f"E04 id conflicts existing {rid}")
        status = r.get("status")
        if status not in ("draft", "done"):
            errors.append(f"E08 bad status {rid} {status}")
        if mode == "annotations" and "text_variant" not in r:
            errors.append(f"E08 missing text_variant {rid}")
        if status == "done":
            for key in ("note_translation", "quote_translation"):
                value = r.get(key)
                if not isinstance(value, str) or not value.strip():
                    errors.append(f"E08 done missing {key} {rid}")
        book = infer_book(r)
        if book == "?":
            errors.append(f"E02 unregistered file {r.get('file')}")
            continue
        sec = r.get("section", "")
        if book == "hex":
            if not HEX_SECTION.match(sec):
                errors.append(f"E02 bad section {rid} {sec}")
        elif not SISHU_SECTION.match(sec):
            errors.append(f"E02 bad section {rid} {sec}")
        if r.get("source") not in SOURCES:
            errors.append(f"E05 bad source {rid} {r.get('source')}")
        if book != "hex" and r.get("source") == "王弼注":
            errors.append(f"E05 四传 uses 王弼注 {rid}")
        units = units_for(r, cache)
        cand = [u for u in units if u.section == sec]
        if not cand:
            errors.append(f"E02 section missing in md {rid} {sec}")
            continue
        para = r.get("paragraph")
        if not isinstance(para, int) or para < 1 or para > len(cand):
            errors.append(f"E03 paragraph out of range {rid} {para}/{len(cand)}")
            continue
        u = cand[para - 1]
        if r.get("quote", "") not in u.text:
            errors.append(f"E01 quote miss {rid} {r.get('quote','')[:20]}")
        if "\n\n" in r.get("quote", ""):
            errors.append(f"E06 quote crosses paragraph {rid}")
        if len(r.get("quote", "")) < 2 or len(r.get("quote", "")) > 130:
            warnings.append(f"W07 quote length {rid} {len(r.get('quote',''))}")
        if len(r.get("note", "")) < 8 or len(r.get("note", "")) > 600:
            warnings.append(f"W07 note length {rid} {len(r.get('note',''))}")
        if r.get("status") == "draft":
            if r.get("note_translation") or r.get("quote_translation"):
                warnings.append(f"W05 draft has translation {rid}")
        if r.get("status") == "done":
            qkey = (r.get("file"), r.get("section"), r.get("paragraph"), r.get("quote"))
            qt = r.get("quote_translation", "")
            if qkey in quote_translations and quote_translations[qkey] != qt:
                errors.append(f"E10 quote translation differs {rid}")
            quote_translations[qkey] = qt

    if require_complete and any(r.get("status") != "done" for r in rows):
        errors.append("E11 incomplete rows")

    # duplicates
    seen = set()
    for r in rows:
        key = (r.get("file"), r.get("section"), r.get("paragraph"), r.get("source"))
        if key in seen:
            errors.append(f"E07 duplicate {r.get('id')} {key}")
        seen.add(key)

    # quotas
    per_hex = Counter(r["file"] for r in rows if infer_book(r) == "hex")
    if mode == "shortlist":
        if not (200 <= len(rows) <= 220):
            warnings.append(f"W01 total {len(rows)}")
        if per_hex:
            if min(per_hex.values()) < 2 or max(per_hex.values()) > 4:
                warnings.append(f"W02 per hex {min(per_hex.values())}..{max(per_hex.values())}")
            if len(per_hex) != 64:
                warnings.append(f"W02 hex coverage {len(per_hex)}/64")
        by_book = Counter(infer_book(r) for r in rows if infer_book(r) in BOOKS)
        for book, q in QUOTAS.items():
            if by_book.get(book, 0) != q:
                warnings.append(f"W03 {book} {by_book.get(book,0)}/{q}")
        notes = sum(1 for r in rows if r.get("source") in ("王弼注", "韩康伯注"))
        shus = sum(1 for r in rows if r.get("source") == "孔颖达疏")
        ratio = notes / shus if shus else 99
        if not (0.65 <= ratio <= 1.10):
            warnings.append(f"W04 note/shu {ratio:.3f}")

    return {
        "mode": mode,
        "rows": len(rows),
        "errors": len(errors),
        "warnings": len(warnings),
        "by_book": dict(Counter(infer_book(r) for r in rows)),
        "by_source": dict(Counter(r.get("source") for r in rows)),
        "per_hex_min": min(per_hex.values()) if per_hex else 0,
        "per_hex_max": max(per_hex.values()) if per_hex else 0,
        "hex_covered": len(per_hex),
        "error_list": errors[:30],
        "warning_list": warnings[:30],
    }


def load(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def main() -> None:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--candidates", default="")
    group.add_argument("--shortlist", default="")
    group.add_argument("--annotations", default="")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--sample", type=int, default=0)
    parser.add_argument("--expect", type=int, default=0)
    parser.add_argument("--require-complete", action="store_true")
    parser.add_argument("--allow-existing", action="store_true")
    args = parser.parse_args()
    path = Path(args.annotations or args.candidates or args.shortlist)
    mode = "annotations" if args.annotations else ("candidates" if args.candidates else "shortlist")
    rows = load(path)
    result = check(rows, mode, args.strict, args.expect, args.require_complete, args.allow_existing)
    result["file"] = str(path)
    if args.sample:
        result["sample"] = rows[: args.sample]
    print(json.dumps(result, ensure_ascii=False, indent=1))
    if result["errors"] or (args.strict and result["warnings"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
