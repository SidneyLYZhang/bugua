#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build translation packs, merge 注疏 overlays, and render Markdown.

The repository drive is read-only for command-line processes. Output goes to
stdout by default; --out is restricted to %TEMP%.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections import OrderedDict, defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "doc" / "plan"
SHORTLIST = PLAN / "注疏短名單.jsonl"
TRANSLATION = PLAN / "注疏翻译"
BATCH_DIR = TRANSLATION / "batches"
EXISTING = ROOT / "assets" / "注释" / "注疏表.jsonl"
MARKDOWN = ROOT / "assets" / "注释" / "注疏表.md"
TEMP = Path(os.environ.get("TEMP") or os.environ.get("TMP") or "/tmp")
WORK = TEMP / "yijing_notes"

sys.path.insert(0, str(ROOT / "scripts"))
from extract_notes import norm_map, parse_page, parse_xici, repair_variant  # noqa: E402

BATCHES = [
    (1, "A0004", "A0035", "乾至履"),
    (2, "A0036", "A0064", "泰至噬嗑"),
    (3, "A0065", "A0094", "贲至遁"),
    (4, "A0095", "A0122", "大壮至姤"),
    (5, "A0123", "A0151", "萃至归妹"),
    (6, "A0152", "A0183", "丰至未济"),
    (7, "A0184", "A0217", "四传"),
]
SOURCE_RANK = {"王弼注": 0, "韩康伯注": 1, "孔颖达疏": 2, "朱熹本义": 3, "今注": 4}
FINAL_FIELDS = [
    "id", "file", "section", "paragraph", "quote", "source", "source_ref",
    "source_url", "note", "note_translation", "quote_translation",
    "text_variant", "tags", "status",
]
CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7,
          "八": 8, "九": 9, "十": 10, "十一": 11, "十二": 12}


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def dump_jsonl(rows: list[dict]) -> str:
    return "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def batch_spec(n: int):
    for spec in BATCHES:
        if spec[0] == n:
            return spec
    raise ValueError(f"unknown batch {n}")


def batch_rows(rows: list[dict], n: int) -> list[dict]:
    _, first, last, _ = batch_spec(n)
    return [r for r in rows if first <= r["id"] <= last]


def batch_path(n: int) -> Path:
    _, first, last, _ = batch_spec(n)
    return BATCH_DIR / f"{n:02d}_{first}-{last}.jsonl"


def safe_out(value: str | None) -> Path | None:
    if not value:
        return None
    p = Path(value)
    root = TEMP.resolve()
    try:
        p.resolve().relative_to(root)
    except ValueError:
        raise SystemExit("--out must be under %TEMP%")
    return p


def emit(text: str, out: Path | None) -> None:
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


def load_maps() -> tuple[dict, dict]:
    hex_map = {e["file"]: e for e in json.loads((PLAN / "正義页面映射.json").read_text(encoding="utf-8"))["entries"]}
    sishu_map = {e["page_title"].split("/")[-1]: e for e in json.loads((PLAN / "正義四傳映射.json").read_text(encoding="utf-8"))["entries"]}
    return hex_map, sishu_map


def page_for_row(row: dict, hex_map: dict, sishu_map: dict) -> tuple[str, str, str]:
    if re.match(r"^\d{2}_", row["file"]):
        e = hex_map[row["file"]]
        return e["cache_file"], e["page_title"].split("/")[-1], "hex"
    page = unquote(row["source_url"].rsplit("/", 1)[-1])
    e = sishu_map[page]
    return e["cache_file"], page, "sishu"


def scripture_like_note(text: str) -> bool:
    return bool(re.match(r"^(?:[乾坤震巽坎離艮兌]{1,2}|初[六九]|[六九][二三四五]|上[六九]|用[六九])[：:，,]", text))


