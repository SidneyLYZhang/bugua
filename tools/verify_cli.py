#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""独立实现的交叉验证：确认 Rust CLI 的取象与取爻规则和规范一致。

为什么要「重写一遍」：CLI 的主读规则如果只由实现者自己测，测的是「实现符合
实现者的理解」。这里用 Python 依同一份书面规范（ADR 与 CONTEXT.md）独立实现
一次，再与 CLI 的实际输出逐项比对——两份独立实现一致，才算规则落地。

用法：
    python tools/verify_cli.py                      # 默认样本（约 450 组）
    python tools/verify_cli.py --full               # 全部 4^6 = 4096 组
    python tools/verify_cli.py --bin path/to/bugua
"""

from __future__ import annotations

import argparse
import itertools
import json
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BIN = ROOT / "cli" / "target" / "release" / "bugua.exe"
FALLBACK_BIN = ROOT / "cli" / "target" / "release" / "bugua"

YANG = {7, 9}
MOVING = {6, 9}


def load_hexagrams() -> tuple[dict[str, dict], dict[int, dict]]:
    rows = json.loads((ROOT / "data" / "hexagrams.json").read_text(encoding="utf-8"))
    by_bits = {"".join(str(b) for b in h["lines"]): h for h in rows}
    by_index = {h["index"]: h for h in rows}
    return by_bits, by_index


def expect(values: list[int], by_bits: dict[str, dict]) -> dict:
    """依规范独立算出：本卦、变卦、动爻、主读条目。"""
    yin = [1 if v in YANG else 0 for v in values]
    moving = [i for i, v in enumerate(values) if v in MOVING]
    n = len(moving)

    ben = by_bits.get("".join(str(b) for b in yin))
    if ben is None:
        raise AssertionError(f"本卦二进制不存在：{yin}")

    bian = None
    if n:
        bian_bits = "".join(
            str((1 - y) if i in moving else y) for i, y in enumerate(yin)
        )
        bian = by_bits.get(bian_bits)
        if bian is None:
            raise AssertionError(f"变卦二进制不存在：{bian_bits}")

    items: list[tuple[str, str, str, int | None]] = []
    if n == 0:
        items = [("judgment", "primary", "ben", None)]
    elif n == 1:
        items = [("line", "primary", "ben", moving[0] + 1)]
    elif n == 2:
        items = [
            ("line", "primary", "ben", max(moving) + 1),
            ("line", "secondary", "ben", min(moving) + 1),
        ]
    elif n == 3:
        items = [("judgment", "primary", "ben", None), ("judgment", "primary", "bian", None)]
    elif n == 4:
        static = [i + 1 for i in range(6) if i not in moving]
        items = [
            ("line", "primary", "bian", min(static)),
            ("line", "secondary", "bian", max(static)),
        ]
    elif n == 5:
        static = [i + 1 for i in range(6) if i not in moving]
        items = [("line", "primary", "bian", static[0])]
    else:
        if all(v == 9 for v in values):
            items = [("use_nine", "primary", "ben", None)]
        elif all(v == 6 for v in values):
            items = [("use_six", "primary", "ben", None)]
        else:
            items = [("judgment", "primary", "bian", None)]

    return {
        "ben": ben["index"],
        "bian": bian["index"] if bian else None,
        "moving": [i + 1 for i in moving],
        "n": n,
        "items": items,
    }


def run(binary: Path, values: str) -> dict:
    proc = subprocess.run(
        [str(binary), "read", values, "--json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if proc.returncode != 0:
        raise RuntimeError(f"CLI 退出码 {proc.returncode}：{proc.stderr[:300]}")
    return json.loads(proc.stdout)


def compare(values: list[int], got: dict, want: dict) -> list[str]:
    problems: list[str] = []
    text = "".join(str(v) for v in values)

    got_ben = got["ben"]["index"] if got.get("ben") else None
    got_bian = got["bian"]["index"] if got.get("bian") else None
    if got_ben != want["ben"]:
        problems.append(f"本卦 {got_ben} != {want['ben']}")
    if got_bian != want["bian"]:
        problems.append(f"变卦 {got_bian} != {want['bian']}")
    if got["moving_positions"] != want["moving"]:
        problems.append(f"动爻 {got['moving_positions']} != {want['moving']}")
    if got["moving_count"] != want["n"]:
        problems.append(f"动爻数 {got['moving_count']} != {want['n']}")
    if got["rule_ordinal"] != want["n"] + 1:
        problems.append(f"规则条号 {got['rule_ordinal']} != {want['n'] + 1}")

    got_items = [
        (r["kind"], r["rank"], r["source"], r.get("position")) for r in got["readings"]
    ]
    if want["n"] == 3:
        # 三爻动为合读，规范明确「不分主次」，故 rank 必须是 equal，
        # 且顺序不参与比较；只比 (kind, source) 集合。
        if any(r["rank"] != "equal" for r in got["readings"]):
            problems.append(
                "三爻动合读的 rank 应为 equal，实得 "
                + str([r["rank"] for r in got["readings"]])
            )
        if {(i[0], i[2]) for i in got_items} != {(i[0], i[2]) for i in want["items"]}:
            problems.append(f"合读集合 {got_items} != {want['items']}")
    elif want["n"] in (2, 4):
        # 形态：[主读, 参读]，主读由 rank 标出，顺序应与规范一致。
        if got_items != want["items"]:
            problems.append(f"主参读 {got_items} != {want['items']}")
    else:
        if got_items != want["items"]:
            problems.append(f"主读 {got_items} != {want['items']}")

    # 主读爻辞必须与数据逐字相同
    by_bits, by_index = CACHE
    for r in got["readings"]:
        if r["kind"] != "line":
            continue
        hexagram = by_index[r["hex_index"]]
        line = hexagram["yao"][r["position"] - 1]
        if r["text"] != line["text"]:
            problems.append(f"爻辞与数据不符 {text} {r['title']}")
        if r["title"] != line["name"]:
            problems.append(f"爻题与数据不符 {r['title']} != {line['name']}")
    return problems


CACHE: tuple[dict[str, dict], dict[int, dict]] = ({}, {})


def main() -> None:
    parser = argparse.ArgumentParser(description="CLI 规则的独立交叉验证")
    parser.add_argument("--bin")
    parser.add_argument("--full", action="store_true", help="跑全部 4096 组")
    parser.add_argument("--sample", type=int, default=300, help="随机抽样组数")
    parser.add_argument("--seed", type=int, default=20261214)
    args = parser.parse_args()

    global CACHE
    CACHE = load_hexagrams()
    by_bits, _ = CACHE

    binary = Path(args.bin) if args.bin else DEFAULT_BIN
    if not binary.exists():
        binary = FALLBACK_BIN
    if not binary.exists():
        print(f"[失败] 找不到可执行文件：{binary}", file=sys.stderr)
        raise SystemExit(1)

    cases: list[list[int]] = []
    if args.full:
        cases = [list(c) for c in itertools.product((6, 7, 8, 9), repeat=6)]
    else:
        # 每卦一个全静组与一个全动组，覆盖 n=0 与 n=6
        for h in by_bits.values():
            cases.append([7 if bit else 8 for bit in h["lines"]])
            cases.append([9 if bit else 6 for bit in h["lines"]])
        # 七条规则的代表样本（n=2/3/4/5 各若干）
        cases += [
            [9, 8, 8, 8, 8, 8],
            [9, 9, 8, 8, 8, 8],
            [9, 9, 9, 8, 8, 8],
            [9, 9, 9, 9, 8, 8],
            [9, 9, 9, 9, 9, 8],
            [6, 6, 6, 6, 6, 9],
            [7, 8, 9, 7, 8, 6],
        ]
        rng = random.Random(args.seed)
        for _ in range(args.sample):
            cases.append([rng.choice((6, 7, 8, 9)) for _ in range(6)])

    seen = set()
    unique: list[list[int]] = []
    for c in cases:
        key = "".join(str(v) for v in c)
        if key not in seen:
            seen.add(key)
            unique.append(c)

    failures = 0
    for values in unique:
        want = expect(values, by_bits)
        try:
            got = run(binary, "".join(str(v) for v in values))
        except Exception as exc:  # noqa: BLE001
            print(f"[异常] {values}: {exc}", file=sys.stderr)
            failures += 1
            continue
        problems = compare(values, got, want)
        if problems:
            failures += 1
            print(f"[不一致] {''.join(str(v) for v in values)} → {problems}", file=sys.stderr)
            if failures >= 15:
                print("……已达 15 例，提前停止", file=sys.stderr)
                break

    by_n = {i: sum(1 for c in unique if sum(1 for v in c if v in MOVING) == i) for i in range(7)}
    print(f"验证样本 {len(unique)} 组（按动爻数：{by_n}）")
    if failures:
        print(f"[失败] {failures} 组不一致", file=sys.stderr)
        raise SystemExit(1)
    print("全部一致：本卦、变卦、动爻、规则条号、主参读、爻题与爻辞原文均与独立实现相符。")


if __name__ == "__main__":
    main()
