#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 assets/pics/ 的配图转成 Web 用的 WebP 三档，并生成带署名信息的清单。

设计约束（见 doc/design/site-ia.md §8 与 Q21 决策）：
- 原图留在 assets/pics/ 不动，Web 只消费派生物；
- 三档：hero（首屏）、content（章节插图）、thumb（卡片/图标）；
- 4 张 CC BY-SA 必须带署名与许可，清单里强制包含 credit/license/source；
- 只有 Web 带图，CLI 与 Skills 不带图（用户明确要求）。

输出：
    web/public/img/{hero,content,thumb}/<原名>.webp
    web/public/img/svg/<原名>.svg
    web/src/lib/images.gen.ts          供前端 import 的类型化清单

用法：
    python tools/build_images.py
    python tools/build_images.py --check     # 只校验台账与预算，不转码
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "assets" / "pics"
OUT = ROOT / "web" / "public" / "img"
MANIFEST = ROOT / "web" / "src" / "lib" / "images.gen.ts"
README = SRC / "README.md"

# 三档参数：与 img-opt 的实测方案一致（hero 1600/q82、content 1000/q80、thumb 400/q78）
TIERS = {
    "hero": {"max": 1600, "quality": 82},
    "content": {"max": 1000, "quality": 80},
    "thumb": {"max": 400, "quality": 78},
}

# 档位分配：依据 img-opt 的逐图实测（hero 只给封面；19 张原图长边≤1600 不必出 hero）
HERO = {"00_封面_伏羲画卦图"}

CONTENT = {
    "01_龟腹甲卜辞_武丁期",
    "01_牛肩胛骨卜辞_宾组",
    "01_牛骨刻辞墨拓",
    "01_卜辞旬亡祸_库林藏品",
    "01_说文解字_段注本书影",
    "01_蓍草植株",
    "01_蓍草五十根",
    "01_尚书_洪範书影",
    "01_周礼_注疏书影",
    "01_诗经_御笔诗经图",
    "02_战国竹简_文字载体",
    "02_周易_宋刻本书影",
    "02_孔子像_曲阜孔府",
    "03_前汉书_宋刻本",
    "03_汉画像石_墓门",
    "03_天象图_敦煌星图",
    "04_王弼像_南薰殿",
    "04_郭璞像",
    "05_孔颖达像_三才图会",
    "05_四库全书_提要正文页",
    "05_四库全书_周易正义提要书影",
    "05_敦煌星图_北极紫微垣",
    "06_伏羲六十四卦方圆图",
    "06_邵雍像_南薰殿",
    "06_程颐像",
    "06_朱熹像_南薰殿",
    "06_朱熹_石刻自画像拓本",
    "07_顾炎武像_清代学者像",
}

# 原图长边都不到 1000px，出 content 档只会变成更大的模糊图，故统一进 thumb。
THUMB = {
    "01_卜字_甲骨文",
    "02_左传书影",
    "03_史记_点校本扉页",
    "06_河图洛书_图式",
    "07_八卦铜镜_宋代",
    "07_皮锡瑞像",
    "07_永乐大典_书影",
    "07_乾隆通宝_铜钱正面",
    "07_乾隆通宝_铜钱背面",
}

# 矢量版优先于同名位图。注意 01_卜字_甲骨文.svg 实为 PNG 改名（魔数 89 50 4E 47），
# 已作废，该字改用位图 thumb。
SVG = {
    "01_卜字_小篆",
    "02_卦象结构示意",
    "06_先天八卦_太极图",
}
SKIP = {
    "01_测试中文名",          # 下载测试残留
    "01_周礼_大宰九职书影",    # 与 01_周礼_注疏书影 字节完全相同，且书名有误
}

BUDGET_BYTES = 3.1 * 1024 * 1024

HEADING_RE = re.compile(r"^###\s*(?:第([一二三四五六七])章|封面)")
# 首列可能是 `xxx.png` / `.svg` 这种合并写法，故第一个反引号组后允许残渣再遇 `|`。
ROW_RE = re.compile(r"^\|\s*`([^`]+)`[^|]*\|\s*([^|]*)\|\s*([^|]*)\|")
CREDIT_RE = re.compile(r"^\|\s*`([^`]+)`[^|]*\|\s*([^|]*)\|\s*([^|]*)\|")
CHAPTER_DIGITS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7}


def base_name(raw: str) -> str:
    """`01_卜字_甲骨文.png` / `01_卜字_甲骨文` → `01_卜字_甲骨文`。"""
    name = raw.strip()
    name = re.sub(r"\s*/\s*`?\.svg`?$", "", name)
    name = re.sub(r"\s*/\s*`?\.png`?$", "", name)
    name = re.sub(r"\.(jpg|jpeg|png|svg|webp)$", "", name, flags=re.I)
    return name