def source_runs(row: dict) -> tuple[str, str, list[tuple[str, str]], list[tuple[str, str]]]:
    hex_map, sishu_map = load_maps()
    cache_file, page, family = page_for_row(row, hex_map, sishu_map)
    if family == "hex":
        hant_path = WORK / "zhengyi" / cache_file
        hans_path = WORK / "zhengyi_hans" / cache_file
    else:
        hant_path = WORK / "sishu" / cache_file
        hans_path = WORK / "sishu_hans" / cache_file
    hant_html = hant_path.read_text(encoding="utf-8", errors="replace")
    hans_html = hans_path.read_text(encoding="utf-8", errors="replace")
    if row["file"] == "The_Great_Treatise.md":
        hant = parse_xici(hant_html)
        hans = parse_xici(hans_html)
    else:
        hant = parse_page(hant_html)
        hans = parse_page(hans_html)
    if len(hant) != len(hans):
        raise ValueError(f"segment parity failed: {row['id']} {page}")

    def join(segs: list[tuple[str, str]], traditional: bool) -> str:
        parts = []
        for kind, text in segs:
            if kind == "text" or (kind == "note" and scripture_like_note(text)):
                parts.append(text)
        return "\n".join(parts)

    hant_run = join(hant, True)
    hans_plain = join(hans, False)
    hans_run = repair_variant(hans_plain, hant_run) if len(hant_run) == len(hans_plain) else hans_plain
    return hant_run, hans_run, hant, hans


def expand_sentence(text: str, start: int, end: int) -> tuple[int, int]:
    left = 0
    for i in range(start - 1, -1, -1):
        if text[i] in "。！？；":
            left = i + 1
            break
    right = len(text)
    for i in range(end, len(text)):
        if text[i] in "。！？；":
            right = i + 1
            break
    return left, right


def suggest_text_variant(row: dict) -> dict:
    hant_run, hans_run, hant_segs, hans_segs = source_runs(row)
    qn, _ = norm_map(row["quote"])
    hint = {
        "match": "review", "confidence": 0.0, "source_excerpt": "",
        "source_excerpt_hans": "", "variant_kind": "missing", "evidence": "scripture",
    }
    if not qn:
        return hint

    def make_hint(hant_text: str, hans_text: str, start: int, end: int,
                  confidence: float, match: str, evidence: str) -> dict:
        left, right = expand_sentence(hans_text, start, end)
        excerpt = hans_text[left:right]
        hant_excerpt = hant_text[left:right] if len(hant_text) == len(hans_text) else excerpt
        if excerpt == row["quote"]:
            kind = "none"
        elif norm_map(excerpt)[0] == qn:
            kind = "punctuation"
        else:
            kind = "graph" if confidence >= 0.95 else "wording"
        return {
            "match": match, "confidence": round(confidence, 3),
            "source_excerpt": hant_excerpt, "source_excerpt_hans": excerpt,
            "variant_kind": kind, "evidence": evidence,
        }

    # Prefer a single scripture segment whose normalized text contains the quote.
    # This avoids matching a quotation embedded in a long commentary paragraph.
    candidates = []
    for (hk, ht), (sk, st) in zip(hant_segs, hans_segs):
        if hk != sk or hk not in ("text", "note"):
            continue
        if len(ht) == len(st):
            st = repair_variant(st, ht)
        if hk == "note" and not scripture_like_note(ht):
            continue
        seg_norm, seg_idx = norm_map(st)
        pos = seg_norm.find(qn)
        if pos < 0:
            continue
        coverage = len(qn) / max(1, len(seg_norm))
        bonus = 0.35 if scripture_like_note(ht) else 0.0
        candidates.append((coverage + bonus, ht, st, seg_idx[pos], seg_idx[pos + len(qn) - 1] + 1))
    if candidates:
        _, ht, st, start, end = max(candidates, key=lambda x: x[0])
        return make_hint(ht, st, start, end, 1.0, "exact", "scripture")

    sn, idx = norm_map(hans_run)
    if not sn:
        return hint
    pos = sn.find(qn)
    if pos >= 0:
        start, end = idx[pos], idx[pos + len(qn) - 1] + 1
        return make_hint(hant_run, hans_run, start, end, 1.0, "exact", "scripture")

    matcher = SequenceMatcher(None, qn, sn, autojunk=False)
    match = matcher.find_longest_match(0, len(qn), 0, len(sn))
    confidence = match.size / max(1, len(qn))
    if match.size >= 4 and confidence >= 0.45:
        start = max(0, idx[match.b] - 2)
        end = min(len(hans_run), idx[match.b + match.size - 1] + 3)
        return make_hint(hant_run, hans_run, start, end, confidence,
                         "variant" if confidence >= 0.80 else "review", "scripture")
    return hint


