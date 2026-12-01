#!/usr/bin/env python3
"""Extract candidate 注疏 from 周易正義 pages.

Phase 1: 64 hexagrams (p/dd, <small> 王注, [疏]/【疏】 孔疏).
The script writes only to %TEMP%; repository files are persisted by the caller.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "assets" / "The_Classic_of_Changes"
MAPPING = ROOT / "doc" / "plan" / "正義页面映射.json"
VOCAB = ROOT / "assets" / "注释" / "易读错字表.json"
TEMP = Path(os.environ.get("TEMP") or os.environ.get("TMP") or "/tmp")
WORK = TEMP / "yijing_notes"
CACHE_HANT = WORK / "zhengyi"
CACHE_HANS = WORK / "zhengyi_hans"

VOL_CN = {"01": "一", "02": "二", "03": "三", "04": "四", "05": "五", "06": "六",
          "07": "七", "08": "八", "09": "九", "10": "十", "11": "十一"}

RE_SHU = re.compile(r"^(?:\[疏\]|【疏】)")
RE_TUAN = re.compile(r"^(?:《彖》曰|彖曰)")
RE_XIANG = re.compile(r"^(?:《象》曰|象曰)")
RE_WENYAN = re.compile(r"^(?:《文言》曰|文言曰)")
RE_YAO = re.compile(r"^(初[六九]|[六九][二三四五]|上[六九]|用[六九])\s*[：:，,]")
RE_JUATI = re.compile(r"^[乾坤震巽坎離艮兌]{2}上。")
RE_TRANS = re.compile(r"[\u200b\ufeff]")


def clean_text(node) -> str:
    text = node.get_text("", strip=True)
    text = RE_TRANS.sub("", text)
    return re.sub(r"\s+", "", text)


def clean_soup(html: str):
    soup = BeautifulSoup(html, "html.parser")
    root = soup.select_one("div.mw-parser-output") or soup
    for sel in ("style", "script", "table.ws-header", "#headerContainer",
                "ul#plainSister", "span.mw-editsection", "img", ".reference", "sup"):
        for n in root.select(sel):
            n.decompose()
    for n in root.select('span[style*="transparent"]'):
        n.decompose()
    return root


def excerpt_note(note: str, limit: int = 400) -> str:
    if len(note) <= limit:
        return note
    parts = re.split(r"(?<=[。；])", note)
    out: list[str] = []
    total = 0
    for p in parts:
        if total + len(p) > limit:
            break
        out.append(p)
        total += len(p)
    return ("".join(out) if out else note[:limit]) + "……（节引）"


def repair_variant(note: str, raw: str) -> str:
    """Undo zh-hans' 乾→干 substitution where the hant text has 乾."""
    if len(note) == len(raw):
        return "".join("乾" if r == "乾" and s == "干" else s for s, r in zip(note, raw))
    return note


def is_shu(text: str) -> bool:
    return bool(RE_SHU.match(text or ""))


def strip_shu(text: str) -> tuple[str, str]:
    """Return (note, scope). Scope is the 「X」至「Y」 prefix if present."""
    text = text.strip()
    text = RE_SHU.sub("", text).strip()
    scope = ""
    m = re.match(r"^([「“][^」”]*[」”]至[「“][^」”]*[」”])。?(?:○)?正[義义]曰：", text)
    if m:
        scope = m.group(1)
        text = text[m.end():]
    else:
        m = re.match(r"^([「“][^」”]*[」”])。?(?:○)?正[義义]曰：", text)
        if m:
            scope = m.group(1)
            text = text[m.end():]
        else:
            text = re.sub(r"^(?:○)?正[義义]曰：", "", text)
    return text.strip(), scope


def split_p(p) -> list[tuple[str, str]]:
    """Split a <p> into ('text'|'note'|'shu', text) segments."""
    raw: list[tuple[str, str]] = []
    buf = ""
    for child in p.children:
        name = getattr(child, "name", None)
        if name == "small":
            if buf.strip():
                raw.append(("text", buf.strip()))
            text = clean_text(child)
            style = child.get("style", "")
            if "#EF00CF" in style or is_shu(text):
                raw.append(("shu", text))
            else:
                raw.append(("note", text))
            buf = ""
        else:
            buf += child.get_text("", strip=True) if hasattr(child, "get_text") else str(child)
    if buf.strip():
        raw.append(("text", buf.strip()))

    out: list[tuple[str, str]] = []
    for kind, text in raw:
        if kind == "shu":
            out.append(("shu", text))
            continue
        if kind == "note":
            out.append(("note", text))
            continue
        m = re.search(r"(\[疏\]|【疏】)", text)
        if m:
            before = text[:m.start()].strip()
            after = text[m.start():].strip()
            if before:
                out.append(("text", before))
            out.append(("shu", after))
        else:
            out.append(("text", text))
    return out


