#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate one markdown file per hexagram of the Zhouyi (周易).

Source: Chinese Wikisource (https://zh.wikisource.org/wiki/周易), CC BY-SA 4.0.
Each source page already contains the 易经 / 彖曰 / 象曰 / 文言曰 sections.

Dependency:
    pip install beautifulsoup4

Examples:
    python scripts/build_yijing.py
    python scripts/build_yijing.py --only 1,2,33 --force
    python scripts/build_yijing.py --range 1-10 --no-cache
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = Path(
    os.environ.get("YIJING_OUT") or (ROOT / "assets" / "The_Classic_of_Changes")
)
# The workspace drive may forbid creating new directories at its root, so the
# raw-page cache lives in the system temp directory by default.
CACHE_DIR = Path(os.environ.get("YIJING_CACHE") or (Path(tempfile.gettempdir()) / "bugua_yijing_cache"))

API = "https://zh.wikisource.org/w/api.php"
HUB_TITLE = "周易"
UA = "bugua-yijing-md/0.1 (personal study; https://zh.wikisource.org)"

BLOCK_LABELS = ("易经：", "彖曰：", "象曰：", "文言曰：")
TRIGRAMS = {
    (1, 1, 1): "乾",
    (1, 1, 0): "兑",
    (1, 0, 1): "离",
    (1, 0, 0): "震",
    (0, 1, 1): "巽",
    (0, 1, 0): "坎",
    (0, 0, 1): "艮",
    (0, 0, 0): "坤",
}
POSITIONS = {"初": 1, "二": 2, "三": 3, "四": 4, "五": 5, "上": 6}

# 简繁转换会把「应乎乾」误转成「应乎干」，只修这一处明确的转换错误。
TEXT_FIXES = (("应乎干", "应乎乾"),)


# --------------------------------------------------------------------------
# network
# --------------------------------------------------------------------------
def http_get(url: str, timeout: int = 60) -> str:
    """GET a URL, preferring curl (more reliable TLS on Windows)."""
    if shutil.which("curl"):
        proc = subprocess.run(
            ["curl", "-sS", "-L", "--max-time", str(timeout), "-A", UA, url],
            capture_output=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                "curl failed: " + proc.stderr.decode("utf-8", "replace")[:200]
            )
        return proc.stdout.decode("utf-8", "replace")

    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def api(params: dict, sleep: float = 3.0) -> dict:
    """Call the MediaWiki API with retries for anonymous rate limits."""
    url = API + "?" + urllib.parse.urlencode(params)
    delays = [10, 20, 40, 60, 60]
    last = ""
    for attempt in range(len(delays) + 1):
        try:
            text = http_get(url)
        except Exception as exc:  # noqa: BLE001
            text = ""
            last = str(exc)

        if text.lstrip().startswith("{"):
            data = json.loads(text)
            if "error" in data:
                raise RuntimeError("API error: " + json.dumps(data["error"]))
            return data

        last = text.strip()[:200] or last or "empty response"
        if attempt < len(delays):
            wait = max(sleep, delays[attempt])
            print(f"  ... API busy, retry in {wait:.0f}s ({last[:60]})")
            time.sleep(wait)
    raise RuntimeError("API request failed: " + last)


def get_hub_titles() -> list[str]:
    """Return the 64 page titles in King Wen order."""
    data = api(
        {
            "action": "parse",
            "page": HUB_TITLE,
            "prop": "wikitext",
            "format": "json",
            "formatversion": "2",
        }
    )
    wikitext = data["parse"]["wikitext"]
    if "上下經卦名次序" not in wikitext:
        raise RuntimeError("cannot find 上下經卦名次序 in hub page")

    section = wikitext.split("上下經卦名次序", 1)[1]
    titles: list[str] = []
    for match in re.finditer(r"\[\[/([^|\]]+)\|", section):
        title = match.group(1).strip()
        if title and title not in titles:
            titles.append(title)

    if len(titles) != 64:
        raise RuntimeError(f"expected 64 hexagrams, got {len(titles)}")
    return titles


def get_page_html(index: int, title: str, use_cache: bool, sleep: float) -> str:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = CACHE_DIR / f"{index:02d}.html"
    if use_cache and cache_file.exists():
        return cache_file.read_text(encoding="utf-8")

    data = api(
        {
            "action": "parse",
            "page": f"{HUB_TITLE}/{title}",
            "prop": "text",
            "format": "json",
            "formatversion": "2",
            "variant": "zh-hans",
            "disablelimitreport": "1",
        },
        sleep=sleep,
    )
    html = data["parse"]["text"]
    cache_file.write_text(html, encoding="utf-8", newline="\n")
    time.sleep(sleep)
    return html


# --------------------------------------------------------------------------
# parsing
# --------------------------------------------------------------------------
def own_text(el) -> str:
    """Text of an <li> without its nested lists (avoids duplication)."""
    parts: list[str] = []
    for child in el.children:
        name = getattr(child, "name", None)
        if name in ("ul", "ol", "dl"):
            continue
        if isinstance(child, str):
            parts.append(child)
        else:
            parts.append(child.get_text("", strip=True))
    text = "".join(parts)
    text = re.sub(r"[\s\u3000\u200b\ufeff]+", "", text)
    for old, new in TEXT_FIXES:
        text = text.replace(old, new)
    return text.strip()


def paragraphs(container) -> list[str]:
    return [text for li in container.find_all("li") if (text := own_text(li))]


def parse_page(html: str, index: int) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    root = soup.select_one(".mw-parser-output") or soup
    for tag in root.select(
        "small, sup.reference, style, script, noscript, .variant-tooltip"
    ):
        tag.decompose()

    # 卦名
    name = ""
    for dt in root.find_all("dt"):
        text = re.sub(r"\s+", "", dt.get_text("", strip=True))
        if text:
            name = text
            break
    if not name:
        raise ValueError("missing hexagram name")

    # 卦序（第一卦 … 第六十四卦）
    seq = ""
    for p in root.find_all("p"):
        match = re.search(r"第[一二三四五六七八九十]+卦", p.get_text("", strip=True))
        if match:
            seq = match.group(0)
            break
    if not seq:
        raise ValueError("missing 卦序")

    # 卦符
    symbol = ""
    for img in root.find_all("img"):
        alt = (img.get("alt") or "").strip()
        if alt and "\u4dc0" <= alt[0] <= "\u4dff":
            symbol = alt[0]
            break
    if not symbol:
        symbol = chr(0x4DC0 + index - 1)

    # 四个区块（易经 / 彖曰 / 象曰 / 文言曰）
    labels: dict[str, object] = {}
    for bold in root.find_all("b"):
        label = bold.get_text("", strip=True).replace("經", "经")
        if label in BLOCK_LABELS and (li := bold.find_parent("li")) is not None:
            labels[label] = li
    for required in ("易经：", "彖曰：", "象曰："):
        if required not in labels:
            raise ValueError(f"missing block {required}")

    yi = labels["易经："]
    gua_ul = yi.find("ul", recursive=False)
    yao_ol = yi.find("ol", recursive=False)
    if gua_ul is None or yao_ol is None:
        raise ValueError("malformed 易经 block")

    gua = paragraphs(gua_ul)
    yao_raw = [own_text(li) for li in yao_ol.find_all("li", recursive=False)]
    yao_raw = [text for text in yao_raw if text]
    if not yao_raw:
        raise ValueError("no 爻辞")

    tuan = paragraphs(labels["彖曰："])

    xiang = labels["象曰："]
    daxiang_ul = xiang.find("ul", recursive=False)
    xiaoxiang_ol = xiang.find("ol", recursive=False)
    if daxiang_ul is None or xiaoxiang_ol is None:
        raise ValueError("malformed 象曰 block")
    daxiang = own_text(daxiang_ul.find("li"))
    xiaoxiang = [
        text
        for li in xiaoxiang_ol.find_all("li", recursive=False)
        if (text := own_text(li))
    ]

    wenyan = paragraphs(labels["文言曰："]) if "文言曰：" in labels else []

    yao: list[tuple[str, str]] = []
    yao_pattern = re.compile(r"^(初[九六]|[九六][二三四五]|上[九六]|用[九六])[：，](.*)$")
    for i, raw in enumerate(yao_raw, 1):
        match = yao_pattern.match(raw)
        if match:
            title, body = match.group(1), match.group(2)
        else:
            title, body = f"第{i}爻", raw
        yao.append((title.strip(), body.strip()))

    if len(xiaoxiang) != len(yao):
        raise ValueError(f"小象 {len(xiaoxiang)} != 爻 {len(yao)}")

    # 由九/六推算上下卦（页面“乾下乾上”可能被简体转换误作“干下干上”）
    lines: dict[int, int] = {}
    for title, _ in yao:
        if title.startswith("用"):
            continue
        polarity = 1 if "九" in title else 0 if "六" in title else None
        pos = POSITIONS.get(title[0]) if title else None
        if pos is None and len(title) >= 2:
            pos = POSITIONS.get(title[1])
        if polarity is None or pos is None:
            raise ValueError(f"cannot parse 爻题: {title}")
        lines[pos] = polarity
    if sorted(lines) != [1, 2, 3, 4, 5, 6]:
        raise ValueError(f"incomplete lines: {sorted(lines)}")

    lower = TRIGRAMS[(lines[1], lines[2], lines[3])]
    upper = TRIGRAMS[(lines[4], lines[5], lines[6])]

    # 与页面卦象行做弱校验
    for p in root.find_all("p"):
        text = re.sub(r"\s+", "", p.get_text("", strip=True))
        match = re.search(r"(.下.上)$", text)
        if match:
            page_shape = match.group(1).replace("干", "乾")
            expected = f"{lower}下{upper}上"
            if page_shape != expected:
                print(f"  ! 页面卦象 {page_shape} 与推算 {expected} 不一致，以推算为准")
            break

    return {
        "name": name,
        "seq": seq,
        "symbol": symbol,
        "gua": gua,
        "tuan": tuan,
        "daxiang": daxiang,
        "yao": yao,
        "xiaoxiang": xiaoxiang,
        "wenyan": wenyan,
        "lower": lower,
        "upper": upper,
    }


# --------------------------------------------------------------------------
# rendering
# --------------------------------------------------------------------------
def bold_first(text: str, name: str) -> str:
    if text.startswith(name):
        return f"**{name}**" + text[len(name):]
    # 坎卦的卦辞作「习坎：…」，卦名与标题「坎」不同，按冒号前的短前缀加粗。
    match = re.match(r"^([^：]{1,3})：", text)
    if match:
        return f"**{match.group(1)}**" + text[len(match.group(1)):]
    return text


def render(d: dict, url: str) -> str:
    out: list[str] = []
    out.append(f"# {d['symbol']} {d['name']}")
    out.append("")
    out.append(f"> {d['seq']} · {d['lower']}下{d['upper']}上")
    out.append("")

    out.append("## 卦辞")
    out.append("")
    for i, para in enumerate(d["gua"]):
        out.append(bold_first(para, d["name"]) if i == 0 else para)
        out.append("")

    out.append("## 彖传")
    out.append("")
    for para in d["tuan"]:
        out.append(para)
        out.append("")

    out.append("## 象传")
    out.append("")
    out.append(d["daxiang"])
    out.append("")

    out.append("## 爻辞")
    out.append("")
    for i, (title, body) in enumerate(d["yao"]):
        out.append(f"### {title}")
        out.append("")
        out.append(body)
        out.append("")
        out.append(f"> **小象**：{d['xiaoxiang'][i]}")
        out.append("")

    if d["wenyan"]:
        out.append("## 文言")
        out.append("")
        for para in d["wenyan"]:
            out.append(para)
            out.append("")

    out.append("---")
    out.append("")
    out.append(f"> 来源：[维基文库《周易·{d['name']}》]({url}) · CC BY-SA 4.0")
    return "\n".join(out).rstrip("\n") + "\n"


def validate_text(text: str, d: dict) -> list[str]:
    body = text.replace("\r\n", "\n")
    issues: list[str] = []
    if not body.startswith(f"# {d['symbol']} {d['name']}\n"):
        issues.append("H1 不符")
    for heading in ("## 卦辞", "## 彖传", "## 象传", "## 爻辞"):
        if heading not in body:
            issues.append(f"缺少 {heading}")
    if len(d["yao"]) not in (6, 7) or body.count("\n### ") != len(d["yao"]):
        issues.append("爻标题数量异常")
    if body.count("> **小象**：") != len(d["yao"]):
        issues.append("小象数量异常")
    if d["wenyan"] and "## 文言" not in body:
        issues.append("缺少 文言")
    for bad in ("易经：", "彖曰：", "象曰：", "<b>", "</", "干下", "干上"):
        if bad in body:
            issues.append(f"残留 {bad}")
    if "\n\n\n" in body:
        issues.append("存在连续空行")
    return issues


def write_file(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\r\n") as handle:
        handle.write(text)
    os.replace(tmp, path)


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Build the 64 hexagram markdown files.")
    parser.add_argument("--only", help="comma separated indexes, e.g. 1,2,33")
    parser.add_argument("--range", dest="range_", help="inclusive range, e.g. 1-10")
    parser.add_argument("--force", action="store_true", help="overwrite existing files")
    parser.add_argument("--no-cache", action="store_true", help="ignore cached HTML")
    parser.add_argument("--sleep", type=float, default=3.0, help="seconds between requests")
    parser.add_argument("--dry-run", action="store_true", help="parse but do not write")
    args = parser.parse_args()

    selected = set(range(1, 65))
    if args.only:
        selected &= {int(x) for x in args.only.split(",") if x.strip()}
    if args.range_:
        start, end = (int(x) for x in args.range_.split("-", 1))
        selected &= set(range(start, end + 1))
    if not selected:
        print("没有选中任何卦")
        return 2

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    titles = get_hub_titles()

    report: list[dict] = []
    failures: list[tuple[int, str, str]] = []

    for index, title in enumerate(titles, 1):
        if index not in selected:
            continue
        url = f"https://zh.wikisource.org/wiki/周易/{title}"
        try:
            html = get_page_html(index, title, not args.no_cache, args.sleep)
            data = parse_page(html, index)
            text = render(data, url)
            issues = validate_text(text, data)
            path = OUT_DIR / f"{index:02d}_{data['name']}.md"

            if path.exists() and not args.force:
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    existing = handle.read()
                if not validate_text(existing, data):
                    print(f"{index:02d} {data['symbol']} {data['name']}  跳过（已存在且校验通过）")
                    report.append(
                        {
                            "index": index,
                            "name": data["name"],
                            "symbol": data["symbol"],
                            "status": "skipped",
                        }
                    )
                    continue

            if issues:
                raise ValueError("; ".join(issues))

            if not args.dry_run:
                write_file(path, text)

            status = "dry-run" if args.dry_run else "written"
            print(
                f"{index:02d} {data['symbol']} {data['name']}  "
                f"爻{len(data['yao'])} 象{len(data['xiaoxiang'])} "
                f"文言{len(data['wenyan'])}段  {path.name if not args.dry_run else ''}"
            )
            report.append(
                {
                    "index": index,
                    "name": data["name"],
                    "symbol": data["symbol"],
                    "yao": len(data["yao"]),
                    "xiaoxiang": len(data["xiaoxiang"]),
                    "wenyan": len(data["wenyan"]),
                    "status": status,
                }
            )
        except Exception as exc:  # noqa: BLE001
            failures.append((index, title, str(exc)))
            print(f"{index:02d} {title}  失败：{exc}")
            report.append(
                {"index": index, "title": title, "status": "failed", "error": str(exc)}
            )

    if not args.dry_run:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        (CACHE_DIR / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=1),
            encoding="utf-8",
            newline="\n",
        )

    print(
        f"\n完成：成功 {len(report) - len(failures)} / 失败 {len(failures)} / 目标 {len(selected)}"
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