def parse_readme() -> tuple[dict[str, dict], dict[str, dict]]:
    """从 README 的「按章节对应」与「来源与许可」两张表取出章节、图注、许可。"""
    chapter_of: dict[str, dict] = {}
    credit_of: dict[str, dict] = {}
    lines = README.read_text(encoding="utf-8").split("\n")

    current_chapter: int | None = None
    in_credit = False
    for line in lines:
        if line.startswith("## "):
            in_credit = "来源与许可" in line
            continue
        heading = HEADING_RE.match(line)
        if heading:
            current_chapter = 0 if "封面" in line else CHAPTER_DIGITS.get(heading.group(1) or "", None)
            continue
        row = ROW_RE.match(line)
        if row and not in_credit and current_chapter is not None:
            raw, section, desc = row.group(1), row.group(2).strip(), row.group(3).strip()
            key = base_name(raw)
            if key not in chapter_of:
                alt = re.split(r"[。；]", desc, maxsplit=1)[0].strip()
                chapter_of[key] = {
                    "chapter": current_chapter,
                    "section": section,
                    "alt": alt or key,
                }
            continue
        if in_credit and line.startswith("|") and "`" in line:
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 3 and cells[0].startswith("`"):
                credit_of[base_name(cells[0].strip("`"))] = {
                    "commons": cells[1],
                    "license": cells[2],
                    # 第 4 列留给作者：CC BY-SA 要求指明作者，缺这一列时
                    # 前端退回到 Commons 原题，并在许可文件里标为待补。
                    "author": cells[3] if len(cells) > 3 else "",
                }
    return chapter_of, credit_of


def commons_url(commons: str) -> str:
    if not commons.startswith("File:"):
        return ""
    title = commons[len("File:"):].strip().replace(" ", "_")
    from urllib.parse import quote

    return "https://commons.wikimedia.org/wiki/File:" + quote(title)


def convert(src: Path, dest: Path, max_edge: int, quality: int) -> tuple[int, int, int]:
    with Image.open(src) as im:
        im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
        if im.mode == "RGBA":
            # 配图都是实拍/书影，没有需要透明的场景；压白底更小且避免深色主题下发灰。
            canvas = Image.new("RGB", im.size, (255, 255, 255))
            canvas.paste(im, mask=im.split()[-1])
            im = canvas
        width, height = im.size
        longest = max(width, height)
        if longest > max_edge:
            scale = max_edge / longest
            im = im.resize((round(width * scale), round(height * scale)), Image.LANCZOS)
        dest.parent.mkdir(parents=True, exist_ok=True)
        im.save(dest, "WEBP", quality=quality, method=6, lossless=False)
        return im.width, im.height, dest.stat().st_size


def ensure_viewbox(svg_text: str) -> str:
    """补 viewBox：两张真 SVG 只有 width/height，无法随容器缩放。"""
    if "viewBox" in svg_text:
        return svg_text
    m = re.search(r'<svg[^>]*\swidth="([\d.]+)"[^>]*\sheight="([\d.]+)"', svg_text)
    if not m:
        m = re.search(r'<svg[^>]*\sheight="([\d.]+)"[^>]*\swidth="([\d.]+)"', svg_text)
        if not m:
            return svg_text
        height, width = m.group(1), m.group(2)
    else:
        width, height = m.group(1), m.group(2)
    return re.sub(
        r"<svg([^>]*)>",
        lambda mm: f'<svg{mm.group(1)} viewBox="0 0 {width} {height}">',
        svg_text,
        count=1,
    )


