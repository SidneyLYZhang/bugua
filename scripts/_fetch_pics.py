# -*- coding: utf-8 -*-
"""下载《中国占卜历史小传》配图，并生成图注清单。

用法：python scripts/_fetch_pics.py
图片来源：Wikimedia Commons（公有领域 / CC0 / CC BY 系）。
"""
import json
import os
import subprocess
import sys
import time
import urllib.parse

UA = "BuguaHistoryIllustrator/1.0 (local research project)"
OUT = r"K:\bugua\assets\pics"

# (目标文件名, Commons 文件标题, 所属章节, 图注)
PLAN = [
    # ---------- 导言 / 封面 ----------
    ("00_封面_伏羲画卦图.jpg",
     "File:Guo Xu album dated 1503 (1).jpg",
     "封面",
     "伏羲观卦图。明代郭诩（1456–约1526）绘，画伏羲俯察所画卦象。用于封面或导言，呼应「伏羲画卦」的传说起点。"),

    # ---------- 第一章 龟与蓍 ----------
    ("01_龟腹甲卜辞_武丁期.jpg",
     "File:Shang Inscribed Tortoise Plastron (for divination).jpg",
     "第一章 1.1 灼龟与数蓍",
     "商代武丁时期刻辞龟腹甲，用于占卜。中国国家博物馆藏。呼应「卜」这条路的实物。"),

    ("01_牛肩胛骨卜辞_宾组.jpg",
     "File:Shang Inscribed Ox Scapula (for divination).jpg",
     "第一章 1.1 灼龟与数蓍",
     "商代武丁时期宾组贞人刻辞牛肩胛骨。卜辞载体有龟甲与兽骨两种，此为后者。"),

    ("01_牛骨刻辞墨拓.jpg",
     "File:Shang dynasty inscribed scapula Ink rubbing.jpg",
     "第一章 1.1 灼龟与数蓍",
     "大型牛骨刻辞墨拓本。拓片能看清卜辞行款，适合配合「前辞、命辞、占辞、验辞」格式的讲解。"),

    ("01_卜辞旬亡祸_库林藏品.jpg",
     "File:Oracle bone from the Couling-Chalfant collection.jpg",
     "第一章 1.1 灼龟与数蓍",
     "库林—方法敛旧藏甲骨，刻辞内容正是问「未来十日有无祸事」，与文中「癸巳卜，㱿贞，旬亡祸」句式直接对应。"),

    ("01_卜字_甲骨文.svg",
     "File:卜-oracle.svg",
     "第一章 1.1 灼龟与数蓍",
     "「卜」字甲骨文写法，一竖一横，正是一道兆纹之形。可配《说文解字》「灼剥龟也，象灸龟之形」。"),

    ("01_卜字_小篆.svg",
     "File:卜-seal.svg",
     "第一章 1.1 灼龟与数蓍",
     "「卜」字小篆写法，与《说文解字》所用字形相合。"),

    ("01_蓍草五十根.jpg",
     "File:Yarrow stalks for I Ching.JPG",
     "第一章 1.5 《系辞》大衍章",
     "占筮用的五十根蓍草茎。直接对应「大衍之数五十，其用四十有九」。"),

    ("01_蓍草植株.jpg",
     "File:Yarrow (Achillea millefolium).jpg",
     "第一章 1.1 灼龟与数蓍",
     "蓍草（Achillea millefolium）植株。筮法所数的蓍策，取自此草。"),

    ("01_说文解字_段注本书影.jpg",
     "File:Shuowen Jiezi Zhu, page 1.jpg",
     "第一章 1.1 灼龟与数蓍",
     "《说文解字注》书影。文中「卜」「筮」二字的释义出自此书。"),

    ("01_尚书_洪範书影.jpg",
     "File:Annotated Edition of \u201cThe Book of Documents\u201d WDL11378.jpg",
     "第一章 1.2 《洪範》稽疑",
     "《尚书》注解本书影（美国国会图书馆藏）。配「立时人作卜筮，三人占，则从二人之言」一段。"),

    ("01_周礼_注疏书影.jpg",
     "File:Commentaries on the Rites of Zhou.jpg",
     "第一章 1.3 《周礼》大卜",
     "《周礼》注疏书影。配「大卜掌三兆之法……掌三易之法」一段。"),

    ("01_诗经_御笔诗经图.jpg",
     "File:Shi Jing.jpg",
     "第一章 1.4 《诗经》里的日常",
     "清高宗御笔《诗经》图写本。配《鄘风·定之方中》「卜云其吉，终然允臧」。"),

    # ---------- 第二章 筮例与经传 ----------
    ("02_左传书影.jpg",
     "File:春秋左氏傳.jpg",
     "第二章 2.1 《左传》筮例",
     "《春秋左氏传》书影。春秋筮例的主要材料来源。"),

    ("02_卦象结构示意.svg",
     "File:I Ching hexagram structure.svg",
     "第二章 2.1 《左传》筮例",
     "卦象结构示意图，以既济卦为例，标出六爻次序、下卦上卦。讲「遇《观》之《否》」「本卦变卦」时可用。"),

    ("02_孔子像_曲阜孔府.jpg",
     "File:Confucius Portrait, Kongzi (Confucius) Family Mansion, Qufu (13044335945).jpg",
     "第二章 2.4 孔子与卜筮",
     "曲阜孔府藏孔子像。配《论语·子路》「不恒其德，或承之羞。不占而已矣」。"),

    ("02_战国竹简_文字载体.jpg",
     "File:Warring States Bamboo Slips (10185662494).jpg",
     "第二章 2.3 经传成型",
     "战国楚竹简。用于说明战国时期文本的书写载体，与经传成书的年代背景相配。"),

    ("02_周易_宋刻本书影.jpg",
     "File:I Ching Song Dynasty print.jpg",
     "第二章 2.3 经传成型",
     "宋刻本《周易》书影。配「卦爻辞已经当成筮占的公共文本」及王弼注、孔颖达疏一节。"),

    # ---------- 第三章 制度化与象数 ----------
    ("03_前汉书_宋刻本.jpg",
     "File:前漢書宋福唐郡庠刻宋元遞修本.jpg",
     "第三章 3.1 《汉书·艺文志》",
     "《前汉书》宋福唐郡庠刻宋元递修本。《汉书·艺文志》易类小序即出此书。"),

    ("03_史记_点校本扉页.jpg",
     "File:史记.jpg",
     "第三章 3.2 《史记》卜筮列传",
     "《史记》书影。配《日者列传》《龟策列传》两篇。"),

    ("03_汉画像石_墓门.jpg",
     "File:Eastern Han Stone Tomb Doors.jpg",
     "第三章 3.3 象数与灾异",
     "东汉画像石墓门（南阳汉画馆藏）。作为汉代图像与术数观念的背景图。"),

    ("03_天象图_敦煌星图.jpg",
     "File:Dunhuang star map.jpg",
     "第三章 3.3 象数与灾异",
     "敦煌星图（约公元700年）。配灾异、天人相应一路的讲法，说明汉代象数与占星共享同一前提。"),

    # ---------- 第四章 玄学与义理 ----------
    ("04_王弼像_南薰殿.jpg",
     "File:至聖先賢半身像 冊-107-王弼.jpg",
     "第四章 4.1 王弼得意忘象",
     "王弼半身像，南薰殿旧藏，台北故宫博物院藏。配《周易略例·明象》「得意而忘象」。"),

    ("04_郭璞像.jpg",
     "File:Guo Pu.jpg",
     "第四章 4.3 乱世里的筮法实用面",
     "郭璞像。配《晋书·艺术传》与《洞林》筮例一节。"),

    # ---------- 第五章 注疏定于一尊 ----------
    ("05_孔颖达像_三才图会.jpg",
     "File:Kong Yingda.jpg",
     "第五章 5.1 《周易正义》的编纂",
     "孔颖达像，出《三才图会》。配《五经正义》奉诏编纂一节。"),

    ("05_四库全书_周易正义提要书影.jpg",
     "File:The Complete Library in Four Sections (Siku Quanshu) WDL3020.jpg",
     "第五章 5.1 / 第七章 7.2",
     "《四库全书》书影（美国国会图书馆藏）。两处引用四库提要，可共用此图。"),

    ("05_敦煌星图_北极紫微垣.jpg",
     "File:Dunhuang Star Chart BLX273 OR8210S3326R2 8.jpg",
     "第五章 5.3 官修目录中的易学图谱",
     "敦煌星图北极紫微垣部分（约公元700年）。配李淳风《乙巳占》占星一节。"),

    # ---------- 第六章 图书与本义 ----------
    ("06_河图洛书_图式.jpg",
     "File:Shishutu.png",
     "第六章 6.1 图书之学",
     "易图之一（朱熹《周易本义》系统）。北宋刘牧等以此为洛书，朱熹则以之为河图，正是图书之学聚讼所在。"),

    ("06_先天八卦_太极图.svg",
     "File:Yinyang Bagua Earlier Heaven Octagon.svg",
     "第六章 6.1 图书之学",
     "先天（伏羲）八卦方位图，配太极。配邵雍先天易与朱熹《本义》卷首九图。"),

    ("06_伏羲六十四卦方圆图.png",
     "File:Fuxi order grid and circle (SBE vol 16, 1882).png",
     "第六章 6.1 图书之学",
     "伏羲六十四卦次序方图与圆图。配邵雍《皇极经世书》先天易骨架。"),

    ("06_邵雍像_南薰殿.jpg",
     "File:至聖先賢半身像 冊-114-邵雍.jpg",
     "第六章 6.1 图书之学",
     "邵雍半身像，南薰殿旧藏，台北故宫博物院藏。"),

    ("06_程颐像.jpg",
     "File:宋崇政殿说书程颐.jpg",
     "第六章 6.2 程颐《伊川易传》",
     "程颐像。配「理无形也，故假象以显义」一段。"),

    ("06_朱熹像_南薰殿.jpg",
     "File:至聖先賢半身像 冊-117-朱熹.jpg",
     "第六章 6.3 朱熹《本义》",
     "朱熹半身像，南薰殿旧藏，台北故宫博物院藏。配「《易》本卜筮之书」与《筮仪》。"),

    ("06_朱熹_石刻自画像拓本.jpg",
     "File:Zhu Xi (stone rubbing, Fujian Museum).jpg",
     "第六章 6.3 朱熹《本义》",
     "朱熹对镜自画像石刻拓本（福建博物院藏），是公认较可靠的朱熹写实肖像。可与南薰殿像对照。"),

    # ---------- 第七章 考据与流变 ----------
    ("07_顾炎武像_清代学者像.jpg",
     "File:Gu yanwu.jpg",
     "第七章 7.2 清代考据易",
     "顾炎武像，出《清代学者像》。配《日知录》一路的考据方法。"),

    ("07_皮锡瑞像.jpg",
     "File:皮錫瑞.jpg",
     "第七章 7.2 清代考据易",
     "皮锡瑞像。配《经学历史》「不考其源流，莫能通古今之变」。"),

    ("07_永乐大典_书影.jpg",
     "File:Yongle Dadian Encyclopedia 1403.jpg",
     "第七章 7.2 清代考据易",
     "《永乐大典》书影。配清代辑佚汉易注文一节。"),

    ("07_乾隆通宝_铜钱正面.jpg",
     "File:Qianlong Tongbao (乾隆通寶) Fujian Mint - Michaelp42 01.jpg",
     "第七章 7.3 民间筮法的流变",
     "乾隆通宝铜钱。铜钱法以三枚铜钱掷六次成卦，此为实物。"),

    ("07_乾隆通宝_铜钱背面.jpg",
     "File:Qianlong Tongbao (乾隆通寶) Fujian Mint - Michaelp42 02.jpg",
     "第七章 7.3 民间筮法的流变",
     "乾隆通宝背面（满文局名）。与正面成对，说明钱背为阳、钱面为阴的起卦依据。"),

    ("07_八卦铜镜_宋代.jpg",
     "File:Song Bronze Bagua Mirror with Eight Trigrams Decor.jpg",
     "第七章 7.1 图书易的延续",
     "宋代八卦纹铜镜（台北故宫博物院藏）。图书之学下渗民间的一个实物旁证。"),
]


