#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build 《序卦传》 markdown with links to the local hexagram files.

Source: https://zh.wikisource.org/wiki/易傳/序卦 (CC BY-SA 4.0).

Examples:
    python scripts/build_xugua.py --stdout
    python scripts/build_xugua.py --out path/to/file.md
    python scripts/build_xugua.py --check
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from bs4 import BeautifulSoup

from build_yijing import api, OUT_DIR
from build_zagua import LINK_RE, build_mapping, render_dd

TARGET = OUT_DIR / "Sequence_of_the_Hexagrams.md"
PAGE = "易傳/序卦"
INTRO = "《易传》十翼之一，说明六十四卦的排列次序与相承之理。"
NOTE = (
    "> 注：上篇首句「天」「地」分指乾、坤；下篇首句「礼仪有所错」指咸；"
    "下篇「故受之既济」原文如此，通行本作「故受之以既济」。"
)
FOOTER = (
    "> 来源：[维基文库《易传·序卦》]"
    "(https://zh.wikisource.org/wiki/易傳/序卦) · CC BY-SA 4.0"
)
# 三处原文没有直接写出卦名，沿用维基文库的链接指向。
SPECIAL_LINKS = {
    ("天", "01_乾.md"),
    ("地", "02_坤.md"),
    ("礼仪有所错", "31_咸.md"),
}


def fetch_sections(mapping: dict[str, str]) -> list[tuple[str, list[str]]]:
    data = api(
        {
            "action": "parse",
            "page": PAGE,
            "prop": "text",
            "format": "json",
            "formatversion": "2",
            "variant": "zh-hans",
            "disablelimitreport": "1",
        }
    )
    soup = BeautifulSoup(data["parse"]["text"], "html.parser")

    sections: list[tuple[str, list[str]]] = []
    for name, expected in (("上篇", 29), ("下篇", 34)):
        heading = soup.find(id=name)
        if heading is None:
            raise RuntimeError(f"cannot find section {name}")
        wrapper = heading.find_parent("div", class_="mw-heading") or heading
        dl = wrapper.find_next_sibling("dl")
        if dl is None:
            raise RuntimeError(f"cannot find the <dl> after section {name}")
        dds = dl.find_all("dd", recursive=False)
        if len(dds) != expected:
            raise RuntimeError(f"{name}: expected {expected} lines, got {len(dds)}")
        sections.append((name, [render_dd(dd, mapping) for dd in dds]))
    return sections


def render(sections: list[tuple[str, list[str]]]) -> str:
    parts = ["# 序卦", "", f"> {INTRO}", ""]
    for name, lines in sections:
        parts.append(f"## {name}")
        parts.append("")
        for line in lines:
            parts.append(line)
            parts.append("")
    parts.append("---")
    parts.append("")
    parts.append(NOTE)
    parts.append("")
    parts.append(FOOTER)
    return "\n".join(parts).rstrip("\n") + "\n"


def validate(text: str) -> list[str]:
    body = text.replace("\r\n", "\n")
    issues: list[str] = []
    if not body.startswith("# 序卦\n"):
        issues.append("H1 不符")
    for heading in ("## 上篇", "## 下篇"):
        if heading not in body:
            issues.append(f"缺少 {heading}")

    links = [
        (label, target)
        for label, target in LINK_RE.findall(body)
        if target.endswith(".md")
    ]
    if len(links) != 64:
        issues.append(f"链接数 {len(links)} != 64")
    targets = [target for _, target in links]
    if len(set(targets)) != 64:
        issues.append("目标文件重复或缺失")

    for label, target in links:
        if not (OUT_DIR / target).exists():
            issues.append(f"目标不存在: {target}")
        elif (label, target) not in SPECIAL_LINKS and label != target[3:-3]:
            issues.append(f"显示名不符: {label} -> {target}")

    for bad in ("[[", "]]", "-{", "}-", "<a ", "</"):
        if bad in body:
            issues.append(f"残留 {bad!r}")
    if "\n\n\n" in body:
        issues.append("存在连续空行")
    return issues


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Build 序卦传 markdown.")
    parser.add_argument("--stdout", action="store_true", help="print instead of writing")
    parser.add_argument("--out", type=Path, help="output path (default: target file)")
    parser.add_argument("--check", action="store_true", help="check the existing file only")
    args = parser.parse_args()

    mapping = build_mapping()
    sections = fetch_sections(mapping)
    text = render(sections)

    issues = validate(text)
    if issues:
        print("生成校验失败：")
        for issue in issues:
            print("  -", issue)
        return 1

    if args.check:
        target = args.out or TARGET
        if not target.exists():
            print(f"文件不存在：{target}")
            return 1
        with open(target, "r", encoding="utf-8", newline="") as handle:
            actual = handle.read().replace("\r\n", "\n")
        if actual != text:
            print(f"内容与源不一致：{target}")
            return 1
        print(f"OK：{target}（64 个链接，上篇 29 段 / 下篇 34 段）")
        return 0

    if args.stdout:
        sys.stdout.write(text)
        return 0

    target = args.out or TARGET
    tmp = target.with_suffix(target.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    os.replace(tmp, target)
    print(f"已写入 {target}（64 个链接，上篇 29 段 / 下篇 34 段）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
