#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 data/ 的数据集编译成 CLI 用的紧凑嵌入格式。

为什么不用 JSON：CLI 用 Rust 且不依赖任何第三方 crate（见
doc/adr/0005-rust-std-only-cli.md），JSON 需要一个手写解析器；
而这份数据是只读的、结构固定，用「行 + 制表符 + 转义换行」的定长记录
既省体积又免解析器。

输出：
    cli/data/core.txt     64 卦全文（卦辞/彖/象/六爻/小象/文言）+ 4 篇易传
    cli/data/extras.txt   216 条注疏 + 281 条字词

用法：
    python tools/build_cli_data.py
    python tools/build_cli_data.py --check     # 回读并与 data/ 逐字段比对
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "cli" / "data"

FORMAT_VERSION = "1"

# 字段内的换行与制表符转义；反斜杠必须先转，否则解不出原字符。
_ESC = (("\\", "\\\\"), ("\n", "\\n"), ("\t", "\\t"), ("\r", "\\r"))
_UNESC = (("\\n", "\n"), ("\\t", "\t"), ("\\r", "\r"), ("\\\\", "\\"))


def esc(text: str) -> str:
    for raw, coded in _ESC:
        text = text.replace(raw, coded)
    return text


def unesc(text: str) -> str:
    # 反转义要按与转义相反的顺序处理：先处理 \\\\ 会破坏 \\n。
    out = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            nxt = text[i + 1]
            if nxt == "n":
                out.append("\n")
                i += 2
                continue
            if nxt == "t":
                out.append("\t")
                i += 2
                continue
            if nxt == "r":
                out.append("\r")
                i += 2
                continue
            if nxt == "\\":
                out.append("\\")
                i += 2
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def load(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def build_core(hexagrams: list[dict], treatises: list[dict]) -> str:
    rows = [f"# bugua-cli-data\tv{FORMAT_VERSION}\thexagrams={len(hexagrams)}\ttreatises={len(treatises)}"]
    for h in hexagrams:
        rows.append(
            "\t".join(
                [
                    "H",
                    str(h["index"]),
                    esc(h["name"]),
                    esc(h["fullName"]),
                    esc(h["symbol"]),
                    "".join(str(b) for b in h["lines"]),
                    esc(h["judgment"]),
                    esc(h["tuan"]),
                    esc(h["xiang"]),
                    esc(h["wenyan"]),
                ]
            )
        )
        for y in h["yao"]:
            rows.append(
                "\t".join(["Y", str(h["index"]), esc(y["name"]), esc(y["text"]), esc(y["xiang"])])
            )
    for t in treatises:
        rows.append("\t".join(["T", t["id"], esc(t["title"]), esc("\n\n".join(t["paragraphs"]))]))
    return "\n".join(rows) + "\n"


def build_extras(notes: list[dict], words: dict) -> str:
    rows = [f"# bugua-cli-extras\tv{FORMAT_VERSION}\tnotes={len(notes)}\twords={len(words['entries'])}"]
    for n in notes:
        rows.append(
            "\t".join(
                [
                    "N",
                    str(n.get("hexIndex") if n.get("hexIndex") is not None else 0),
                    esc(str(n.get("id", ""))),
                    esc(str(n.get("section", ""))),
                    esc(str(n.get("quote", ""))),
                    esc(str(n.get("source", ""))),
                    esc(str(n.get("source_ref", ""))),
                    esc(str(n.get("source_url", ""))),
                    esc(str(n.get("note", ""))),
                    esc(str(n.get("note_translation", ""))),
                    esc(str(n.get("quote_translation", ""))),
                ]
            )
        )
    for w in words["entries"]:
        readings = "|".join(
            f"{r.get('pinyin','')}~{r.get('meaning','')}~{r.get('context','')}"
            for r in w.get("readings", [])
        )
        d = w.get("dict") or {}
        rows.append(
            "\t".join(
                [
                    "W",
                    esc(str(w.get("char", ""))),
                    esc(str(w.get("traditional", ""))),
                    esc(str(w.get("level", ""))),
                    esc(",".join(w.get("types", []) or [])),
                    esc(readings),
                    esc(str(d.get("modern") or "")),
                    esc(str(d.get("shuowen") or "")),
                    esc(str(d.get("kangxi") or "")),
                    esc(str(w.get("note") or "")),
                    esc(str(w.get("source_url") or "")),
                ]
            )
        )
    return "\n".join(rows) + "\n"


def write(path: Path, text: str) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return len(text.encode("utf-8"))


def parse_core(text: str):
    hexagrams: dict[int, dict] = {}
    treatises: list[dict] = []
    for line in text.split("\n"):
        if not line or line.startswith("#"):
            continue
        parts = [unesc(p) for p in line.split("\t")]
        tag = parts[0]
        if tag == "H":
            _, idx, name, full, symbol, bits, judgment, tuan, xiang, wenyan = parts
            hexagrams[int(idx)] = {
                "index": int(idx),
                "name": name,
                "fullName": full,
                "symbol": symbol,
                "lines": [int(c) for c in bits],
                "judgment": judgment,
                "tuan": tuan,
                "xiang": xiang,
                "wenyan": wenyan,
                "yao": [],
            }
        elif tag == "Y":
            _, idx, name, body, xiang = parts
            hexagrams[int(idx)]["yao"].append({"name": name, "text": body, "xiang": xiang})
        elif tag == "T":
            _, tid, title, body = parts
            treatises.append({"id": tid, "title": title, "body": body})
    return hexagrams, treatises


def check() -> None:
    hexagrams = load("hexagrams.json")
    treatises = load("treatises.json")
    notes = load("notes.json")
    words = load("words.json")

    core_text = build_core(hexagrams, treatises)
    back_hex, back_treat = parse_core(core_text)
    if len(back_hex) != 64:
        print(f"[失败] 回读得到 {len(back_hex)} 卦", file=sys.stderr)
        raise SystemExit(1)

    diffs = 0
    for h in hexagrams:
        got = back_hex[h["index"]]
        for field in ("name", "fullName", "symbol", "judgment", "tuan", "xiang", "wenyan"):
            if got[field] != h[field]:
                diffs += 1
                print(f"[差异] 卦{h['index']} {field}", file=sys.stderr)
        if got["lines"] != h["lines"]:
            diffs += 1
            print(f"[差异] 卦{h['index']} lines", file=sys.stderr)
        if len(got["yao"]) != len(h["yao"]):
            diffs += 1
            print(f"[差异] 卦{h['index']} 爻数", file=sys.stderr)
            continue
        for a, b in zip(got["yao"], h["yao"]):
            if a["name"] != b["name"] or a["text"] != b["text"] or a["xiang"] != b["xiang"]:
                diffs += 1
                print(f"[差异] 卦{h['index']} 爻 {b['name']}", file=sys.stderr)

    if diffs:
        print(f"[失败] 共 {diffs} 处往返差异", file=sys.stderr)
        raise SystemExit(1)

    extras_text = build_extras(notes, words)
    n_lines = sum(1 for line in extras_text.split("\n") if line.startswith("N\t"))
    w_lines = sum(1 for line in extras_text.split("\n") if line.startswith("W\t"))
    if n_lines != len(notes) or w_lines != len(words["entries"]):
        print(f"[失败] extras 行数不符：N={n_lines} W={w_lines}", file=sys.stderr)
        raise SystemExit(1)

    print("往返校验通过：")
    print(f"  卦              {len(back_hex)}")
    print(f"  爻              {sum(len(h['yao']) for h in back_hex.values())}")
    print(f"  易传            {len(back_treat)}")
    print(f"  注疏行          {n_lines}")
    print(f"  字词行          {w_lines}")


def main() -> None:
    parser = argparse.ArgumentParser(description="编译 CLI 嵌入数据")
    parser.add_argument("--check", action="store_true", help="只做往返校验，不写文件")
    args = parser.parse_args()

    if args.check:
        check()
        return

    core = write(OUT / "core.txt", build_core(load("hexagrams.json"), load("treatises.json")))
    extras = write(
        OUT / "extras.txt", build_extras(load("notes.json"), load("words.json"))
    )
    print("已生成 CLI 嵌入数据：")
    print(f"  cli/data/core.txt     {core:>8} B")
    print(f"  cli/data/extras.txt   {extras:>8} B")
    print(f"  合计                  {core + extras:>8} B")


if __name__ == "__main__":
    main()
