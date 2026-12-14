#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从人工校订的源生成三种交付物共用的数据集。

输入（人类可编辑的源，不得由本脚本之外的程序改写）：
    assets/The_Classic_of_Changes/NN_卦名.md   64 篇卦文件
    assets/The_Classic_of_Changes/<传>.md      4 篇易传
    assets/注释/注疏表.jsonl                   216 条注疏
    assets/注释/易读错字表.json                281 条字词

输出（构建产物，入库但标注 generated；任何工具不得手改）：
    data/hexagrams.json    64 卦，含自下而上的六爻二进制
    data/treatises.json    4 篇易传，按段落切分
    data/notes.json       216 条注疏，附卦序外键
    data/words.json       281 条字词
    data/meta.json        版本、计数、各产物 sha256

用法：
    python tools/build_dataset.py            # 生成
    python tools/build_dataset.py --check    # 只校验源与产物是否自洽
    python tools/build_dataset.py --verify-web <path/to/hexagrams.json>
                                             # 与既有 Web 样机产物逐字段比对

设计约束见 doc/adr/0003-single-generated-dataset.md。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_CLASSIC = ROOT / "assets" / "The_Classic_of_Changes"
SRC_NOTES = ROOT / "assets" / "注释" / "注疏表.jsonl"
SRC_WORDS = ROOT / "assets" / "注释" / "易读错字表.json"
OUT_DIR = ROOT / "data"

DATASET_VERSION = "1.0.0"

# 八卦三画，自下而上记 1=阳 0=阴。
TRIGRAMS = {
    "乾": (1, 1, 1),
    "兑": (1, 1, 0),
    "离": (1, 0, 1),
    "震": (1, 0, 0),
    "巽": (0, 1, 1),
    "坎": (0, 1, 0),
    "艮": (0, 0, 1),
    "坤": (0, 0, 0),
}

# 八卦所象，用于生成通称「水雷屯」这类全名。
NATURES = {
    "乾": "天",
    "坤": "地",
    "震": "雷",
    "巽": "风",
    "坎": "水",
    "离": "火",
    "艮": "山",
    "兑": "泽",
}

# 易传四篇：文件名 → (id, 标题)
TREATISES = {
    "The_Great_Treatise.md": ("xici", "系辞"),
    "Treatise_on_the_Trigrams.md": ("shuogua", "说卦"),
    "Sequence_of_the_Hexagrams.md": ("xugua", "序卦"),
    "Miscellaneous_Notes_on_the_Hexagrams.md": ("zagua", "杂卦"),
}

HEX_FILE_RE = re.compile(r"^(\d{2})_([^.]+)\.md$")
TITLE_RE = re.compile(r"^#\s+(?P<symbol>\S+)\s+(?P<name>\S+)\s*$")
META_RE = re.compile(r"^>\s*第(?P<ordinal>[^卦]+)卦\s*·\s*(?P<lower>\S)下(?P<upper>\S)上\s*$")
YAO_RE = re.compile(r"^###\s+(?P<title>\S+)\s*$")
XIAOXIANG_RE = re.compile(r"^>\s*\*\*小象\*\*[：:]\s*(?P<text>.+?)\s*$")
BOLD_HEAD_RE = re.compile(r"^\*\*(?P<name>[^*]+)\*\*[：:]\s*(?P<rest>.*)$", re.S)


def die(msg: str) -> None:
    print(f"[错误] {msg}", file=sys.stderr)
    raise SystemExit(1)


def read_text(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if text.startswith("\ufeff"):
        die(f"{path.name} 含 UTF-8 BOM")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def strip_source_block(text: str) -> str:
    """去掉篇末的 `---` 分隔线与维基文库来源块。

    来源块是语料自带的溯源信息，若留在正文里会污染最后一节
    （乾坤的「文言」、其余卦的「上爻」）；`raw` 字段仍保留原文。
    """
    lines = text.split("\n")
    cut = None
    for pos in range(len(lines) - 1, -1, -1):
        stripped = lines[pos].strip()
        if not stripped:
            continue
        if re.match(r"^>\s*来源[：:]", stripped):
            cut = pos
            continue
        if re.fullmatch(r"-{3,}", stripped) and cut is not None:
            cut = pos
            continue
        break
    if cut is None:
        return text
    return "\n".join(lines[:cut]).rstrip("\n")


def split_sections(text: str) -> dict[str, str]:
    """按二级标题切分，返回 {标题: 正文}。"""
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in text.split("\n"):
        if line.startswith("## "):
            current = line[3:].strip()
            if current in sections:
                die(f"重复的二级标题：{current}")
            sections[current] = []
        elif current is not None:
            sections[current].append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items()}


