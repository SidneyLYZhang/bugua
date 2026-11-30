#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build 《系辞》上、下篇 markdown into one file.

Sources (CC BY-SA 4.0):
    https://zh.wikisource.org/wiki/易傳/繫辭上
    https://zh.wikisource.org/wiki/易傳/繫辭下

Examples:
    python scripts/build_xici.py --stdout
    python scripts/build_xici.py --out path/to/file.md
    python scripts/build_xici.py --check
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup

from build_yijing import api, OUT_DIR

TARGET = OUT_DIR / "The_Great_Treatise.md"
PAGES = (("上篇", "易傳/繫辭上"), ("下篇", "易傳/繫辭下"))
INTRO = "《易传》十翼之一，分上、下两篇，总论《易》的义理、筮法与圣人作《易》之旨。"
FOOTER = (
    "> 来源：[维基文库《易传·系辞上》](https://zh.wikisource.org/wiki/易傳/繫辭上)、"
    "[《系辞下》](https://zh.wikisource.org/wiki/易傳/繫辭下) · CC BY-SA 4.0"
)


def clean(text: str) -> str:
    text = re.sub(r"[\s\u3000\u200b\ufeff]+", "", text)
    # 简繁转换会把“乾”误转成“干”；这两篇中所有“干”都指乾卦/乾道。
    text = text.replace("干", "乾")
    # 下篇第二章原链接 [[周易/夬]] 没有显示文字，HTML 里会露出“周易/夬”。
    text = text.replace("周易/夬", "夬")
    return text.strip()


def fetch_chapters(page: str, expected: int):
    data = api(
        {
            "action": "parse",
            "page": page,
            "prop": "text",
            "format": "json",
            "formatversion": "2",
            "variant": "zh-hans",
            "disablelimitreport": "1",
        }
    )
    soup = BeautifulSoup(data["parse"]["text"], "html.parser")
    root = soup.select_one(".mw-parser-output") or soup
    for tag in root.select("style, script, .mw-editsection"):
        tag.decompose()

    chapters: list[tuple[str, list[str]]] = []
    for heading in root.find_all("h2"):
        name = heading.get_text("", strip=True)
        if not re.fullmatch(r"第[一二三四五六七八九十]+章", name):
            continue
        wrapper = heading.find_parent("div", class_="mw-heading") or heading
        blocks: list[str] = []
        for sibling in wrapper.find_next_siblings():
            if sibling.name == "h2" or (
                sibling.name == "div"
                and "mw-heading2" in (sibling.get("class") or [])
            ):
                break
            if sibling.name == "p":
                text = clean(sibling.get_text("", strip=True))
                if text:
                    blocks.append(text)
            elif sibling.name == "dl":
                for dd in sibling.find_all("dd", recursive=False):
                    text = clean(dd.get_text("", strip=True))
                    if text:
                        blocks.append(text)
        if not blocks:
            raise RuntimeError(f"{page} {name}: no content")
        chapters.append((name, blocks))

    if len(chapters) != expected:
        raise RuntimeError(f"{page}: expected {expected} chapters, got {len(chapters)}")
    return chapters


def render(parts: list[tuple[str, list[tuple[str, list[str]]]]]) -> str:
    out = ["# 系辞", "", f"> {INTRO}", ""]
    for part_name, chapters in parts:
        out.append(f"## {part_name}")
        out.append("")
        for chapter, blocks in chapters:
            out.append(f"### {chapter}")
            out.append("")
            for block in blocks:
                out.append(block)
                out.append("")
    out.append("---")
    out.append("")
    out.append(FOOTER)
    return "\n".join(out).rstrip("\n") + "\n"


def validate(text: str, parts) -> list[str]:
    body = text.replace("\r\n", "\n")
    issues: list[str] = []
    if not body.startswith("# 系辞\n"):
        issues.append("H1 不符")
    if body.count("\n## ") != 2:
        issues.append("篇标题数量异常")
    if body.count("\n### ") != 21:
        issues.append(f"章标题数量 {body.count(chr(10) + '### ')} != 21")
    if len(parts[0][1]) != 12 or len(parts[1][1]) != 9:
        issues.append("上/下篇章数异常")
    if "干" in body:
        issues.append("仍有“干”未还原为“乾”")
    for bad in ("[[", "]]", "-{", "}-", "<p>", "</", "编辑", "周易/"):
        if bad in body:
            issues.append(f"残留 {bad!r}")
    if "\n\n\n" in body:
        issues.append("存在连续空行")
    if len(body) < 6000:
        issues.append(f"正文过短：{len(body)}")
    return issues


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Build 系辞 markdown.")
    parser.add_argument("--stdout", action="store_true", help="print instead of writing")
    parser.add_argument("--out", type=Path, help="output path (default: target file)")
    parser.add_argument("--check", action="store_true", help="check the existing file only")
    args = parser.parse_args()

    parts = [
        (name, fetch_chapters(page, 12 if name == "上篇" else 9))
        for name, page in PAGES
    ]
    text = render(parts)

    issues = validate(text, parts)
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
        print(f"OK：{target}（上篇 12 章 / 下篇 9 章）")
        return 0

    if args.stdout:
        sys.stdout.write(text)
        return 0

    target = args.out or TARGET
    tmp = target.with_suffix(target.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    os.replace(tmp, target)
    print(f"已写入 {target}（上篇 12 章 / 下篇 9 章）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
