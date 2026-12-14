# 配图许可与署名

本文件说明**图片**的授权。图片不在代码许可（[MIT](LICENSE)）与项目自撰文本许可（[CC BY-SA 4.0](LICENSE-CC-BY-SA-4.0.txt)）的覆盖范围内，各依原图自身的许可使用。

## 适用范围

| 位置 | 内容 | 说明 |
|---|---|---|
| `assets/pics/` | 原图（JPG / PNG / SVG） | 素材库，不入库版本控制，可按 `scripts/_fetch_pics.py` 重新取回 |
| `web/public/img/` | 派生 WebP 三档与 SVG | 由 `tools/build_images.py` 从原图转码，随 Web 一起分发 |

## 权威台账

两处记录必须保持一致，任何一处缺失都视为缺陷：

1. [`assets/pics/README.md`](assets/pics/README.md) —— 逐张的 Commons 原题与许可，人工维护，是**唯一人工来源**。
2. [`web/src/lib/images.gen.ts`](web/src/lib/images.gen.ts) —— 由 `tools/build_images.py` 从上述台账生成，携带 `license` / `credit` / `source` 字段，前端据此强制渲染署名。

## 现状统计（对外发布的 41 张）

| 许可 | 张数 | 义务 |
|---|---|---|
| 本项目自撰（`02_卦象结构示意`） | 1 | 依 CC BY-SA 4.0 |
| 公有领域 | 28 | 无强制署名义务，仍保留来源 |
| CC0 1.0 | 8 | 无强制署名义务，仍保留来源 |
| **CC BY-SA 4.0** | **4** | **必须署名、注明变更、以相同方式共享** |

## 四张 CC BY-SA 4.0 图片

| 文件 | Commons 原题 | 作者 |
|---|---|---|
| `01_蓍草五十根` | [File:Yarrow stalks for I Ching.JPG](https://commons.wikimedia.org/wiki/File:Yarrow_stalks_for_I_Ching.JPG) | 待补 |
| `01_蓍草植株` | [File:Yarrow (Achillea millefolium).jpg](https://commons.wikimedia.org/wiki/File:Yarrow_(Achillea_millefolium).jpg) | 待补 |
| `03_前汉书_宋刻本` | [File:前漢書宋福唐郡庠刻宋元遞修本.jpg](https://commons.wikimedia.org/wiki/File:前漢書宋福唐郡庠刻宋元遞修本.jpg) | 待补 |
| `06_朱熹_石刻自画像拓本` | [File:Zhu Xi (stone rubbing, Fujian Museum).jpg](https://commons.wikimedia.org/wiki/File:Zhu_Xi_(stone_rubbing,_Fujian_Museum).jpg) | 待补 |

> **已知缺口**：上表「作者」一列为空。CC BY-SA 4.0 要求指明作者，而本项目建立配图台账时只记录了 Commons 原题与许可，未记录作者名；当前构建环境无法访问 Wikimedia 各域（`commons.wikimedia.org`、`api.wikimedia.org`、`upload.wikimedia.org` 均不可达），因此无法自动补全。
>
> 补全办法：在 `assets/pics/README.md` 的「来源与许可」表里，给这四行各补第 4 个单元格写作者名（其余行可以留空），然后重跑 `python tools/build_images.py`。脚本会读取第 4 列并写入生成的清单，网页图注与「关于 → 图像来源」便会自动显示作者。在补全之前，图注只显示原题与许可链接，「关于」页标为「作者待补」，**署名信息不完整**。

## 变更声明

派生图相对原图只做了三件事：等比缩放到目标长边（hero 1600 / content 1000 / thumb 400）、转码为 WebP（质量 82/80/78）、把带 alpha 的图压到白底。**不裁切、不改色、不添加或移除内容**。依据 CC BY-SA 4.0 第 3 条，这属于「修改」，转载时请一并注明。

`06_先天八卦_太极图`、`01_卜字_小篆`、`02_卦象结构示意` 三张为矢量图，原样复制；其中两张原缺 `viewBox`，已补 `viewBox` 以支持自适应缩放，图形本身未改。

## 转载者需要做的

- **公有领域 / CC0**：可直接使用，无署名义务；本项目仍在各图图注与「关于」页保留来源链接。
- **CC BY-SA 4.0 的四张**：署名（作者 + 许可名 + 原页链接）、注明「已缩放并转码为 WebP」、并以 CC BY-SA 4.0 或兼容许可发布你的衍生作品。

## 与文本许可的关系

图片与文本互不影响：你可以单独转载本项目文本（CC BY-SA 4.0），但其中引用的配图仍受各自许可约束；反之亦然。古籍书影多属公有领域，二维公有领域作品的忠实复制图不产生新的著作权。