def paragraphs(body: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]


def yao_value(char: str) -> int | None:
    """由爻题里的九/六判断阴阳：九为阳。"""
    if "九" in char:
        return 1
    if "六" in char:
        return 0
    return None


def parse_hexagram(path: Path, index: int) -> dict:
    text = read_text(path)
    body = strip_source_block(text)
    lines = body.split("\n")
    if not lines:
        die(f"{path.name} 为空")

    m = TITLE_RE.match(lines[0])
    if not m:
        die(f"{path.name} 首行不是 `# ䷀ 卦名` 形式：{lines[0]!r}")
    symbol, name = m.group("symbol"), m.group("name")

    meta = META_RE.match(lines[2]) if len(lines) > 2 else None
    if not meta:
        die(f"{path.name} 第三行不是 `> 第N卦 · X下Y上` 形式")
    lower, upper = meta.group("lower"), meta.group("upper")
    for tri in (lower, upper):
        if tri not in TRIGRAMS:
            die(f"{path.name} 出现未知的经卦 {tri}")

    sections = split_sections(body)
    for required in ("卦辞", "彖传", "象传", "爻辞"):
        if required not in sections:
            die(f"{path.name} 缺少 `## {required}`")

    # 卦辞：去掉卦名外的加粗标记，保留「卦名：……」
    judgment_paras = paragraphs(sections["卦辞"])
    if not judgment_paras:
        die(f"{path.name} 卦辞为空")
    # 卦辞分段在源里按句读断开，呈现时合为一段；卦名两侧的加粗标记一律去掉，
    # 与既有 Web 数据保持一致。
    judgment = "".join(re.sub(r"\*\*(.+?)\*\*", r"\1", p) for p in judgment_paras)

    tuan = "\n\n".join(paragraphs(sections["彖传"]))
    xiang = "\n\n".join(paragraphs(sections["象传"]))

    # 爻辞：每个三级标题一条，小象以引用块附在正文后
    yao: list[dict] = []
    current: dict | None = None
    for line in sections["爻辞"].split("\n"):
        ym = YAO_RE.match(line)
        if ym:
            if current:
                yao.append(current)
            current = {"name": ym.group("title"), "text": "", "xiang": ""}
            continue
        if current is None:
            continue
        xm = XIAOXIANG_RE.match(line)
        if xm:
            current["xiang"] = xm.group("text").strip()
            continue
        if line.strip():
            current["text"] = (current["text"] + " " + line.strip()).strip()
    if current:
        yao.append(current)

    for y in yao:
        y["text"] = re.sub(r"\s+", " ", y["text"]).strip()
        y["xiang"] = re.sub(r"\s+", " ", y["xiang"]).strip()
        y["title"] = y["name"]  # Q17 的派生字段，便于按爻题直接检索
        if not y["text"]:
            die(f"{path.name} 的「{y['name']}」没有爻辞正文")

    body_yao = [y for y in yao if y["name"] not in ("用九", "用六")]
    if len(body_yao) != 6:
        die(f"{path.name} 有 {len(body_yao)} 条非用爻，应为 6 条")

    # 二进制由上下经卦决定，再用爻题交叉校验，任一处不符即报错。
    bits = list(TRIGRAMS[lower]) + list(TRIGRAMS[upper])
    for pos, y in enumerate(body_yao):
        want = yao_value(y["name"])
        if want is None:
            die(f"{path.name} 的爻题「{y['name']}」无法判断阴阳")
        if want != bits[pos]:
            die(
                f"{path.name} 第{pos + 1}爻：爻题「{y['name']}」为"
                f"{'阳' if want else '阴'}，但 {lower}下{upper}上 推出"
                f"{'阳' if bits[pos] else '阴'}"
            )

    nature_lower, nature_upper = NATURES[lower], NATURES[upper]
    full_name = (
        f"{name}为{nature_lower}" if lower == upper else f"{nature_upper}{nature_lower}{name}"
    )

    return {
        "index": index,
        "file": path.name,
        "name": name,
        "fullName": full_name,
        "symbol": symbol,
        "upper": upper,
        "lower": lower,
        "upperNature": nature_upper,
        "lowerNature": nature_lower,
        "lines": bits,
        "judgment": judgment,
        "tuan": tuan,
        "xiang": xiang,
        "yao": yao,
        "wenyan": "\n\n".join(paragraphs(sections.get("文言", ""))),
        "raw": text,
    }


