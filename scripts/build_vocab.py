#!/usr/bin/env python3
"""Assemble, validate and render the 281-entry vocabulary.

Reads the roster TSV, the zdic cache and the hand-written entries, then emits
JSON/Markdown to stdout. The repository drive is read-only for command-line
processes; the caller persists files with the file tools.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROSTER = ROOT / "doc" / "plan" / "字表明细.tsv"
CHARSET = ROOT / "doc" / "plan" / "语料字表.json"
CAND = ROOT / "doc" / "plan" / "一级多音候选.json"
VOCAB = ROOT / "assets" / "注释" / "易读错字表.json"

TEMP = Path(os.environ.get("TEMP") or os.environ.get("TMP") or "/tmp")
CACHE = TEMP / "yijing_notes" / "zdic"

sys.path.insert(0, str(ROOT / "scripts"))
from build_roster import build_stats, iter_corpus  # noqa: E402

PENDING = {"char": "__PENDING__"}
KANGXI_KEYS = ("易", "卦", "彖", "象", "說文", "释名", "本義", "正義", "注")
HEX_FILES = {}
for _p in (ROOT / "assets" / "The_Classic_of_Changes").glob("??_*.md"):
    _name = _p.stem.split("_", 1)[1]
    if len(_name) == 1:
        HEX_FILES[_name] = _p.name


def load_roster() -> list[dict]:
    with ROSTER.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    for r in rows:
        r["freq"] = int(r["freq"])
    return rows


def load_charset() -> dict[str, int | None]:
    data = json.loads(CHARSET.read_text(encoding="utf-8"))
    return data["chars"]


def load_candidates() -> dict[str, dict]:
    data = json.loads(CAND.read_text(encoding="utf-8"))
    return {e["char"]: e for e in data["entries"]}


def load_vocab() -> dict:
    return json.loads(VOCAB.read_text(encoding="utf-8"))


def load_cache(char: str) -> dict:
    p = CACHE / f"{char}.json"
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def excerpt(text: str, limit: int, keywords: tuple[str, ...] = ()) -> tuple[str, bool]:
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


def enrich(entry: dict, roster: dict[str, dict], charset: dict[str, int | None], bodies: dict[str, str], files: dict[str, list[str]], contexts: dict[str, tuple[str, str]], cand: dict[str, dict]) -> dict:
    ch = entry["char"]
    r = roster[ch]
    file_name, ctx = contexts.get(ch, ("", ""))
    if ch in cand:
        file_name = cand[ch].get("file", file_name).split("、")[0]
        ctx = cand[ch].get("context", ctx)
    elif ch in HEX_FILES and HEX_FILES[ch] in bodies:
        from build_roster import first_context

        file_name = HEX_FILES[ch]
        _, ctx = first_context({file_name: bodies[file_name]}, {ch: [file_name]}, ch)
    entry.setdefault("traditional", ch)
    entry["bucket"] = r["bucket"]
    entry["seq"] = charset.get(ch)
    entry["freq"] = r["freq"]
    entry["batch"] = r["batch"]
    entry["file"] = file_name
    entry["n_files"] = len(files.get(ch, []))
    entry["context"] = ctx
    entry.setdefault("types", [])
    entry.setdefault("note", "")
    entry.setdefault("status", "draft")
    cache = load_cache(ch)
    d = cache.get("dict", {})
    is_a = entry.get("level") == "A"
    sw, sw_cut = excerpt(d.get("shuowen", ""), 300 if is_a else 150)
    kx, kx_cut = excerpt(d.get("kangxi", ""), 500 if is_a else 200, KANGXI_KEYS)
    entry["dict"] = {
        "modern": d.get("modern", ""),
        "shuowen": sw,
        "kangxi": kx,
        "excerpt": sw_cut or kx_cut,
        "truncated": kx_cut,
        "full_kangxi_len": len(d.get("kangxi", "")),
        "swjz_ref": d.get("swjz_ref", ""),
        "kx_ref": d.get("kx_ref", ""),
        "shuowen_from": d.get("shuowen_from"),
        "kangxi_from": d.get("kangxi_from"),
    }
    entry["source_url"] = cache.get("source_url", f"https://www.zdic.net/hans/{ch}")
    return entry


def build_contexts(rows: list[dict]):
    from build_roster import first_context

    freq, files, bodies = build_stats()
    contexts = {}
    for r in rows:
        contexts[r["char"]] = first_context(bodies, files, r["char"])
    return freq, files, bodies, contexts


def bootstrap() -> None:
    rows = load_roster()
    roster = {r["char"]: r for r in rows}
    charset = load_charset()
    cand = load_candidates()
    _, files, bodies, contexts = build_contexts(rows)
    old = load_vocab()
    entries = []
    for e in old.get("entries", []):
        if e.get("char") == "__PENDING__":
            continue
        entries.append(enrich(e, roster, charset, bodies, files, contexts, cand))
    meta = {
        "version": "1.0.0",
        "generated": "2026-12-01",
        "corpus": "assets/The_Classic_of_Changes",
        "total_entries": 281,
        "levels": {"A": 130, "B": 151},
        "sources": {
            "三典": "汉典",
            "url_pattern": "https://www.zdic.net/hans/{字}",
            "note": "《说文》《康熙》保留来源原文；A 级康熙取与《易》相关的节引（≤500 字），B 级摘要（≤200 字），完整文本见 source_url。",
        },
        "schema": {
            "entry": ["char", "traditional", "bucket", "seq", "freq", "file", "n_files", "context", "level", "types", "readings", "dict", "note", "source_url", "status"],
            "pending": "__PENDING__",
        },
    }
    doc = {"meta": meta, "entries": entries + [PENDING]}
    text = json.dumps(doc, ensure_ascii=False, indent=1)
    text = re.sub(r'\{\s*"char": "__PENDING__"\s*\}', '{"char":"__PENDING__"}', text)
    print(text)


def context_hit(entry: dict, bodies: dict[str, str]) -> bool:
    file_name = entry.get("file", "")
    body = bodies.get(file_name, "").replace("**", "")
    if not body:
        return False
    chunks = []
    for r in entry.get("readings", []):
        chunks.extend(re.split(r"[；]", r.get("context", "")))
    chunks.append(entry.get("context", ""))
    for seg in chunks:
        seg = seg.strip().strip("，、：；。！？‘’“” ")
        if seg and seg in body:
            return True
    return False


def check(allow_pending: bool) -> None:
    rows = load_roster()
    roster = {r["char"]: r for r in rows}
    charset = load_charset()
    _, files, bodies, _ = build_contexts(rows)
    doc = load_vocab()
    entries = [e for e in doc.get("entries", []) if e.get("char") != "__PENDING__"]
    pending = any(e.get("char") == "__PENDING__" for e in doc.get("entries", []))
    issues = []
    chars = [e.get("char", "") for e in entries]
    if len(set(chars)) != len(chars):
        issues.append("duplicate chars")
    unknown = [c for c in chars if c not in roster]
    if unknown:
        issues.append(f"unknown chars: {''.join(unknown)}")
    for e in entries:
        ch = e.get("char", "")
        if ch not in roster:
            continue
        r = roster[ch]
        for key in ("level", "types", "readings", "dict", "source_url", "status"):
            if key not in e:
                issues.append(f"{ch}: missing {key}")
        if e.get("level") != r["grade"]:
            issues.append(f"{ch}: level {e.get('level')} != {r['grade']}")
        if e.get("bucket") != r["bucket"]:
            issues.append(f"{ch}: bucket {e.get('bucket')} != {r['bucket']}")
        if e.get("freq") != r["freq"]:
            issues.append(f"{ch}: freq {e.get('freq')} != {r['freq']}")
        readings = e.get("readings") or []
        if not readings:
            issues.append(f"{ch}: no readings")
        for rd in readings:
            for key in ("pinyin", "context", "meaning"):
                if not rd.get(key):
                    issues.append(f"{ch}: reading missing {key}")
        d = e.get("dict") or {}
        for key in ("modern", "shuowen", "kangxi"):
            if key not in d:
                issues.append(f"{ch}: dict missing {key}")
        if e.get("level") == "A":
            if len(e.get("note", "")) < 20:
                issues.append(f"{ch}: A note too short")
            if not (d.get("shuowen") or d.get("kangxi")):
                if e.get("status") not in ("partial", "not_found"):
                    issues.append(f"{ch}: A has no shuowen/kangxi but status={e.get('status')}")
        else:
            if not (d.get("modern") or d.get("shuowen") or d.get("kangxi")):
                issues.append(f"{ch}: B has empty dict")
        if not e.get("source_url", "").startswith("https://www.zdic.net/hans/"):
            issues.append(f"{ch}: bad source_url")
        if not context_hit(e, bodies):
            issues.append(f"{ch}: context miss in {e.get('file')}")
        if e.get("file") not in files.get(ch, []):
            issues.append(f"{ch}: file {e.get('file')} not in {files.get(ch)}")
    a = sum(1 for e in entries if e.get("level") == "A")
    b = sum(1 for e in entries if e.get("level") == "B")
    if a > 130 or b > 151:
        issues.append(f"counts A{a}/B{b} exceed 130/151")
    if not allow_pending:
        if len(entries) != 281 or a != 130 or b != 151 or pending:
            issues.append(f"incomplete: entries={len(entries)} A={a} B={b} pending={pending}")
    summary = {
        "entries": len(entries),
        "a": a,
        "b": b,
        "pending": pending,
        "remaining": 281 - len(entries),
        "issues": issues,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if issues:
        raise SystemExit(1)


def esc(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text.replace("|", "\\|")


def clip(text: str, n: int) -> str:
    text = re.sub(r"\s+", "", text or "")
    return text if len(text) <= n else text[:n] + "……"


def render_entry(e: dict, grade: str, header: bool = False) -> None:
    ch = e["char"]
    if grade == "A":
        pinyin = "｜".join(rd.get("pinyin", "") for rd in e.get("readings", []))
        meaning = "；".join(f"{rd.get('pinyin','')}：{rd.get('meaning','').rstrip('。')}" for rd in e.get("readings", []))
        sw = e.get("dict", {}).get("shuowen", "")
        kx = e.get("dict", {}).get("kangxi", "")
        sw_from = e.get("dict", {}).get("shuowen_from")
        kx_from = e.get("dict", {}).get("kangxi_from")
        supplement = e.get("dict", {}).get("source_supplement", "")
        print(f"## {ch}\n")
        print(f"- **拼音**：{pinyin}")
        print(f"- **语境**：{e.get('context') or (e.get('readings') or [{}])[0].get('context','')}")
        print(f"- **释义**：{meaning}")
        print(f"- **说文**：{clip(sw, 240) or '《说文》未收'}{f'（据「{sw_from}」）' if sw_from else ''}")
        print(f"- **康熙**：{clip(kx, 320) or '《康熙》未收'}{f'（据「{kx_from}」）' if kx_from else ''}")
        if supplement:
            print(f"- **补证**：{clip(supplement, 320)}")
        print(f"- **辨析**：{e.get('note','')}")
        print()
    else:
        rd = (e.get("readings") or [{}])[0]
        sw = clip(e.get("dict", {}).get("shuowen", ""), 50)
        kx = clip(e.get("dict", {}).get("kangxi", ""), 70)
        supplement = clip(e.get("dict", {}).get("source_supplement", ""), 90)
        summary = "；".join(x for x in (f"说文：{sw}" if sw else "", f"康熙：{kx}" if kx else "", f"补证：{supplement}" if supplement else "") if x) or "—"
        print(f"| {ch} | {esc(rd.get('pinyin',''))} | {esc(rd.get('meaning',''))} | {esc(summary)} | {esc(e.get('file','').replace('.md',''))} |")


BUCKET_ORDER = {"一级": 0, "二级": 1, "三级": 2, "表外": 3}


def corpus_order() -> dict[str, tuple[int, int]]:
    pos: dict[str, tuple[int, int]] = {}
    for i, (_, body) in enumerate(iter_corpus()):
        for j, ch in enumerate(body):
            if ch not in pos:
                pos[ch] = (i, j)
    return pos


def render_all(grade: str, bucket: str, offset: int, limit: int, header: bool) -> None:
    entries = [e for e in load_vocab().get("entries", []) if e.get("level") == grade]
    order = corpus_order()
    entries.sort(key=lambda e: order.get(e.get("char", ""), (9999, 9999)))
    if bucket:
        entries = [e for e in entries if e.get("bucket") == bucket]
    if offset:
        entries = entries[offset:]
    if limit:
        entries = entries[:limit]
    if grade == "B" and header:
        print("| 字 | 拼音 | 一句义 | 三典摘要 | 篇目 |")
        print("| --- | --- | --- | --- | --- |")
    for e in entries:
        render_entry(e, grade)


def render(batch: str, header: bool) -> None:
    rows = load_roster()
    order = [r["char"] for r in rows if r["batch"] == batch]
    by_char = {e["char"]: e for e in load_vocab().get("entries", []) if e.get("char") != "__PENDING__"}
    missing = [c for c in order if c not in by_char]
    if missing:
        print(f"warning: {batch} missing {len(missing)}: {''.join(missing)}", file=sys.stderr)
    grade = rows[[r["batch"] for r in rows].index(batch)]["grade"] if rows else "A"
    if grade == "B" and header:
        print("| 字 | 拼音 | 一句义 | 三典摘要 | 篇目 |")
        print("| --- | --- | --- | --- | --- |")
    for ch in order:
        e = by_char.get(ch)
        if e:
            render_entry(e, grade)


def main() -> None:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--bootstrap", action="store_true")
    group.add_argument("--check", action="store_true")
    group.add_argument("--render", default="")
    group.add_argument("--render-b", default="")
    group.add_argument("--render-all", action="store_true")
    parser.add_argument("--grade", choices=["A", "B"], default="A")
    parser.add_argument("--bucket", default="")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--allow-pending", action="store_true")
    parser.add_argument("--header", action="store_true")
    args = parser.parse_args()
    if args.bootstrap:
        bootstrap()
    elif args.check:
        check(args.allow_pending)
    elif args.render_all:
        render_all(args.grade, args.bucket, args.offset, args.limit, args.header)
    elif args.render:
        render(args.render, args.header)
    else:
        render(args.render_b, args.header)


if __name__ == "__main__":
    main()