def api(params, retries=5):
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    for i in range(retries):
        out = subprocess.run(["curl", "-s", "-m", "60", "-A", UA, url], capture_output=True)
        try:
            return json.loads(out.stdout.decode("utf-8", "replace"))
        except Exception:
            time.sleep(2 + i * 3)
    return {}


def fetch_one(title, width=1600):
    d = api({
        "action": "query", "format": "json", "titles": title,
        "prop": "imageinfo", "iiprop": "url|size|extmetadata|mime",
        "iiurlwidth": str(width),
    })
    ps = d.get("query", {}).get("pages", {})
    for p in ps.values():
        if p.get("missing") is not None:
            return None
        ii = (p.get("imageinfo") or [{}])[0]
        if not ii:
            return None
        em = ii.get("extmetadata", {})
        return {
            "url": ii.get("thumburl") or ii.get("url"),
            "orig": ii.get("url"),
            "mime": ii.get("mime"),
            "w": ii.get("width"), "h": ii.get("height"),
            "lic": em.get("LicenseShortName", {}).get("value", "?"),
            "artist": (em.get("Artist", {}).get("value", "") or ""),
            "credit": (em.get("Credit", {}).get("value", "") or ""),
            "desc": (em.get("ImageDescription", {}).get("value", "") or ""),
            "page": ii.get("descriptionurl"),
        }
    return None


