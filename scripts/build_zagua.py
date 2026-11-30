#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build 《杂卦传》 markdown with links to the local hexagram files.

Source: https://zh.wikisource.org/wiki/易傳/雜卦 (CC BY-SA 4.0).
Only the 通行本 section「一篇」is used; the「校詁版」collation is ignored.

Examples:
    python scripts/build_zagua.py --stdout
    python scripts/build_zagua.py --out path/to/file.md
    python scripts/build_zagua.py --check
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import urllib.parse
from pathlib import Path

from bs4 import BeautifulSoup, Comment, NavigableString

from build_yijing import api, get_hub_titles, OUT_DIR

TARGET = OUT_DIR / "Miscellaneous_Notes_on_the_Hexagrams.md"
PAGE = "易傳/雜卦"
INTRO = "《易传》十翼之一，以两两对举的方式总论六十四卦卦义。"
FOOTER = (
    "> 来源：[维基文库《易传·杂卦》]"
    "(https://zh.wikisource.org/wiki/易傳/雜卦) · CC BY-SA 4.0"
)
LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


def local_files() -> dict[int, str]:
    """Index -> local markdown file name."""
    files: dict[int, str] = {}
    for index in range(1, 65):
        matches = sorted(OUT_DIR.glob(f"{index:02d}_*.md"))
        if len(matches) != 1:
            raise RuntimeError(f"expected one file for {index:02d}, got {matches}")
        files[index] = matches[0].name
    return files


def build_mapping() -> dict[str, str]:
    """Traditional hexagram page title -> local markdown file name."""
    titles = get_hub_titles()
    files = local_files()
    return {titles[index - 1]: files[index] for index in range(1, 65)}


def link_title(tag) -> str:
    href = tag["href"]
    path = urllib.parse.unquote(href.split("/wiki/", 1)[1])
    if not path.startswith("周易/"):
        raise ValueError(f"unexpected link: {href}")
    return path.split("/", 1)[1]


def is_hexagram_link(tag) -> bool:
    href = tag.get("href", "")
    return href.startswith("/wiki/%E5%91%A8%E6%98%93/") or href.startswith(
        "/wiki/周易/"
    )


def render_dd(dd, mapping: dict[str, str]) -> str:
    parts: list[str] = []
    for child in dd.children:
        if isinstance(child, Comment):
            continue
        if isinstance(child, NavigableString):
            parts.append(str(child))
        elif child.name == "a" and is_hexagram_link(child):
            title = link_title(child)
            if title not in mapping:
                raise KeyError(f"unmapped hexagram: {title}")
            text = child.get_text("", strip=True)
            parts.append(f"[{text}]({mapping[title]})")
        else:
            parts.append(child.get_text("", strip=True))
    line = "".join(parts)
    line = re.sub(r"[ \t\r\n\u3000\u200b\ufeff]+", "", line)
    return line.strip()


def fetch_lines(mapping: dict[str, str]) -> list[str]:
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

    heading = soup.find(id="一篇")
    if heading is None:
        raise RuntimeError("cannot find section 一篇")
    wrapper = heading.find_parent("div", class_="mw-heading") or heading
    dl = wrapper.find_next_sibling("dl")
    if dl is None:
        raise RuntimeError("cannot find the <dl> after section 一篇")

    dds = dl.find_all("dd", recursive=False)
    if len(dds) != 31:
        raise RuntimeError(f"expected 31 lines, got {len(dds)}")
    return [render_dd(dd, mapping) for dd in dds]


def render(lines: list[str]) -> str:
    parts = ["# 杂卦", "", f"> {INTRO}", ""]
    for line in lines:
        parts.append(line)
        parts.append("")
    parts.append("---")
    parts.append("")
    parts.append(FOOTER)
    return "\n".join(parts).rstrip("\n") + "\n"


def validate(text: str, mapping: dict[str, str]) -> list[str]:
    body = text.replace("\r\n", "\n")
    issues: list[str] = []
    if not body.startswith("# 杂卦\n"):
        issues.append("H1 不符")
    if body.count("\n\n") < 30:
        issues.append("段落数不足")

    links = [(label, target) for label, target in LINK_RE.findall(body) if target.endswith(".md")]
    if len(links) != 64:
        issues.append(f"链接数 {len(links)} != 64")
    if len({label for label, _ in links}) != 64:
        issues.append("卦名重复")
    for label, target in links:
        if not (OUT_DIR / target).exists():
            issues.append(f"目标不存在: {target}")
        elif label != target[3:-3]:
            issues.append(f"显示名不符: {label} -> {target}")

    for bad in ("[[", "]]", "-{", "}-", "<a ", "</", "易经：", "彖曰："):
        if bad in body:
            issues.append(f"残留 {bad!r}")
    if "\n\n\n" in body:
        issues.append("存在连续空行")
    return issues


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Build 杂卦传 markdown.")
    parser.add_argument("--stdout", action="store_true", help="print instead of writing")
    parser.add_argument("--out", type=Path, help="output path (default: target file)")
    parser.add_argument("--check", action="store_true", help="check the existing file only")
    args = parser.parse_args()

    mapping = build_mapping()
    lines = fetch_lines(mapping)
    text = render(lines)

    issues = validate(text, mapping)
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
        print(f"OK：{target}（64 个链接，31 段）")
        return 0

    if args.stdout:
        sys.stdout.write(text)
        return 0

    target = args.out or TARGET
    tmp = target.with_suffix(target.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    os.replace(tmp, target)
    print(f"已写入 {target}（64 个链接，31 段）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