def load_hexagrams() -> list[dict]:
    files: list[tuple[int, Path]] = []
    for path in sorted(SRC_CLASSIC.glob("*.md")):
        if path.name in TREATISES:
            continue
        m = HEX_FILE_RE.match(path.name)
        if not m:
            die(f"无法识别的文件名：{path.name}")
        files.append((int(m.group(1)), path))

    if len(files) != 64:
        die(f"应有 64 篇卦文件，实得 {len(files)} 篇")

    indexes = [i for i, _ in files]
    if indexes != list(range(1, 65)):
        missing = sorted(set(range(1, 65)) - set(indexes))
        die(f"卦序不连续，缺少 {missing}")

    hexagrams = [parse_hexagram(path, idx) for idx, path in files]

    seen_bits = {}
    for h in hexagrams:
        key = tuple(h["lines"])
        if key in seen_bits:
            die(f"卦 {h['index']} 与 {seen_bits[key]} 的六爻二进制相同")
        seen_bits[key] = h["index"]
    if len({h["name"] for h in hexagrams}) != 64:
        die("卦名有重复")
    return hexagrams


def load_treatises() -> list[dict]:
    out = []
    for fname, (tid, title) in TREATISES.items():
        path = SRC_CLASSIC / fname
        if not path.exists():
            die(f"缺少易传文件 {fname}")
        text = read_text(path)
        body_text = strip_source_block(text)
        body = split_sections(body_text)
        out.append(
            {
                "id": tid,
                "title": title,
                "file": fname,
                "sections": {k: paragraphs(v) for k, v in body.items()},
                "paragraphs": paragraphs(
                    "\n".join(
                        line for line in body_text.split("\n") if not line.startswith("#")
                    )
                ),
                "raw": text,
            }
        )
    return out


def load_notes(hexagrams: list[dict]) -> list[dict]:
    by_file = {h["file"]: h for h in hexagrams}
    rows: list[dict] = []
    with SRC_NOTES.open(encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                die(f"注疏表.jsonl 第 {lineno} 行不是合法 JSON：{exc}")
            hexagram = by_file.get(row.get("file", ""))
            row["hexIndex"] = hexagram["index"] if hexagram else None
            row["hexName"] = hexagram["name"] if hexagram else None
            if hexagram is None and not str(row.get("file", "")).endswith((".md",)):
                die(f"注疏 {row.get('id')} 的 file 字段无法识别：{row.get('file')!r}")
            rows.append(row)

    if not rows:
        die("注疏表为空")
    ids = [r.get("id") for r in rows]
    if len(set(ids)) != len(ids):
        die("注疏 id 有重复")
    return rows


def load_words() -> dict:
    doc = json.loads(SRC_WORDS.read_text(encoding="utf-8"))
    if "entries" not in doc:
        die("易读错字表.json 缺少 entries")
    entries = doc["entries"]
    chars = [e.get("char") for e in entries]
    if len(set(chars)) != len(chars):
        dup = [c for c in set(chars) if chars.count(c) > 1]
        die(f"字词表 char 有重复：{dup[:5]}")
    return doc


def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=False)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build() -> dict:
    hexagrams = load_hexagrams()
    treatises = load_treatises()
    notes = load_notes(hexagrams)
    words = load_words()

    write_json(OUT_DIR / "hexagrams.json", hexagrams)
    write_json(OUT_DIR / "treatises.json", treatises)
    write_json(OUT_DIR / "notes.json", notes)
    write_json(OUT_DIR / "words.json", words)

    yao_total = sum(len(h["yao"]) for h in hexagrams)
    moving_capable = sum(1 for h in hexagrams if len(h["yao"]) == 7)
    meta = {
        "datasetVersion": DATASET_VERSION,
        "generator": "tools/build_dataset.py",
        "generatedFrom": {
            "hexagramSources": len(list(SRC_CLASSIC.glob("*.md"))),
            "notesSource": SRC_NOTES.name,
            "wordsSource": SRC_WORDS.name,
        },
        "counts": {
            "hexagrams": len(hexagrams),
            "yao": yao_total,
            "treatises": len(treatises),
            "notes": len(notes),
            "words": len(words["entries"]),
            "hexagramsWithExtraYao": moving_capable,
        },
        "files": {
            name: {"sha256": sha256_of(OUT_DIR / name), "bytes": (OUT_DIR / name).stat().st_size}
            for name in ("hexagrams.json", "treatises.json", "notes.json", "words.json")
        },
    }
    write_json(OUT_DIR / "meta.json", meta)

    print("已生成 data/：")
    for key, value in meta["counts"].items():
        print(f"  {key:<22}{value}")
    for name, info in meta["files"].items():
        print(f"  {name:<22}{info['bytes']:>9} B")
    return meta