def parse_page(html: str) -> list[tuple[str, str]]:
    root = clean_soup(html)
    out: list[tuple[str, str]] = []
    for b in root.find_all(["p", "dl"]):
        if b.name == "dl":
            # 乾: <dl><dd><small style="#EF00CF">【疏】…</small></dd></dl>
            t = clean_text(b)
            if is_shu(t):
                out.append(("shu", t))
            continue
        if b.find_parent("dl") is not None:
            continue
        out.extend(split_p(b))
    return out


@dataclass
class Unit:
    file: str
    section: str
    paragraph: int
    text: str


def canon_md(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = text.replace("**", "")
    text = re.sub(r"^>\s*", "", text, flags=re.M)
    text = text.replace("---", "")
    return text.strip()


def norm_text(text: str) -> str:
    text = canon_md(text)
    text = RE_JUATI.sub("", text)
    text = re.sub(r"^(?:《彖》曰|彖曰|《象》曰|象曰|《文言》曰|文言曰)", "", text)
    text = RE_YAO.sub("", text)
    text = re.sub(r"[^\u4e00-\u9fff]", "", text)
    return text


def norm_map(text: str) -> tuple[str, list[int]]:
    """Normalized Chinese-only text plus a map back to original indices."""
    out: list[str] = []
    idx: list[int] = []
    for i, ch in enumerate(text):
        if "\u4e00" <= ch <= "\u9fff":
            out.append(ch)
            idx.append(i)
    return "".join(out), idx


def split_sections(md: str):
    """Yield (level, heading, body) for ## / ### headings."""
    parts = re.split(r"^(##|###)\s+(.+)$", md, flags=re.M)
    # parts: preamble, level, heading, body, level, heading, body...
    for i in range(1, len(parts), 3):
        yield parts[i], parts[i + 1].strip(), parts[i + 2]


def blocks(md: str) -> list[str]:
    return [b.strip() for b in re.split(r"\n\s*\n", md) if b.strip()]


def index_hexagram(path: Path) -> list[Unit]:
    md = path.read_text(encoding="utf-8")
    units: list[Unit] = []
    current_h2 = ""
    for level, heading, body in split_sections(md):
        if level == "##":
            current_h2 = heading
            if heading in ("卦辞", "彖传", "象传", "文言"):
                for i, b in enumerate((x for x in blocks(body) if not x.startswith(">")), 1):
                    text = canon_md(b)
                    if text:
                        units.append(Unit(path.name, heading, i, text))
            continue
        if level == "###" and current_h2 == "爻辞":
            body_blocks = blocks(body)
            body_para = [canon_md(b) for b in body_blocks if not b.startswith(">")]
            for i, b in enumerate(body_para, 1):
                if b:
                    units.append(Unit(path.name, f"爻辞·{heading}", i, b))
            for b in body_blocks:
                if b.startswith(">"):
                    text = canon_md(b)
                    text = re.sub(r"^(?:\*\*)?小象(?:\*\*)?[：:]\s*", "", text)
                    if text:
                        units.append(Unit(path.name, f"象传·{heading}", 1, text))
    return units


def best_unit(section: str, scripture: str, units: list[Unit]) -> tuple[Unit | None, str, float]:
    cands = [u for u in units if u.section == section]
    if not cands:
        return None, "", 0.0
    page_norm = norm_text(scripture)
    best, best_ratio = None, 0.0
    for u in cands:
        un = norm_text(u.text)
        if page_norm and (page_norm in un or un in page_norm):
            ratio = 1.0
        else:
            ratio = SequenceMatcher(None, page_norm, un, autojunk=False).ratio()
        if ratio > best_ratio:
            best, best_ratio = u, ratio
    if best is None or best_ratio < 0.45:
        return (best, "fallback", best_ratio) if best else (None, "miss", 0.0)
    return best, "exact" if best_ratio >= 0.999 else "fuzzy", best_ratio


def quote_from_unit(unit: Unit, scripture: str) -> str:
    """Take the local sentence(s) matching the page scripture."""
    text = unit.text
    if len(text) <= 80:
        return text
    un, uidx = norm_map(text)
    pn, _ = norm_map(scripture)
    if not pn:
        return text
    pos = un.find(pn)
    if pos < 0:
        # try first 12 chars
        pos = un.find(pn[:12])
    if pos < 0:
        return text
    start = uidx[pos]
    end = uidx[min(pos + len(pn), len(uidx)) - 1] + 1
    # expand to sentence boundaries
    left = max(text.rfind("。", 0, start), text.rfind("；", 0, start), text.rfind("！", 0, start), text.rfind("？", 0, start))
    right_candidates = [i for i in (text.find("。", end), text.find("；", end), text.find("！", end), text.find("？", end)) if i >= 0]
    right = min(right_candidates) + 1 if right_candidates else end
    return text[left + 1:right].strip()


def load_vocab_chars():
    d = json.loads(VOCAB.read_text(encoding="utf-8"))
    a = {e["char"] for e in d["entries"] if e.get("level") == "A"}
    b = {e["char"] for e in d["entries"] if e.get("level") == "B"}
    return a, b


KEYWORDS = (
    "茅茹", "苞桑", "桎梏", "匕鬯", "大衍", "揲", "蓍", "再扐", "黄裳", "龙战",
    "玄黄", "缶", "簋", "鞶带", "朱绂", "赤绂", "蒺藜", "葛藟", "苋陆", "枯杨",
    "白茅", "徽纆", "丛棘", "三驱", "帝乙", "箕子", "康侯", "童牛", "豮豕",
    "拂颐", "六虚", "三才", "中正", "当位", "应", "承", "乘", "比", "消息",
    "旁通", "互体", "之卦",
)


def score_candidate(c: dict, a_chars: set[str], b_chars: set[str]) -> float:
    section = c["section"]
    if section == "卦辞":
        s = 3.0
    elif section == "彖传":
        s = 2.4
    elif section == "象传":
        s = 2.0
    elif section == "文言":
        s = 1.8
    elif section.startswith("爻辞"):
        s = 1.6
    elif section.startswith("象传·"):
        s = 1.2
    else:
        s = 1.4
    s += 0.0 if c["source"] in ("王弼注", "韩康伯注") else -0.2
    text = c["quote"] + c["note"]
    s += 1.2 * min(3, sum(1 for ch in c["quote"] if ch in a_chars))
    s += 0.6 * min(3, sum(1 for ch in c["quote"] if ch in b_chars))
    s += 1.5 * min(2, sum(1 for k in KEYWORDS if k in text))
    n = len(c["note"])
    if c["source"] in ("王弼注", "韩康伯注"):
        s += 1.0 if 15 <= n <= 120 else (0.4 if n < 15 else 0.6)
    else:
        s += 1.0 if 30 <= n <= 200 else (0.5 if n < 30 else (0.7 if n <= 400 else 0.2))
    if 4 <= len(c["quote"]) <= 30:
        s += 0.8
    if "quote_cross_para" in c.get("flags", []) or "quote_truncated_para" in c.get("flags", []):
        s -= 1.0
    return round(s, 3)


def extract_hex(limit: int = 0) -> list[dict]:
    mapping = json.loads(MAPPING.read_text(encoding="utf-8"))
    a_chars, b_chars = load_vocab_chars()
    rows: list[dict] = []
    cid = 0
    for entry in mapping["entries"]:
        if limit and entry["order"] > limit:
            break
        name = entry["hexagram"]
        hant_p = CACHE_HANT / entry["cache_file"]
        hans_p = CACHE_HANS / entry["cache_file"]
        if not hant_p.exists() or not hans_p.exists():
            print(f"skip {name}: cache missing", file=sys.stderr)
            continue
        hant = parse_page(hant_p.read_text(encoding="utf-8", errors="replace"))
        hans = parse_page(hans_p.read_text(encoding="utf-8", errors="replace"))
        if len(hant) != len(hans):
            print(f"skip {name}: segment mismatch {len(hant)}/{len(hans)}", file=sys.stderr)
            continue
        units = index_hexagram(CORPUS / entry["file"])
        state = "卦辞"
        current: Unit | None = None
        yao_seen_xiaoxiang: set[str] = set()
        for (kind_h, text_h), (kind_s, text_s) in zip(hant, hans):
            if kind_h != kind_s:
                continue
            if kind_h == "shu":
                if current is None:
                    continue
                note, scope = strip_shu(text_s)
                note_raw, _ = strip_shu(text_h)
                note = repair_variant(note, note_raw)
                note = excerpt_note(note)
                if len(note) < 6:
                    continue
                cid += 1
                rows.append({
                    "cand_id": f"C{cid:06d}", "file": entry["file"], "hexagram": name,
                    "order": entry["order"], "book": "hex",
                    "section": current.section, "paragraph": current.paragraph,
                    "quote": current.text,
                    "source": "孔颖达疏", "source_class": "shu",
                    "source_ref": f"《周易正义》卷{VOL_CN[entry['volume']]}·{name}",
                    "source_url": entry["url"], "page": entry["page_title"].split("/")[-1],
                    "block_idx": cid, "note": note, "note_raw": note_raw,
                    "note_len": len(note), "scope": scope, "flags": [],
                })
                continue
            if kind_h == "text":
                t = text_s
                if name == "乾" and state == "卦辞" and re.match(r"^干[：:，,]", t):
                    t = "乾" + t[1:]
                # 乾: 卦辞被包在王注 small 内
                if state == "卦辞" and re.match(rf"^{re.escape(name)}[：:，,]", t):
                    pass
                if RE_WENYAN.match(t):
                    state = "文言"
                elif RE_TUAN.match(t):
                    state = "彖传"
                elif RE_XIANG.match(t):
                    if state.startswith("爻辞·") and state.split("·", 1)[1] not in yao_seen_xiaoxiang:
                        yao_seen_xiaoxiang.add(state.split("·", 1)[1])
                        state = "象传·" + state.split("·", 1)[1]
                    elif not state.startswith("象传·"):
                        state = "象传"
                elif state != "文言":
                    m = RE_YAO.match(t)
                    if m:
                        state = "爻辞·" + m.group(1)
                unit, align, ratio = best_unit(state, t, units)
                if unit:
                    current = Unit(unit.file, unit.section, unit.paragraph, quote_from_unit(unit, t))
            elif kind_h == "note":
                # 乾卦辞伪王注：note 本身是经文
                if name == "乾" and state == "卦辞" and re.match(r"^干[：:，,]", text_s):
                    text_s = "乾" + text_s[1:]
                    text_h = "乾" + text_h[1:]
                if state == "卦辞" and re.match(rf"^{re.escape(name)}[：:，,]", text_s):
                    unit, align, ratio = best_unit("卦辞", text_s, units)
                    if unit:
                        current = Unit(unit.file, unit.section, unit.paragraph, quote_from_unit(unit, text_s))
                    continue
                if current is None:
                    continue
                note = text_s
                note_raw = text_h
                note = repair_variant(note, note_raw)
                note = excerpt_note(note)
                if len(note) < 6:
                    continue
                if norm_text(note) == norm_text(current.text):
                    continue
                cid += 1
                rows.append({
                    "cand_id": f"C{cid:06d}", "file": entry["file"], "hexagram": name,
                    "order": entry["order"], "book": "hex",
                    "section": current.section, "paragraph": current.paragraph,
                    "quote": current.text,
                    "source": "王弼注", "source_class": "wang",
                    "source_ref": f"《周易正义》卷{VOL_CN[entry['volume']]}·{name}",
                    "source_url": entry["url"], "page": entry["page_title"].split("/")[-1],
                    "block_idx": cid, "note": note, "note_raw": note_raw,
                    "note_len": len(note), "scope": "", "flags": [],
                })
    for r in rows:
        r["score"] = score_candidate(r, a_chars, b_chars)
    return rows


def index_sishu(path: Path, book: str) -> list[Unit]:
    md = path.read_text(encoding="utf-8")
    units: list[Unit] = []
    if book in ("系辞上", "系辞下"):
        h2 = ""
        for level, heading, body in split_sections(md):
            if level == "##":
                h2 = heading
                continue
            if level == "###" and h2 in ("上篇", "下篇"):
                prefix = "系辞上" if h2 == "上篇" else "系辞下"
                for i, b in enumerate((x for x in blocks(body) if not x.startswith(">")), 1):
                    text = canon_md(b)
                    if text:
                        units.append(Unit(path.name, f"{prefix}·{heading}", i, text))
    elif book == "说卦":
        for i, b in enumerate((x for x in blocks(md) if not x.startswith(">") and not x.startswith("#")), 1):
            text = canon_md(b)
            if text:
                units.append(Unit(path.name, "说卦", i, text))
    elif book == "序卦":
        h2 = ""
        for level, heading, body in split_sections(md):
            if level == "##":
                h2 = heading
                for i, b in enumerate((x for x in blocks(body) if not x.startswith(">")), 1):
                    text = canon_md(b)
                    if text:
                        units.append(Unit(path.name, f"序卦·{h2}", i, text))
    elif book == "杂卦":
        for i, b in enumerate((x for x in blocks(md) if not x.startswith(">") and not x.startswith("#")), 1):
            text = canon_md(b)
            if text:
                units.append(Unit(path.name, "杂卦", i, text))
    return units


def is_navy(style: str) -> bool:
    return "color:navy" in (style or "").replace(" ", "")


def parse_xici(html: str) -> list[tuple[str, str]]:
    root = clean_soup(html)
    out: list[tuple[str, str]] = []
    for p in root.find_all("p"):
        if p.find_parent("dl") is not None:
            continue
        full = clean_text(p)
        if is_shu(full):
            out.append(("shu", full))
            continue
        spans = [s for s in p.find_all("span") if is_navy(s.get("style", ""))]
        if not spans:
            if full:
                out.append(("text", full))
            continue
        for span in spans:
            scripture = clean_text(span)
            if scripture:
                out.append(("text", scripture))
            note = ""
            for sib in span.next_siblings:
                if getattr(sib, "name", None) == "span" and is_navy(sib.get("style", "")):
                    break
                note += sib.get_text("", strip=True) if hasattr(sib, "get_text") else str(sib)
            note = re.sub(r"\s+", "", note)
            if note:
                out.append(("note", note))
    return out


def split_segments(segs: list[tuple[str, str]], phrase: str) -> list[tuple[str, str]]:
    """Split one text segment at a phrase (序卦 上/下篇 boundary)."""
    out: list[tuple[str, str]] = []
    for kind, text in segs:
        if kind == "text" and phrase in text:
            i = text.find(phrase)
            before, after = text[:i].strip(), text[i:].strip()
            if before:
                out.append(("text", before))
            if after:
                out.append(("text", after))
        else:
            out.append((kind, text))
    return out


def best_unit_global(text: str, units: list[Unit]) -> tuple[Unit | None, str, float]:
    page_norm = norm_text(text)
    best, best_ratio = None, 0.0
    for u in units:
        un = norm_text(u.text)
        if page_norm and (page_norm in un or un in page_norm):
            ratio = 1.0
        else:
            ratio = SequenceMatcher(None, page_norm, un, autojunk=False).ratio()
        if ratio > best_ratio:
            best, best_ratio = u, ratio
    if best is None or best_ratio < 0.35:
        return best, "miss", best_ratio
    return best, "exact" if best_ratio >= 0.999 else "fuzzy", best_ratio


def extract_sishu(limit: int = 0) -> list[dict]:
    map_path = WORK / "sishu_map.json"
    if not map_path.exists():
        raise SystemExit("sishu_map.json missing; run fetch_zhengyi_sishu.py first")
    mapping = json.loads(map_path.read_text(encoding="utf-8"))
    a_chars, b_chars = load_vocab_chars()
    rows: list[dict] = []
    cid = 0
    books = ("系辞上", "系辞下", "说卦", "序卦", "杂卦")
    for book in books:
        entries = [e for e in mapping["entries"] if e.get("book") == book]
        if limit:
            entries = entries[:limit]
        if not entries:
            continue
        units = index_sishu(CORPUS / entries[0]["md_file"], book)
        if book == "系辞上":
            units = [u for u in units if u.section.startswith("系辞上·")]
        elif book == "系辞下":
            units = [u for u in units if u.section.startswith("系辞下·")]
        current: Unit | None = None
        section_hint = "序卦·上篇" if book == "序卦" else None
        for entry in entries:
            key = entry["page"]
            hp = WORK / "sishu" / f"{key}.html"
            sp = WORK / "sishu_hans" / f"{key}.html"
            if not hp.exists() or not sp.exists():
                print(f"skip sishu {key}: cache missing", file=sys.stderr)
                continue
            hant = parse_xici(hp.read_text(encoding="utf-8", errors="replace")) if book.startswith("系辞") \
                else parse_page(hp.read_text(encoding="utf-8", errors="replace"))
            hans = parse_xici(sp.read_text(encoding="utf-8", errors="replace")) if book.startswith("系辞") \
                else parse_page(sp.read_text(encoding="utf-8", errors="replace"))
            if book == "序卦":
                hant = split_segments(hant, "有天地然後有萬物")
                hans = split_segments(hans, "有天地然后有万物")
            if len(hant) != len(hans):
                print(f"skip sishu {key}: segment mismatch {len(hant)}/{len(hans)}", file=sys.stderr)
                continue
            for (kind_h, text_h), (kind_s, text_s) in zip(hant, hans):
                if kind_h != kind_s:
                    continue
                if kind_h == "text":
                    if not text_s:
                        continue
                    if book == "序卦" and ("有天地然后有万物" in text_s or "有天地然後有萬物" in text_s):
                        section_hint = "序卦·下篇"
                    units_here = [u for u in units if u.section == section_hint] if section_hint else units
                    align_text = text_s
                    if book == "杂卦":
                        parts = [x.strip() for x in re.split(r"(?<=。)", text_s) if x.strip()]
                        if parts:
                            align_text = parts[-1]
                    unit, align, ratio = best_unit_global(align_text, units_here)
                    if unit and ratio >= 0.35:
                        q = quote_from_unit(unit, align_text)
                        if q:
                            current = Unit(unit.file, unit.section, unit.paragraph, q)
                    continue
                if kind_h == "shu":
                    if current is None and book == "杂卦" and units:
                        # 杂卦篇名疏：本地无“《杂卦》者…”段，挂到首段作总述
                        current = Unit(units[0].file, units[0].section, units[0].paragraph, units[0].text)
                    if current is None or not current.text:
                        continue
                    note, scope = strip_shu(text_s)
                    note_raw, _ = strip_shu(text_h)
                    note = repair_variant(note, note_raw)
                    note = excerpt_note(note)
                    if len(note) < 6:
                        continue
                    cid += 1
                    rows.append({
                        "cand_id": f"C{cid:06d}", "file": current.file, "hexagram": book,
                        "order": 0, "book": book,
                        "section": current.section, "paragraph": current.paragraph,
                        "quote": current.text,
                        "source": "孔颖达疏", "source_class": "shu",
                        "source_ref": entry["source_ref"], "source_url": entry["url"],
                        "page": key, "block_idx": cid,
                        "note": note, "note_raw": note_raw, "note_len": len(note),
                        "scope": scope, "flags": [],
                    })
                    continue
                if kind_h == "note":
                    if current is None or not current.text or len(text_s) < 6:
                        continue
                    note = text_s
                    note_raw = text_h
                    note = repair_variant(note, note_raw)
                    if norm_text(note) == norm_text(current.text):
                        continue
                    cid += 1
                    rows.append({
                        "cand_id": f"C{cid:06d}", "file": current.file, "hexagram": book,
                        "order": 0, "book": book,
                        "section": current.section, "paragraph": current.paragraph,
                        "quote": current.text,
                        "source": "韩康伯注", "source_class": "hanbo",
                        "source_ref": entry["source_ref"], "source_url": entry["url"],
                        "page": key, "block_idx": cid,
                        "note": note, "note_raw": note_raw, "note_len": len(note),
                        "scope": "", "flags": [],
                    })
    for r in rows:
        r["score"] = score_candidate(r, a_chars, b_chars)
    return rows


def section_rank(s: str) -> int:
    if s == "卦辞":
        return 0
    if s == "彖传":
        return 1
    if s == "象传":
        return 2
    if s == "文言":
        return 3
    if s.startswith("爻辞·"):
        return 4
    if s.startswith("象传·"):
        return 5
    if s.startswith("系辞上"):
        return 0
    if s.startswith("系辞下"):
        return 1
    if s == "说卦":
        return 2
    if s.startswith("序卦"):
        return 3
    return 4


def source_rank(s: str) -> int:
    return {"王弼注": 0, "韩康伯注": 1, "孔颖达疏": 2}.get(s, 3)


def dedupe(rows: list[dict]) -> list[dict]:
    best: dict[tuple, dict] = {}
    for r in rows:
        key = (r["file"], r["section"], r["paragraph"], r["source"])
        if key not in best or r.get("score", 0) > best[key].get("score", 0):
            best[key] = r
    return list(best.values())


def select_hex(rows: list[dict], target: int = 180) -> list[dict]:
    by_file: dict[str, list[dict]] = {}
    for r in dedupe(rows):
        by_file.setdefault(r["file"], []).append(r)
    selected: list[dict] = []
    chosen: set[tuple] = set()

    def key(r):
        return (r["file"], r["section"], r["paragraph"], r["source"])

    for file, pool in sorted(by_file.items()):
        notes = [r for r in pool if r["source"] in ("王弼注", "韩康伯注")]
        shus = [r for r in pool if r["source"] == "孔颖达疏"]
        picks: list[dict] = []
        guaci = [r for r in pool if r["section"] == "卦辞"]
        if guaci:
            picks.append(max(guaci, key=lambda r: r.get("score", 0)))
            for pred in (lambda r: r["section"].startswith("爻辞·"),
                         lambda r: r["section"] in ("彖传", "象传", "文言")):
                alt = [r for r in pool if pred(r) and r["section"] != "卦辞"]
                if alt:
                    picks.append(max(alt, key=lambda r: r.get("score", 0)))
                    break
        elif notes and shus:
            n = max(notes, key=lambda r: r.get("score", 0))
            s = max(shus, key=lambda r: r.get("score", 0))
            if n["section"] == s["section"]:
                if n.get("score", 0) >= s.get("score", 0):
                    alt = [r for r in shus if r["section"] != n["section"]]
                    if alt:
                        s = max(alt, key=lambda r: r.get("score", 0))
                else:
                    alt = [r for r in notes if r["section"] != s["section"]]
                    if alt:
                        n = max(alt, key=lambda r: r.get("score", 0))
            picks = [n, s]
        elif notes:
            picks = [max(notes, key=lambda r: r.get("score", 0))]
        elif shus:
            picks = [max(shus, key=lambda r: r.get("score", 0))]
        seen_sections = {p["section"] for p in picks}
        # ensure a core meaning candidate
        core = [r for r in pool if r["section"] == "卦辞" or r["section"] == "彖传" or r["section"].startswith("爻辞·")]
        if core and not any(r["section"] == "卦辞" or r["section"] == "彖传" or r["section"].startswith("爻辞·") for r in picks):
            picks.append(max(core, key=lambda r: r.get("score", 0)))
        for r in picks:
            if key(r) not in chosen:
                selected.append(r)
                chosen.add(key(r))

    # fill to target with global score, respecting per-file caps
    def counts():
        c: dict[str, dict[str, int]] = {}
        for r in selected:
            d = c.setdefault(r["file"], {"n": 0, "note": 0, "shu": 0})
            d["n"] += 1
            d["note" if r["source"] in ("王弼注", "韩康伯注") else "shu"] += 1
        return c

    for cap in (4, 5):
        if len(selected) >= target:
            break
        sec_count: dict[tuple, int] = {}
        for r in selected:
            sec_count[(r["file"], r["section"])] = sec_count.get((r["file"], r["section"]), 0) + 1
        for r in sorted(rows, key=lambda r: -r.get("score", 0)):
            if len(selected) >= target:
                break
            if key(r) in chosen:
                continue
            c = counts().get(r["file"], {"n": 0, "note": 0, "shu": 0})
            if c["n"] >= cap:
                continue
            if sec_count.get((r["file"], r["section"]), 0) >= 2:
                continue
            if r["source"] in ("王弼注", "韩康伯注") and c["note"] >= 3:
                continue
            if r["source"] == "孔颖达疏" and c["shu"] >= 3:
                continue
            selected.append(r)
            chosen.add(key(r))
            sec_count[(r["file"], r["section"])] = sec_count.get((r["file"], r["section"]), 0) + 1
    return selected[:target]


def select_sishu(rows: list[dict], target: int = 34) -> list[dict]:
    quotas = {"系辞上": 9, "系辞下": 7, "说卦": 9, "序卦": 5, "杂卦": 4}
    # scale if a different total is requested
    if target != 34:
        factor = target / 34
        quotas = {k: max(1, round(v * factor)) for k, v in quotas.items()}
    selected: list[dict] = []
    for book, quota in quotas.items():
        pool = dedupe([r for r in rows if r["book"] == book])
        pool.sort(key=lambda r: -r.get("score", 0))
        chosen: list[dict] = []
        chapter: dict[str, int] = {}
        paragraphs: set[int] = set()
        for r in pool:
            if len(chosen) >= quota:
                break
            if book.startswith("系辞") and chapter.get(r["section"], 0) >= 2:
                continue
            chosen.append(r)
            chapter[r["section"]] = chapter.get(r["section"], 0) + 1
            paragraphs.add(r["paragraph"])
        # relax if under quota
        if len(chosen) < quota:
            for r in pool:
                if len(chosen) >= quota:
                    break
                if r not in chosen:
                    chosen.append(r)
        # 序卦: at least 2 上篇
        if book == "序卦":
            up = [r for r in chosen if r["section"] == "序卦·上篇"]
            if len(up) < 2:
                for r in pool:
                    if r["section"] == "序卦·上篇" and r not in chosen:
                        chosen[-1] = r
                        break
        # 说卦/杂卦: at least 5 / 3 distinct paragraphs
        need = 5 if book == "说卦" else (3 if book == "杂卦" else 0)
        if need and len({r["paragraph"] for r in chosen}) < need:
            seen = {r["paragraph"] for r in chosen}
            for r in pool:
                if r["paragraph"] not in seen:
                    chosen[-1] = r
                    seen.add(r["paragraph"])
                    if len(seen) >= need:
                        break
        if book != "说卦" and chosen and not any(r["source"] == "孔颖达疏" for r in chosen):
            shus = [r for r in pool if r["source"] == "孔颖达疏"]
            if shus:
                chosen[-1] = max(shus, key=lambda r: r.get("score", 0))
        selected.extend(chosen)
    return selected[:target]


def balance_sources(selected: list[dict], all_rows: list[dict]) -> list[dict]:
    def is_note(r):
        return r["source"] in ("王弼注", "韩康伯注")

    def ratio(rows):
        n = sum(1 for r in rows if is_note(r))
        s = len(rows) - n
        return n / s if s else 99

    def rkey(r):
        return (r["file"], r["section"], r["paragraph"], r["source"])

    for _ in range(12):
        r = ratio(selected)
        if 0.65 <= r <= 1.10:
            break
        sel_keys = {rkey(x) for x in selected}
        if r < 0.65:  # too many 疏, swap in a note
            candidates = sorted([x for x in selected if not is_note(x)], key=lambda x: x.get("score", 0))
            done = False
            for old in candidates:
                old_key = rkey(old)
                pool = [x for x in all_rows if is_note(x) and x["file"] == old["file"]
                        and x not in selected and rkey(x) != old_key and rkey(x) not in sel_keys]
                if pool:
                    selected[selected.index(old)] = max(pool, key=lambda x: x.get("score", 0))
                    done = True
                    break
            if not done:
                break
        else:  # too many notes, swap in a 疏
            candidates = sorted([x for x in selected if is_note(x)], key=lambda x: x.get("score", 0))
            done = False
            for old in candidates:
                old_key = rkey(old)
                pool = [x for x in all_rows if x["source"] == "孔颖达疏" and x["file"] == old["file"]
                        and x not in selected and rkey(x) != old_key and rkey(x) not in sel_keys]
                if pool:
                    selected[selected.index(old)] = max(pool, key=lambda x: x.get("score", 0))
                    done = True
                    break
            if not done:
                break
    return selected


def shortlist(rows: list[dict], hex_target: int = 180, sishu_target: int = 34) -> list[dict]:
    hex_rows = [r for r in rows if r["book"] == "hex"]
    sishu_rows = [r for r in rows if r["book"] != "hex"]
    selected = select_hex(hex_rows, hex_target) + select_sishu(sishu_rows, sishu_target)
    selected = balance_sources(selected, rows)
    # stable ordering, IDs
    book_order = {"hex": 0, "系辞上": 1, "系辞下": 2, "说卦": 3, "序卦": 4, "杂卦": 5}
    selected.sort(key=lambda r: (book_order.get(r["book"], 9), r.get("order", 0),
                                 section_rank(r["section"]), r["paragraph"], source_rank(r["source"])))
    out = []
    for i, r in enumerate(selected, 4):
        out.append({
            "id": f"A{i:04d}", "file": r["file"], "section": r["section"],
            "paragraph": r["paragraph"], "quote": r["quote"], "source": r["source"],
            "source_ref": r["source_ref"], "source_url": r["source_url"],
            "note": excerpt_note(r["note"], 300),
            "note_translation": "",
            "quote_translation": "",
            "note_raw": excerpt_note(r["note_raw"], 300),
            "text_variant": "",
            "tags": [r["hexagram"], r["section"], r["source"]],
            "cand_id": r["cand_id"], "score": r.get("score", 0), "status": "draft",
        })
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scope", choices=["hex", "sishu"], default="hex")
    parser.add_argument("--out", default="")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--stats", action="store_true")
    parser.add_argument("--merge", action="store_true")
    parser.add_argument("--shortlist", action="store_true")
    parser.add_argument("--in", default="")
    parser.add_argument("--hex", type=int, default=180)
    parser.add_argument("--sishu", type=int, default=34)
    args = parser.parse_args()

    if args.merge:
        rows = []
        for name in ("cand_hex.jsonl", "cand_sishu.jsonl"):
            p = WORK / name
            if not p.exists():
                p = TEMP / name
            if p.exists():
                rows.extend(json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip())
        for i, r in enumerate(rows, 1):
            r["cand_id"] = f"C{i:06d}"
            r["scope"] = "hex" if r["book"] == "hex" else "sishu"
        out = Path(args.out) if args.out else WORK / "notes_candidates.jsonl"
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")
        from collections import Counter
        print(json.dumps({"rows": len(rows), "by_scope": Counter(r["scope"] for r in rows),
                          "by_source": Counter(r["source"] for r in rows), "out": str(out)},
                         ensure_ascii=False, default=dict, indent=1))
        return

    if args.shortlist:
        inp = Path(getattr(args, "in")) if getattr(args, "in") else WORK / "notes_candidates.jsonl"
        rows = [json.loads(l) for l in inp.read_text(encoding="utf-8").splitlines() if l.strip()]
        sl = shortlist(rows, args.hex, args.sishu)
        out = Path(args.out) if args.out else WORK / "notes_shortlist.jsonl"
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8") as fh:
            for r in sl:
                fh.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")
        from collections import Counter
        per_hex = Counter(r["file"] for r in sl if r["file"].endswith(".md") and r["file"][:2].isdigit())
        notes = sum(1 for r in sl if r["source"] in ("王弼注", "韩康伯注"))
        shus = len(sl) - notes
        print(json.dumps({
            "rows": len(sl), "by_book": Counter(r["tags"][0] if r["tags"] else "" for r in sl),
            "by_source": Counter(r["source"] for r in sl),
            "per_hex_min": min(per_hex.values()) if per_hex else 0,
            "per_hex_max": max(per_hex.values()) if per_hex else 0,
            "note_shu_ratio": round(notes / shus, 3) if shus else None,
            "out": str(out),
        }, ensure_ascii=False, default=dict, indent=1))
        return

    rows = extract_hex(args.limit) if args.scope == "hex" else extract_sishu(args.limit)
    out = Path(args.out) if args.out else WORK / f"cand_{args.scope}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")
    if args.stats:
        from collections import Counter
        print(json.dumps({
            "rows": len(rows),
            "by_source": Counter(r["source"] for r in rows),
            "by_section": Counter(r["section"] for r in rows),
            "by_file": len({r["file"] for r in rows}),
            "quote_len_avg": round(sum(len(r["quote"]) for r in rows) / max(1, len(rows)), 1),
            "note_len_avg": round(sum(len(r["note"]) for r in rows) / max(1, len(rows)), 1),
            "out": str(out),
        }, ensure_ascii=False, default=dict, indent=1))
    else:
        print(f"{len(rows)} -> {out}")


if __name__ == "__main__":
    main()