def build() -> None:
    chapter_of, credit_of = parse_readme()
    entries: list[dict] = []
    total = 0

    for src in sorted(SRC.iterdir()):
        if not src.is_file() or src.suffix.lower() == ".md":
            continue
        key = src.stem
        if key in SKIP:
            continue

        is_svg = src.suffix.lower() == ".svg"
        if is_svg and key not in SVG:
            continue  # 无效或已有位图替代的 SVG
        if not is_svg and key in SVG:
            continue  # 有矢量版就不出位图

        meta = chapter_of.get(key, {})
        credit = credit_of.get(key, {})

        if is_svg:
            dest = OUT / "svg" / f"{key}.svg"
            dest.parent.mkdir(parents=True, exist_ok=True)
            text = ensure_viewbox(src.read_text(encoding="utf-8"))
            dest.write_text(text, encoding="utf-8", newline="\n")
            size = dest.stat().st_size
            total += size
            vb = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', text)
            width, height = (round(float(vb.group(1))), round(float(vb.group(2)))) if vb else (0, 0)
            entries.append({
                "id": key, "tier": "svg", "src": f"img/svg/{key}.svg",
                "width": width, "height": height, "bytes": size,
                **meta, **credit,
            })
            continue

        tier = "hero" if key in HERO else "content" if key in CONTENT else "thumb" if key in THUMB else None
        if tier is None:
            print(f"[跳过] 未分配档位：{key}", file=sys.stderr)
            continue
        dest = OUT / tier / f"{key}.webp"
        width, height, size = convert(src, dest, TIERS[tier]["max"], TIERS[tier]["quality"])
        total += size
        entries.append({
            "id": key, "tier": tier, "src": f"img/{tier}/{key}.webp",
            "width": width, "height": height, "bytes": size,
            **meta, **credit,
        })

    entries.sort(key=lambda e: (e.get("chapter") if e.get("chapter") is not None else 99, e["id"]))
    write_manifest(entries)

    by_tier: dict[str, list[dict]] = {}
    for e in entries:
        by_tier.setdefault(e["tier"], []).append(e)

    print("配图流水线完成：")
    for tier in ("hero", "content", "thumb", "svg"):
        items = by_tier.get(tier, [])
        if not items:
            continue
        print(f"  {tier:<8}{len(items):>3} 张  {sum(i['bytes'] for i in items):>9,} B")
    print(f"  {'合计':<6}{len(entries):>3} 张  {total:>9,} B = {total / 1024 / 1024:.2f} MiB（预算 {BUDGET_BYTES / 1024 / 1024:.1f} MiB）")
    missing = [e["id"] for e in entries if not e.get("license")]
    if missing:
        print(f"[警告] 缺许可信息：{missing}", file=sys.stderr)
    cc = [e["id"] for e in entries if e.get("license") == "CC BY-SA 4.0"]
    print(f"  需署名（CC BY-SA）：{len(cc)} 张")


def write_manifest(entries: list[dict]) -> None:
    def q(value: str) -> str:
        return "'" + str(value).replace("\\", "\\\\").replace("'", "\\'") + "'"

    lines = [
        "// 本文件由 tools/build_images.py 生成，请勿手改。",
        "// 图片只用于 Web；CLI 与 Skills 不携带任何图片。",
        "",
        "export type ImageTier = 'hero' | 'content' | 'thumb' | 'svg'",
        "",
        "export interface Picture {",
        "  id: string",
        "  src: string",
        "  tier: ImageTier",
        "  width: number",
        "  height: number",
        "  chapter: number | null",
        "  section: string",
        "  alt: string",
        "  license: string",
        "  credit: string",
        "  author: string",
        "  source: string",
        "}",
        "",
        "export const pictures: Picture[] = [",
    ]
    for e in entries:
        chapter = e.get("chapter")
        lines.append("  {")
        lines.append(f"    id: {q(e['id'])},")
        lines.append(f"    src: {q(e['src'])},")
        lines.append(f"    tier: {q(e['tier'])},")
        lines.append(f"    width: {e['width']},")
        lines.append(f"    height: {e['height']},")
        lines.append(f"    chapter: {chapter if chapter is not None else 'null'},")
        lines.append(f"    section: {q(e.get('section', ''))},")
        lines.append(f"    alt: {q(e.get('alt', ''))},")
        lines.append(f"    license: {q(e.get('license', ''))},")
        lines.append(f"    credit: {q(e.get('commons', ''))},")
        lines.append(f"    author: {q(e.get('author', ''))},")
        lines.append(f"    source: {q(commons_url(e.get('commons', '')))},")
        lines.append("  },")
    lines += [
        "]",
        "",
        "export const byId = new Map(pictures.map((picture) => [picture.id, picture]))",
        "",
        "export const byChapter = pictures.reduce<Record<number, Picture[]>>((acc, picture) => {",
        "  if (picture.chapter === null) return acc",
        "  ;(acc[picture.chapter] ||= []).push(picture)",
        "  return acc",
        "}, {})",
        "",
        "export const licensingPictures = pictures.filter((picture) => picture.license === 'CC BY-SA 4.0')",
        "",
    ]
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def check() -> None:
    chapter_of, credit_of = parse_readme()
    files = {p.stem for p in SRC.iterdir() if p.is_file() and p.suffix.lower() != ".md"}
    missing_credit = sorted(f for f in files - SKIP if f not in credit_of and not any(f == k for k in credit_of))
    missing_chapter = sorted(f for f in files - SKIP if f not in chapter_of)
    total = sum(p.stat().st_size for p in (OUT.rglob("*") if OUT.exists() else []))
    print("台账校验：")
    print(f"  源图片文件        {len(files)}（跳过 {len(files & SKIP)}）")
    print(f"  缺许可记录        {len(missing_credit)}：{missing_credit[:6]}")
    print(f"  缺章节记录        {len(missing_chapter)}：{missing_chapter[:6]}")
    print(f"  派生物当前体积    {total:,} B")
    if missing_credit or missing_chapter:
        raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="生成 Web 配图与署名清单")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        check()
    else:
        build()


if __name__ == "__main__":
    main()
