#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 data/ 生成三个 Agent 技能各自需要的嵌入数据。

技能必须**自包含、可离线、不依赖 CLI**（用户不一定装二进制），因此每个技能
带一份自己够用的数据切片，而不是共享一个外部目录——Agent 技能常被单独复制
安装，跨目录相对引用不可靠。

输出：
    skills/bugua-divination/data/hexagram-table.txt   64 卦一览（序号/卦名/通称/卦符/六爻/卦辞）
    skills/bugua-reading/data/hexagrams.txt           64 卦全文 + 4 篇易传
    skills/bugua-yijing-study/data/words.txt          281 条字词（多读音 + 三典节引 + 辨析）

用法：
    python tools/build_skills.py
    python tools/build_skills.py --check
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SKILLS = ROOT / "skills"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_cli_data import esc, unesc  # noqa: E402  复用同一套转义规则


def load_json(name: str):
    import json

    return json.loads((DATA / name).read_text(encoding="utf-8"))


def write(path: Path, lines: list[str]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(lines) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return len(text.encode("utf-8"))


# ---------------------------------------------------------------- 三份数据

def hexagram_table(hexagrams: list[dict]) -> list[str]:
    """八卦式一览表：给占筮技能用来把六爻数值反查成卦名。"""
    out = [
        "# bugua 六十四卦一览",
        "# 序号\t卦名\t通称\t卦符\t六爻(自下而上,1=阳)\t卦辞",
    ]
    for h in hexagrams:
        out.append(
            "\t".join(
                [
                    str(h["index"]),
                    esc(h["name"]),
                    esc(h["fullName"]),
                    esc(h["symbol"]),
                    "".join(str(b) for b in h["lines"]),
                    esc(h["judgment"]),
                ]
            )
        )
    return out


def full_core(hexagrams: list[dict], treatises: list[dict]) -> list[str]:
    """解卦技能要的全文：卦辞/彖/象/六爻/小象/文言 + 四传。"""
    out = ["# bugua 周易经文（自下而上六爻；1=阳 0=阴）"]
    for h in hexagrams:
        out.append(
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
            out.append("\t".join(["Y", str(h["index"]), esc(y["name"]), esc(y["text"]), esc(y["xiang"])]))
    for t in treatises:
        out.append("\t".join(["T", t["id"], esc(t["title"]), esc("\n\n".join(t["paragraphs"]))]))
    return out


def words_text(words: dict) -> list[str]:
    """学习技能要的字词表：保留多读音与三典节引，供训诂式讲解引用。"""
    out = [
        "# bugua 易读错字词（A=需精讲，B=简表）",
        "# 字\t繁体\t级\t类型\t读音与语境\t现代字典\t说文\t康熙(节引)\t辨析\t来源",
    ]
    for w in words["entries"]:
        readings = " | ".join(
            f"{r.get('pinyin','')}：{r.get('meaning','')}（{r.get('context','')}）".replace("（）", "")
            for r in w.get("readings", [])
        )
        d = w.get("dict") or {}
        out.append(
            "\t".join(
                [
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
    return out


def notes_digest(notes: list[dict]) -> list[str]:
    """解卦技能要的注疏摘要：只留「原句 + 出处 + 白话」，够引用、不臃肿。

    完整注疏（含王弼/孔疏原文）在 data/notes.json 与 Web 端，技能里不放全文——
    技能需要的是「能引一句并标出处」，不是复刻整个注疏库。
    """
    out = [
        "# bugua 注疏摘要（按卦序 1..64；完整原文与来源链接见 data/notes.json）",
        "# 卦序\t编号\t原句\t出处\t白话",
    ]
    for n in notes:
        out.append(
            "\t".join(
                [
                    str(n.get("hexIndex") if n.get("hexIndex") is not None else 0),
                    esc(str(n.get("id", ""))),
                    esc(str(n.get("quote", ""))),
                    esc(str(n.get("source", "")) + "｜" + str(n.get("source_ref", ""))),
                    esc(str(n.get("note_translation") or n.get("quote_translation") or "")),
                ]
            )
        )
    return out


# ---------------------------------------------------------------- 校验

def check() -> None:
    hexagrams = load_json("hexagrams.json")
    treatises = load_json("treatises.json")
    words = load_json("words.json")

    table = hexagram_table(hexagrams)
    core = full_core(hexagrams, treatises)
    wtxt = words_text(words)
    notes = load_json("notes.json")
    digest = notes_digest(notes)

    assert len(table) == 2 + 64, f"一览表行数异常：{len(table)}"
    n_h = sum(1 for line in core if line.startswith("H\t"))
    n_y = sum(1 for line in core if line.startswith("Y\t"))
    n_t = sum(1 for line in core if line.startswith("T\t"))
    assert n_h == 64 and n_y == 386 and n_t == 4, (n_h, n_y, n_t)
    assert len(wtxt) == 2 + 281, f"字词行数异常：{len(wtxt)}"
    assert len(digest) == 2 + 216, f"注疏摘要行数异常：{len(digest)}"

    # 抽查转义往返：任取一行含换行的字段
    sample = next(line for line in core if line.startswith("H\t"))
    parts = [unesc(p) for p in sample.split("\t")]
    assert len(parts) == 10, f"H 记录应有 10 个字段，实得 {len(parts)}"
    assert parts[1] == "1", "首行应为乾卦"

    print("技能数据校验通过：")
    print(f"  一览表行        {len(table) - 2}")
    print(f"  卦/爻/传        {n_h}/{n_y}/{n_t}")
    print(f"  字词行          {len(wtxt) - 2}")
    print(f"  注疏摘要行      {len(digest) - 2}")


def main() -> None:
    parser = argparse.ArgumentParser(description="生成 Agent 技能嵌入数据")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    if args.check:
        check()
        return

    hexagrams = load_json("hexagrams.json")
    treatises = load_json("treatises.json")
    words = load_json("words.json")
    notes = load_json("notes.json")

    sizes = {
        "bugua-divination/data/hexagram-table.txt": write(
            SKILLS / "bugua-divination" / "data" / "hexagram-table.txt",
            hexagram_table(hexagrams),
        ),
        "bugua-reading/data/hexagrams.txt": write(
            SKILLS / "bugua-reading" / "data" / "hexagrams.txt",
            full_core(hexagrams, treatises),
        ),
        "bugua-reading/data/notes-digest.txt": write(
            SKILLS / "bugua-reading" / "data" / "notes-digest.txt",
            notes_digest(notes),
        ),
        "bugua-yijing-study/data/words.txt": write(
            SKILLS / "bugua-yijing-study" / "data" / "words.txt", words_text(words)
        ),
    }
    print("已生成技能嵌入数据：")
    for name, size in sizes.items():
        print(f"  {name:<46}{size:>8} B")
    print(f"  合计{'':<42}{sum(sizes.values()):>8} B")


if __name__ == "__main__":
    main()