def strip_html(s):
    import re
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def download(url, path, retries=3):
    for i in range(retries):
        out = subprocess.run(
            ["curl", "-s", "-L", "-m", "180", "-A", UA, "-o", path, url],
            capture_output=True,
        )
        if out.returncode == 0 and os.path.exists(path) and os.path.getsize(path) > 2000:
            return True
        time.sleep(2 + i * 2)
    return False


def main():
    os.makedirs(OUT, exist_ok=True)
    records = []
    for i, (fname, title, chapter, note) in enumerate(PLAN, 1):
        info = fetch_one(title)
        if not info or not info["url"]:
            print(f"[{i}/{len(PLAN)}] MISSING  {title}")
            records.append({"file": fname, "title": title, "chapter": chapter,
                            "note": note, "ok": False})
            time.sleep(1.0)
            continue
        path = os.path.join(OUT, fname)
        ok = download(info["url"], path)
        size = os.path.getsize(path) if os.path.exists(path) else 0
        print(f"[{i}/{len(PLAN)}] {'OK ' if ok else 'FAIL'} {fname}  {size//1024}KB  {info['lic']}")
        records.append({
            "file": fname, "title": title, "chapter": chapter, "note": note,
            "ok": ok, "bytes": size, "mime": info["mime"],
            "lic": info["lic"],
            "artist": strip_html(info["artist"])[:120],
            "page": info["page"],
            "orig_w": info["w"], "orig_h": info["h"],
        })
        time.sleep(1.0)

    with open(os.path.join(OUT, "_manifest.json"), "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)
    okc = sum(1 for r in records if r.get("ok"))
    print(f"\nDONE {okc}/{len(records)}")


if __name__ == "__main__":
    main()