def pack_batch(rows: list[dict], n: int) -> dict:
    selected = batch_rows(rows, n)
    overlay = {}
    path = batch_path(n)
    if path.exists():
        overlay = {r["id"]: r for r in load_jsonl(path)}
    packed = []
    for row in selected:
        item = dict(row)
        item["variant_hint"] = suggest_text_variant(row)
        if row["id"] in overlay:
            item["existing_overlay"] = overlay[row["id"]]
        packed.append(item)
    _, first, last, label = batch_spec(n)
    return {
        "batch": n, "label": label, "first_id": first, "last_id": last,
        "count": len(selected), "shortlist_sha256": sha256_text(SHORTLIST.read_text(encoding="utf-8")),
        "rows": packed,
    }


def validate_overlay(rows: list[dict], n: int) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    expected = batch_rows(rows, n)
    path = batch_path(n)
    if not path.exists():
        return {"batch": n, "rows": 0, "errors": 1, "warnings": 0,
                "error_list": [f"missing {path.name}"], "warning_list": []}
    overlay = load_jsonl(path)
    ids = [r.get("id") for r in overlay]
    expected_ids = [r["id"] for r in expected]
    if len(ids) != len(set(ids)):
        errors.append("duplicate id")
    if set(ids) != set(expected_ids):
        errors.append(f"id mismatch missing={sorted(set(expected_ids)-set(ids))} extra={sorted(set(ids)-set(expected_ids))}")
    by_id = {r["id"]: r for r in rows}
    quote_translations = {}
    for r in overlay:
        rid = r.get("id", "")
        if rid not in by_id:
            continue
        if r.get("status") != "done":
            errors.append(f"not done {rid}")
        for key in ("note_translation", "quote_translation"):
            if not isinstance(r.get(key), str) or not r[key].strip():
                errors.append(f"missing {key} {rid}")
        if not isinstance(r.get("text_variant"), str):
            errors.append(f"bad text_variant {rid}")
        review = r.get("review")
        if not isinstance(review, dict):
            errors.append(f"missing review {rid}")
        else:
            for key in ("match", "confidence", "source_excerpt", "variant_kind", "evidence", "reviewed_by", "reviewed_at"):
                if key not in review:
                    errors.append(f"review missing {key} {rid}")
            if review.get("match") not in ("exact", "variant", "review"):
                errors.append(f"bad review match {rid}")
            if review.get("variant_kind") not in ("none", "punctuation", "graph", "wording", "missing"):
                errors.append(f"bad variant kind {rid}")
        src = by_id[rid]
        nl = len(r.get("note_translation", ""))
        if nl and not (0.45 * len(src["note"]) <= nl <= 1.8 * len(src["note"])):
            warnings.append(f"translation length {rid} {nl}/{len(src['note'])}")
        qkey = (src["file"], src["section"], src["paragraph"], src["quote"])
        qt = r.get("quote_translation", "")
        if qkey in quote_translations and quote_translations[qkey] != qt:
            errors.append(f"quote translation differs {rid}")
        quote_translations[qkey] = qt
    return {"batch": n, "rows": len(overlay), "errors": len(errors), "warnings": len(warnings),
            "error_list": errors[:30], "warning_list": warnings[:30]}


def validate_all(rows: list[dict]) -> dict:
    results = [validate_overlay(rows, n) for n, *_ in BATCHES]
    return {
        "rows": sum(r["rows"] for r in results),
        "errors": sum(r["errors"] for r in results),
        "warnings": sum(r["warnings"] for r in results),
        "batches": results,
    }


def final_row(src: dict, overlay: dict) -> dict:
    out = {k: src.get(k, "") for k in FINAL_FIELDS}
    for key in ("note_translation", "quote_translation", "text_variant", "status"):
        out[key] = overlay.get(key, "")
    for key in ("source", "note", "tags"):
        if f"{key}_override" in overlay:
            out[key] = overlay[f"{key}_override"]
    return out


