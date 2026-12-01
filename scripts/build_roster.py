#!/usr/bin/env python3
"""Build the corpus charset map and the 281-row vocabulary roster.

Outputs JSON/JSONL to stdout so the caller can persist it with the file tools.
The repository drive (K:) is read-only for command-line processes.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "assets" / "The_Classic_of_Changes"
CHARSET = ROOT / "doc" / "plan" / "语料字表.json"
CAND = ROOT / "doc" / "plan" / "一级多音候选.json"
ROSTER = ROOT / "doc" / "plan" / "字表明细.jsonl"
ROSTER_TSV = ROOT / "doc" / "plan" / "字表明细.tsv"
VOCAB = ROOT / "assets" / "注释" / "易读错字表.json"

TEMP = Path(os.environ.get("TEMP") or os.environ.get("TMP") or "/tmp")
TONGYONG = TEMP / "tongyong.json"
UNIHAN = TEMP / "Unihan.zip"

# Fixed lists copied from doc/plan/01_语料与字表.md (asserted below).
OUTSIDE = list("虩轝禴馀輹愬洊窞嗃蔾繘咷穉扐邅鞶尫戠胏菑稊寘脢頄柅洟臲卼甃刲沬袽揲聦叡斲揜絪熯旉馵輮")
THIRD = list("姤眚祐彖亹咥蔀戋羝觌衎缊畬豮禔鼫蹢藟鬯筤蠃蓏")
SECOND_A = list("亨咎孚攸巽艮遁颐爻蹇蛊睽夬噬贲萃嗑濡渎媾筮蓍羸迩赜偕牝蕃虞豕桡簋憧曳汔")
HEX_SINGLE = set("乾坤屯蒙需讼师比履泰否谦豫随蛊临观贲剥复颐坎离咸恒遁晋睽蹇解损益夬姤萃升困井革鼎震艮渐丰旅巽兑涣节")
TERMS = set("爻彖象卦筮蓍揲扐贞悔吝咎孚眚亨利元攸")

BUCKET_ORDER = ["表外", "三级", "二级", "一级"]


def die(msg: str) -> None:
    print(msg, file=sys.stderr)
    raise SystemExit(1)


def load_tongyong() -> dict[str, int]:
    if not TONGYONG.exists():
        die(f"缺少规范汉字表临时文件：{TONGYONG}")
    data = json.loads(TONGYONG.read_text(encoding="utf-8"))
    wikitext = data["parse"]["wikitext"]
    seq: dict[str, int] = {}
    for m in re.finditer(r"^:(\d{4})\s+(\S)", wikitext, flags=re.M):
        n = int(m.group(1))
        ch = m.group(2)
        if not ("\u4e00" <= ch <= "\u9fff"):
            continue
        seq.setdefault(ch, n)
    if len(seq) < 7800:
        die(f"规范汉字表解析异常：仅 {len(seq)} 字")
    return seq


def load_unihan_mandarin() -> dict[str, str]:
    if not UNIHAN.exists():
        print(f"warning: 缺少 {UNIHAN}，读音提示留空", file=sys.stderr)
        return {}
    out: dict[str, str] = {}
    with zipfile.ZipFile(UNIHAN) as z:
        for line in z.read("Unihan_Readings.txt").decode("utf-8").splitlines():
            if line.startswith("#") or "\t" not in line:
                continue
            cp, field, value = line.split("\t", 2)
            if field == "kMandarin":
                out[chr(int(cp[2:], 16))] = value
    return out


def iter_corpus():
    for path in sorted(CORPUS.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        body = "\n".join(
            line for line in text.splitlines() if not line.startswith(("#", ">", "---"))
        )
        body = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", body)
        yield path.name, body


def build_stats():
    freq: collections.Counter[str] = collections.Counter()
    files: dict[str, list[str]] = collections.defaultdict(list)
    bodies: dict[str, str] = {}
    for name, body in iter_corpus():
        bodies[name] = body
        for ch in body:
            if "\u4e00" <= ch <= "\u9fff":
                freq[ch] += 1
                if name not in files[ch]:
                    files[ch].append(name)
    return freq, files, bodies


def first_context(bodies: dict[str, str], files: dict[str, list[str]], ch: str) -> tuple[str, str]:
    for name in files.get(ch, []):
        for line in bodies[name].splitlines():
            for seg in re.split(r"[。！？；]", line):
                if ch in seg:
                    seg = seg.replace("**", "").strip().strip("，、：；")
                    i = seg.index(ch)
                    start = max(0, i - 12)
                    end = min(len(seg), i + 14)
                    ctx = seg[start:end].strip("，、：；。！？’‘“” ")
                    return name, ctx
    return (files.get(ch, [""])[0], "")


def resolve_file(bodies: dict[str, str], files: dict[str, list[str]], ch: str, context: str) -> str:
    if not context:
        return files.get(ch, [""])[0]
    for name in files.get(ch, []):
        body = bodies[name].replace("**", "")
        for seg in re.split(r"[；]", context):
            seg = seg.strip().strip("，、：；")
            if seg and seg in body:
                return name
    return files.get(ch, [""])[0]


def read_candidates() -> tuple[list[dict], list[dict]]:
    data = json.loads(CAND.read_text(encoding="utf-8"))
    a = [e for e in data["entries"] if e["level"] == "A"]
    b = [e for e in data["entries"] if e["level"] == "B"]
    return a, b


def guess_types(ch: str, bucket: str, grade: str, reason: str, pinyin: str) -> list[str]:
    types: list[str] = []
    if ch in HEX_SINGLE:
        types.append("卦名")
    if ch in TERMS:
        types.append("术语")
    if "通" in reason:
        types.append("通假")
    if "/" in pinyin or "多音" in reason:
        types.append("多音")
    if bucket in ("表外", "三级"):
        types.append("生僻")
    if not types:
        types.append("难词" if grade == "A" else "名物")
    return types


def reason_code(ch: str, bucket: str, grade: str) -> str:
    if bucket == "表外":
        return "表外生僻"
    if bucket == "三级":
        return "三级生僻"
    if bucket == "二级":
        if grade == "B":
            return "二级常用"
        if ch in HEX_SINGLE:
            return "二级卦名"
        if ch in TERMS:
            return "二级术语"
        return "二级难词"
    return "一级破读" if grade == "A" else "一级易误读"


def make_rows() -> list[dict]:
    seq = load_tongyong()
    mandarin = load_unihan_mandarin()
    freq, files, bodies = build_stats()
    corpus_chars = set(freq)

    # classify corpus characters
    bucket_of: dict[str, str] = {}
    for ch in corpus_chars:
        n = seq.get(ch)
        if n is None:
            bucket_of[ch] = "表外"
        elif n <= 3500:
            bucket_of[ch] = "一级"
        elif n <= 6500:
            bucket_of[ch] = "二级"
        else:
            bucket_of[ch] = "三级"

    counts = collections.Counter(bucket_of.values())
    expected = {"一级": 1085, "二级": 169, "三级": 22, "表外": 42}
    if dict(counts) != expected:
        die(f"分桶不符：{dict(counts)} != {expected}")

    for name, chars, bucket in (
        ("表外", OUTSIDE, "表外"),
        ("三级", THIRD, "三级"),
        ("二级A", SECOND_A, "二级"),
    ):
        if len(set(chars)) != len(chars):
            die(f"{name} 名单有重复")
        missing = [c for c in chars if c not in corpus_chars]
        if missing:
            die(f"{name} 名单不在语料中：{missing}")
        wrong = [c for c in chars if bucket_of[c] != bucket]
        if wrong:
            die(f"{name} 分桶不符：{wrong}")
    if len(OUTSIDE) != 42 or len(THIRD) != 22 or len(SECOND_A) != 35:
        die(f"名单长度不符：表外{len(OUTSIDE)} 三级{len(THIRD)} 二级A{len(SECOND_A)}")

    cand_a, cand_b = read_candidates()
    if len(cand_a) != 31 or len(cand_b) != 17:
        die(f"一级候选数不符：A{len(cand_a)} B{len(cand_b)}")
    if any(e["char"] not in corpus_chars for e in cand_a + cand_b):
        die("一级候选中有字不在语料中")

    pilot = set()
    if VOCAB.exists():
        pilot = {e["char"] for e in json.loads(VOCAB.read_text(encoding="utf-8"))["entries"]}

    rows: list[dict] = []

    def add(ch: str, bucket: str, grade: str, batch: str, pinyin: str = "", reason: str = "", context: str = ""):
        n = seq.get(ch)
        if context:
            ctx = context
            file_name = resolve_file(bodies, files, ch, context)
        else:
            file_name, ctx = first_context(bodies, files, ch)
        rows.append(
            {
                "char": ch,
                "bucket": bucket,
                "seq": n,
                "grade": grade,
                "batch": batch,
                "freq": freq[ch],
                "file": file_name,
                "n_files": len(files.get(ch, [])),
                "context": ctx,
                "pinyin_hint": pinyin or mandarin.get(ch, ""),
                "types": guess_types(ch, bucket, grade, reason, pinyin),
                "reason_code": reason_code(ch, bucket, grade),
                "status": "done" if ch in pilot else "planned",
            }
        )

    # A: 表外 42 -> A01/A02
    for i, ch in enumerate(OUTSIDE):
        add(ch, "表外", "A", "A01" if i < 21 else "A02")
    # A: 三级 22 -> A03
    for ch in THIRD:
        add(ch, "三级", "A", "A03")
    # A: 二级 35 -> A04/A05
    for i, ch in enumerate(SECOND_A):
        add(ch, "二级", "A", "A04" if i < 18 else "A05")
    # A: 一级 31 -> A06/A07
    for i, e in enumerate(cand_a):
        add(e["char"], "一级", "A", "A06" if i < 16 else "A07", e.get("pinyin", ""), e.get("reason", ""), e.get("context", ""))

    # B: 二级 134 -> B01-B04
    second_b = [c for c in corpus_chars if bucket_of[c] == "二级" and c not in set(SECOND_A)]
    second_b.sort(key=lambda c: (-freq[c], c))
    if len(second_b) != 134:
        die(f"二级 B 应为 134，实为 {len(second_b)}")
    cuts = [(0, 34, "B01"), (34, 68, "B02"), (68, 101, "B03"), (101, 134, "B04")]
    for start, end, batch in cuts:
        for ch in second_b[start:end]:
            add(ch, "二级", "B", batch)

    # B: 一级 17 -> B05
    for e in cand_b:
        add(e["char"], "一级", "B", "B05", e.get("pinyin", ""), e.get("reason", ""), e.get("context", ""))

    # validation
    chars = [r["char"] for r in rows]
    if len(rows) != 281 or len(set(chars)) != 281:
        die(f"明细应为 281 行且唯一，实为 {len(rows)} 行 / {len(set(chars))} 字")
    a = [r for r in rows if r["grade"] == "A"]
    b = [r for r in rows if r["grade"] == "B"]
    if len(a) != 130 or len(b) != 151:
        die(f"A/B 应为 130/151，实为 {len(a)}/{len(b)}")
    return rows


def dump_charset(doc: dict) -> None:
    """Pretty output with ~100 entries per line, so the file tool can read it."""
    meta = json.dumps(doc["meta"], ensure_ascii=False, separators=(",", ":"))
    items = [
        f"{json.dumps(c, ensure_ascii=False)}:{json.dumps(v)}"
        for c, v in doc["chars"].items()
    ]
    print('{"meta":' + meta + ',"chars":{')
    for i in range(0, len(items), 100):
        chunk = ",".join(items[i : i + 100])
        suffix = "," if i + 100 < len(items) else ""
        print(chunk + suffix)
    print("}}")


def cmd_charset() -> None:
    seq = load_tongyong()
    freq, _, _ = build_stats()
    missing = [c for c in freq if c not in seq]
    if len(missing) != 42:
        die(f"表外字应为 42，实为 {len(missing)}：{''.join(missing)}")
    ordered = sorted(freq, key=lambda c: (seq.get(c) is None, seq.get(c) or 0, c))
    doc = {
        "meta": {
            "source": "维基文库《通用规范汉字表》",
            "corpus": "assets/The_Classic_of_Changes",
            "total": len(ordered),
            "levels": {"一级": 1085, "二级": 169, "三级": 22, "表外": 42},
        },
        "chars": {c: seq.get(c) for c in ordered},
    }
    dump_charset(doc)


def cmd_roster() -> None:
    rows = make_rows()
    meta = {
        "_meta": {
            "total": len(rows),
            "a": sum(1 for r in rows if r["grade"] == "A"),
            "b": sum(1 for r in rows if r["grade"] == "B"),
            "generated": "2026-12-01",
            "source": "doc/plan/01_语料与字表.md",
        }
    }
    print(json.dumps(meta, ensure_ascii=False, separators=(",", ":")))
    for r in rows:
        print(json.dumps(r, ensure_ascii=False, separators=(",", ":")))


def cmd_tsv() -> None:
    rows = make_rows()
    cols = ("char", "bucket", "grade", "batch", "freq")
    print("\t".join(cols))
    for r in rows:
        print("\t".join(str(r[c]) for c in cols))


def cmd_check() -> None:
    seq = load_tongyong()
    freq, files, bodies = build_stats()
    if not ROSTER_TSV.exists():
        die(f"缺少 {ROSTER_TSV}")
    import csv

    with ROSTER_TSV.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    issues = []
    if len(rows) != 281:
        issues.append(f"rows={len(rows)}")
    chars = [r["char"] for r in rows]
    if len(set(chars)) != len(chars):
        issues.append("duplicate chars")
    for r in rows:
        ch = r["char"]
        if ch not in freq:
            issues.append(f"{ch}: not in corpus")
            continue
        n = seq.get(ch)
        bucket = "表外" if n is None else ("一级" if n <= 3500 else "二级" if n <= 6500 else "三级")
        if r["bucket"] != bucket:
            issues.append(f"{ch}: bucket {r['bucket']} != {bucket}")
        if int(r["freq"]) != freq[ch]:
            issues.append(f"{ch}: freq {r['freq']} != {freq[ch]}")
        if "file" in r and r["file"] and r["file"] not in files.get(ch, []):
            issues.append(f"{ch}: file {r['file']} not in {files.get(ch)}")
        if "context" in r and r["context"]:
            body = bodies.get(r.get("file", ""), "").replace("**", "")
            segs = [s.strip().strip("，、：；") for s in r["context"].split("；") if s.strip()]
            if not any(s in body for s in segs):
                issues.append(f"{ch}: context miss in {r.get('file')}")
        for key in ("batch", "grade"):
            if not r.get(key):
                issues.append(f"{ch}: empty {key}")
    a = sum(1 for r in rows if r["grade"] == "A")
    b = sum(1 for r in rows if r["grade"] == "B")
    batches = collections.Counter(r["batch"] for r in rows)
    summary = {"rows": len(rows), "a": a, "b": b, "batches": dict(sorted(batches.items()))}
    print(json.dumps({"summary": summary, "issues": issues}, ensure_ascii=False, indent=1))
    if issues:
        raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--charset", action="store_true")
    group.add_argument("--roster", action="store_true")
    group.add_argument("--tsv", action="store_true")
    group.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.charset:
        cmd_charset()
    elif args.roster:
        cmd_roster()
    elif args.tsv:
        cmd_tsv()
    else:
        cmd_check()


if __name__ == "__main__":
    main()