def check() -> None:
    hexagrams = load_hexagrams()
    notes = load_notes(hexagrams)
    words = load_words()
    treatises = load_treatises()
    covered = {r["hexIndex"] for r in notes if r["hexIndex"]}
    print("源校验通过：")
    print(f"  卦文件              {len(hexagrams)}")
    print(f"  爻（含用九用六）    {sum(len(h['yao']) for h in hexagrams)}")
    print(f"  易传                {len(treatises)}")
    print(f"  注疏                {len(notes)}（覆盖 {len(covered)} 卦）")
    print(f"  字词                {len(words['entries'])}")
    for h in hexagrams:
        if len(h["yao"]) == 7:
            print(f"  额外用爻            {h['index']} {h['name']} → {h['yao'][-1]['name']}")


def verify_web(path: Path) -> None:
    """与既有 Web 样机产物逐字段比对，证明新管道无损复现旧数据。"""
    hexagrams = load_hexagrams()
    legacy = json.loads(path.read_text(encoding="utf-8"))
    if len(legacy) != len(hexagrams):
        die(f"条目数不同：样机 {len(legacy)}，新管道 {len(hexagrams)}")

    def without_derived(hexagram: dict) -> dict:
        """去掉新增的派生字段，只比旧消费方看得见的字段。"""
        clone = dict(hexagram)
        clone["yao"] = [{k: v for k, v in y.items() if k != "title"} for y in clone["yao"]]
        return clone

    diffs: list[str] = []
    added_fields = set()
    for old, new in zip(legacy, [without_derived(h) for h in hexagrams]):
        for key in set(old) | set(new):
            if key not in old:
                added_fields.add(key)
                continue
            if old[key] != new[key]:
                a, b = old[key], new[key]
                if isinstance(a, str) and isinstance(b, str):
                    diffs.append(
                        f"卦{old['index']} {old['name']} 字段 {key} 不同：\n"
                        f"    样机 {a[:120]!r}\n    新管 {b[:120]!r}"
                    )
                else:
                    diffs.append(f"卦{old['index']} {old['name']} 字段 {key} 不同：{a!r} vs {b!r}")

    if added_fields:
        print(f"新增字段（不影响旧消费方）：{sorted(added_fields)}")
    if diffs:
        print(f"发现 {len(diffs)} 处差异，前 10 条：", file=sys.stderr)
        for d in diffs[:10]:
            print("  - " + d, file=sys.stderr)
        raise SystemExit(1)
    print("与 Web 样机产物逐字段一致（除新增派生字段）。")


def main() -> None:
    parser = argparse.ArgumentParser(description="生成三种交付物共用的数据集")
    parser.add_argument("--check", action="store_true", help="只校验源，不写产物")
    parser.add_argument(
        "--verify-web",
        metavar="HEXAGRAMS_JSON",
        help="与既有 Web 样机的 hexagrams.json 比对",
    )
    args = parser.parse_args()

    if args.verify_web:
        verify_web(Path(args.verify_web))
    elif args.check:
        check()
    else:
        build()


if __name__ == "__main__":
    main()