def merge_rows(rows: list[dict], existing: list[dict], n: int = 0) -> list[dict]:
    by_id = {r["id"]: r for r in rows}
    if n:
        merged = []
        path = batch_path(n)
        if not path.exists():
            raise ValueError(f"missing {path.name}")
        for overlay in load_jsonl(path):
            if overlay.get("skip"):
                continue
            if overlay["id"] not in by_id:
                raise ValueError(f"unknown overlay id {overlay['id']}")
            merged.append(final_row(by_id[overlay["id"]], overlay))
        return sort_rows(merged)

    merged_by_id = {}
    for r in existing:
        item = dict(r)
        item.setdefault("text_variant", "")
        merged_by_id[item["id"]] = item
    for batch_no, *_ in BATCHES:
        path = batch_path(batch_no)
        if not path.exists():
            continue
        for overlay in load_jsonl(path):
            if overlay.get("skip"):
                continue
            if overlay["id"] not in by_id:
                raise ValueError(f"unknown overlay id {overlay['id']}")
            merged_by_id[overlay["id"]] = final_row(by_id[overlay["id"]], overlay)
    return sort_rows(list(merged_by_id.values()))


def chapter_no(section: str) -> int:
    m = re.search(r"第([一二三四五六七八九十]+)章", section)
    return CN_NUM.get(m.group(1), 99) if m else 99


def yao_no(section: str) -> int:
    order = ["初六", "初九", "六二", "九二", "六三", "九三", "六四", "九四", "六五", "九五", "上六", "上九", "用六", "用九"]
    for i, y in enumerate(order):
        if section.endswith("·" + y):
            return i
    return 99


def section_no(section: str) -> int:
    if section == "卦辞":
        return 0
    if section == "彖传":
        return 1
    if section == "象传":
        return 2
    if section == "文言":
        return 3
    if section.startswith("爻辞·"):
        return 10 + yao_no(section)
    if section.startswith("象传·"):
        return 40 + yao_no(section)
    if section.startswith("系辞"):
        return chapter_no(section)
    return 0


def corpus_sort_key(row: dict) -> tuple:
    f = row["file"]
    m = re.match(r"^(\d{2})_", f)
    if m:
        file_key = (0, int(m.group(1)), "")
    else:
        order = {
            "The_Great_Treatise.md": 1,
            "Treatise_on_the_Trigrams.md": 2,
            "Sequence_of_the_Hexagrams.md": 3,
            "Miscellaneous_Notes_on_the_Hexagrams.md": 4,
        }
        prefix = "系辞上" if row["section"].startswith("系辞上") else "系辞下"
        file_key = (1, order.get(f, 99), prefix)
    return (*file_key, section_no(row["section"]), row.get("paragraph", 0),
            row.get("quote", ""), SOURCE_RANK.get(row.get("source"), 9), row.get("id", ""))


def sort_rows(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=corpus_sort_key)


def render_markdown(rows: list[dict]) -> str:
    rows = sort_rows(rows)
    hex_count = sum(1 for r in rows if re.match(r"^\d{2}_", r["file"]))
    sishu_count = len(rows) - hex_count
    out = [
        "# 注疏表", "",
        "> 主数据为 `注疏表.jsonl`；本文件由 `scripts/build_notes.py render` 生成。",
        f"> 共 {len(rows)} 条：64 卦 {hex_count} 条，四传 {sishu_count} 条（含否卦试点 3 条）。",
        "> 来源以《周易正义》（王弼注、韩康伯注、孔颖达疏）为主；原句以本地 Markdown 为准。",
        "",
    ]
    groups: OrderedDict[tuple, list[dict]] = OrderedDict()
    for r in rows:
        groups.setdefault((r["file"], r["section"], r["paragraph"], r["quote"]), []).append(r)
    for (file, section, paragraph, quote), items in groups.items():
        out.append(f"## {file} · {section}")
        out.append("")
        out.append(f"**原句**：{quote}")
        out.append("")
        variants = []
        for r in items:
            if r.get("text_variant") and r["text_variant"] not in variants:
                variants.append(r["text_variant"])
        if variants:
            out.append(f"**文本差异**：{'；'.join(variants)}")
            out.append("")
        for r in sorted(items, key=lambda x: SOURCE_RANK.get(x["source"], 9)):
            out.append(f"### {r['source']}")
            out.append("")
            out.append(f"**来源**：{r['source']}，{r['source_ref']}")
            out.append("")
            if r.get("source_url"):
                out.append(f"**链接**：{r['source_url']}")
                out.append("")
            out.append("**注疏**：")
            out.append("")
            out.append(f"> {r['note']}")
            out.append("")
            out.append("**白话**：")
            out.append("")
            out.append(f"> {r['note_translation']}")
            out.append("")
        out.append("**原句直译**：")
        out.append("")
        out.append(f"> {items[0]['quote_translation']}")
        out.append("")
    out.extend([
        "---", "",
        "> 重建命令：`python scripts/build_notes.py render`；校验：`python scripts/build_notes.py render --check`。",
        "",
    ])
    return "\n".join(out)


def validate_markdown(text: str, rows: list[dict]) -> list[str]:
    issues = []
    groups = {(r["file"], r["section"], r["paragraph"], r["quote"]) for r in rows}
    if text.count("\n## ") != len(groups):
        issues.append(f"group count {text.count(chr(10)+'## ')} != {len(groups)}")
    if text.count("\n### ") != len(rows):
        issues.append(f"source count {text.count(chr(10)+'### ')} != {len(rows)}")
    if text.count("\n**白话**：") != len(rows):
        issues.append("translation count mismatch")
    if text.count("\n**原句直译**：") != len(groups):
        issues.append("quote translation count mismatch")
    if "待补" in text or "当前为试点" in text:
        issues.append("stale pilot text")
    return issues


def normalized_jsonl(rows: list[dict]) -> str:
    return dump_jsonl(sort_rows(rows))


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    pack = sub.add_parser("pack")
    pack.add_argument("--batch", type=int, required=True)
    check = sub.add_parser("check")
    check.add_argument("--batch", type=int, default=0)
    check.add_argument("--all", action="store_true")
    check.add_argument("--strict", action="store_true")
    merge = sub.add_parser("merge")
    merge.add_argument("--batch", type=int, default=0)
    merge.add_argument("--all", action="store_true")
    merge.add_argument("--expect", type=int, default=0)
    mc = sub.add_parser("merge-check")
    mc.add_argument("--expect", type=int, default=0)
    render = sub.add_parser("render")
    render.add_argument("--check", action="store_true")
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    out = safe_out(args.out)
    rows = load_jsonl(SHORTLIST)
    existing = load_jsonl(EXISTING) if EXISTING.exists() else []

    if args.cmd == "pack":
        result = pack_batch(rows, args.batch)
        emit(json.dumps(result, ensure_ascii=False, indent=1) + "\n", out)
        return
    if args.cmd == "check":
        result = validate_overlay(rows, args.batch) if args.batch else validate_all(rows)
        emit(json.dumps(result, ensure_ascii=False, indent=1) + "\n", out)
        if result["errors"] or (args.strict and result["warnings"]):
            raise SystemExit(1)
        return
    if args.cmd in ("merge", "merge-check"):
        batch_no = args.batch if args.cmd == "merge" else 0
        merged = merge_rows(rows, existing, batch_no)
        if args.expect and len(merged) != args.expect:
            raise SystemExit(f"row count {len(merged)} != {args.expect}")
        if args.cmd == "merge":
            emit(dump_jsonl(merged), out)
        else:
            current = load_jsonl(EXISTING) if EXISTING.exists() else []
            equal = normalized_jsonl(current) == normalized_jsonl(merged)
            result = {"rows": len(merged), "existing_rows": len(current), "equal": equal,
                      "sha256": sha256_text(normalized_jsonl(merged))}
            emit(json.dumps(result, ensure_ascii=False, indent=1) + "\n", out)
            if not equal:
                raise SystemExit(1)
        return
    if args.cmd == "render":
        merged = merge_rows(rows, existing)
        text = render_markdown(merged)
        if args.check:
            current = MARKDOWN.read_text(encoding="utf-8") if MARKDOWN.exists() else ""
            issues = validate_markdown(text, merged)
            result = {"rows": len(merged), "equal": current == text, "issues": issues,
                      "sha256": sha256_text(text)}
            emit(json.dumps(result, ensure_ascii=False, indent=1) + "\n", out)
            if not current == text or issues:
                raise SystemExit(1)
        else:
            emit(text, out)


if __name__ == "__main__":
    main()
