# 卜卦

## 言绪

你说“卜卦”算不算迷信呢？应该说，对每一个人，人生都是一次伟大的冒险，你无法知道前面会遇到什么，在选择面前，怎么做才好，总有迷茫于前方的时候。所以，先人就想到了占卜，巫师正襟危坐，或密仪典藏，创造出纷杂的卜算之法。

有些观天象而卜当下，有的问生辰而谈今后，还有立涂绘而言利弊，也有拜庙堂而求远见。卜算，也就这样看起来像是一种过去智慧积累下的东西，是传统、历史和愚昧交织的产物。这一切都归结到当前这一刻的选择，至圣言于自知，知者亦无虑。而自知，也确实是最难的部分。所以这卜算多为求外，以外在之力明晰自身之惑，辩尝前路之谜。

故，迷信，起因深陷于信，持惑于所在，而不愿自辨。只希望想来尝试一下卜卦的各位，能好好想一想，自己迷茫之处到底何在，然后再来尝试卜一卦。

卜卦，不会让你更清晰自己的前路，只是让你认清自己的途径，这也不是算命，命运依然在你自己的选择之中。

-----

学易者，很少有不占之人。这里也就是对一些占卜之法的记录、说明，以及便捷使用的工具。当然，也希望这里记录、整理的内容，也能帮助一些刚接触易经的人。

从我本心来说，《易》是一种前人想法的集合，埋藏了一些哲学思考，更多是一种反省自身的工具。所以，看到执迷于占卜、算命的人，也是一种反省自身的镜子，另一种人生，所以这里就是这样，相对而在，矛盾自生。

-----

## 项目说明

这个项目在我看来是一个有趣的尝试。共会提供三种使用方式：Web应用、本地程序，和Agent Skill。

三者**互不依赖**，可各自独立使用：不装 CLI 也能用网页，不上网也能用技能。

### 一、CLI：一个文件，装了就查

```bash
./bugua gua 乾                     # 看一卦：卦象、卦辞、彖传、象传、六爻
./bugua read 789786                # 解卦：本卦丰 → 变卦噬嗑，主读上六
./bugua cast --coin                # 掷六次铜钱起卦（程序随机，含时刻熵）
./bugua cast --yarrow              # 揲蓍法 18 变，逐变校验
./bugua interpret 789786 --question "该不该换工作"   # 需配置模型接口
./bugua list                       # 六十四卦一览
```

- 单个可执行文件，**零运行时依赖**，数据全部内嵌，可离线使用。
- 跨平台：Linux / macOS / Windows，见 [Releases](../../releases)。
- 解卦取爻依朱熹《易学启蒙》七条；`--json` 供脚本消费。
- LLM 解读走系统 `curl` 子进程（因为不引入任何第三方 crate），密钥不入日志、支持 `--print-request` 与 `--key-stdin`。

### 二、Web：一条命令起站

```bash
cp .env.example .env       # 可选：填 BUGUA_API_KEY 与 BUGUA_MODEL
docker compose up -d
# 打开 http://localhost:8080
```

包含《周易》经传全文、216 条注疏、281 条字音释义、41 张带署名的配图、两种筮法的逐步教学与**用户逐次确认**的起卦流程、以及 BYOK 的 AI 解读。

两种部署形态，差别只在 API Key 走哪条通路，且这个差别会显示在界面上：

| 形态               | 密钥位置                         | 代价                           |
| ------------------ | -------------------------------- | ------------------------------ |
| Docker（同源代理） | 服务端进程内存，不落盘、不入日志 | 需要跑一个容器                 |
| 纯静态托管         | 浏览器内存                       | 服务商不允许 CORS 时直连会失败 |

详见 [server/README.md](server/README.md)。

### 三、Skills：给你的 Agent 装一套

```bash
git clone https://github.com/SidneyLYZhang/bugua.git
cp -r bugua/skills/bugua-* ~/.claude/skills/     # 目录按你的客户端而定
```

三个技能，各自自带数据、可离线、不依赖本仓库的 CLI：

| 技能                 | 做什么                                                            |
| -------------------- | ----------------------------------------------------------------- |
| `bugua-divination`   | 带你**亲手**走完揲蓍法（18 变）或铜钱法（6 掷），逐变校验数字     |
| `bugua-reading`      | 由六位爻值（6/7/8/9）推本卦与变卦，按七条取主读文本并出研读式解读 |
| `bugua-yijing-study` | 带读经文：学习路径、字音训诂、术语体系、常见误解                  |

详见 [skills/README.md](skills/README.md)。

## 数据从哪来

一条生成管道，三种交付物共用（见 [ADR 0003](doc/adr/0003-single-generated-dataset.md)）：

```
assets/The_Classic_of_Changes/*.md   68 篇经传
assets/注释/注疏表.jsonl              216 条注疏
assets/注释/易读错字表.json           281 条字词
        │
        ├─ tools/build_dataset.py   → data/*.json          规范数据集（入库，标注 generated）
        ├─ tools/build_cli_data.py  → cli/data/*.txt       CLI 嵌入的紧凑格式
        ├─ tools/build_skills.py    → skills/*/data/*.txt  三种技能各自的数据切片
        └─ tools/build_images.py    → web/public/img/*     三档 WebP + 带署名的清单
```

四个脚本都有 `--check` 或 `--verify-*` 门禁，CI 会断言「重新生成后与提交内容无差异」，防止手改生成物。

## 设计与决策

- [CONTEXT.md](CONTEXT.md)：术语表（本卦/变卦、动爻、爻值、主读文本…），一切文案以此为准。
- [doc/design/site-ia.md](doc/design/site-ia.md)：站点信息架构（21 条路由、四条用户旅程、体积与性能验收线）。
- [doc/adr/](doc/adr/)：八份架构决策记录，含密钥威胁模型、零依赖 CLI、Web 双模式、GitHub Actions 发布。

## 发布（维护者）

CI 与发布全部在 GitHub 上完成（本机只能产出 Windows 二进制，见 [ADR 0008](doc/adr/0008-github-actions-as-sole-build-source.md)）。推一个 tag 就会自动产出三平台二进制、GHCR 镜像、Pages 静态站与带校验和的 Release：

```bash
git push origin main
git tag v1.0.0
git push origin v1.0.0
```

- `ci.yml`：每次 push / PR 跑数据可重建断言、三平台 CLI 测试、4096 组交叉验证、Web 构建、服务端 413 冒烟。
- `release.yml`：三平台二进制矩阵（含 Linux musl 静态版）、Docker 镜像推 GHCR、静态站发 Pages、Release 附 `SHA256SUMS.txt` 与 `skills/`。

发布前本地自检：

```bash
python tools/build_dataset.py --check
python tools/build_cli_data.py --check
python tools/build_skills.py --check
python tools/build_images.py --check
cd cli && cargo test && cd ..
python tools/verify_cli.py --full
cd web && npm ci && npm run build && cd ..
```

## 立场

传统占筮没有可靠的科学预测效力。本项目也不作事件预测，不判断灵验，也不承诺准确率；医疗、法律、投资与涉及他人隐私的问题同样一律不答。

详见 [ADR 0007](doc/adr/0007-non-superstition-output-contract.md)。

## 许可

本仓库混合了代码、自撰文本、古籍原文与配图，四类分别授权，互不覆盖：

| 内容                                                               | 许可                                         | 全文                                                 |
| ------------------------------------------------------------------ | -------------------------------------------- | ---------------------------------------------------- |
| 代码：`cli/` `server/` `web/` `tools/` `scripts/` `.github/`       | MIT                                          | [LICENSE](LICENSE)                                   |
| 项目自撰文本：历史小传、注疏白话、字词辨析、本文档与设计文档       | CC BY-SA 4.0                                 | [LICENSE-CC-BY-SA-4.0.txt](LICENSE-CC-BY-SA-4.0.txt) |
| 古籍原文：《周易》经传、王弼注、韩康伯注、孔颖达疏、朱熹《本义》等 | 公有领域                                     | 底本与来源见各篇末尾「来源」与征引文献台账           |
| 配图：原图与派生 WebP                                              | 逐张标注，公有领域 / CC0 / CC BY-SA 4.0 混有 | 见下文「配图」                                       |

Copyright (c) 2026 SidneyZhang。

### 代码：MIT

可以自由使用、修改、分发与商用，保留版权与许可声明即可。

### 自撰文本：CC BY-SA 4.0

《中国占卜历史小传》、注疏表里的白话翻译、易读错字表里的辨析与说明、README 与 `doc/` 下的设计与决策文档。

- **转载要求**：署名（SidneyZhang）、注明是否经过修改、以相同许可发布；引用第三方内容的段落仍以原页面所示许可为准，转载时请回原页核对。

### 古籍原文：公有领域

《周易》经传与历代注疏本身不产生新的著作权。本项目的贡献在整理、录入、标点与白话疏解，那些部分按自撰文本的 CC BY-SA 4.0 处理。

### 引用他人内容

| 来源              | 许可与边界                                                                                                 |
| ----------------- | ---------------------------------------------------------------------------------------------------------- |
| 中文维基文库      | 经传与传文转录依 CC BY-SA 4.0，原页链接保留在各篇末尾的「来源」行                                          |
| 汉典              | 《说文》《康熙》等字典释义属公有领域文本；汉典站的页面排版与数据整理有其自身权利，本项目只作节引并标注来源 |
| Wikimedia Commons | 配图来源，许可逐张标注，见下                                                                               |

### 配图

图片不适用上面两条许可，各依原图自身的许可。对外发布 41 张，全部来自 Wikimedia Commons，其中 1 张为本项目自绘：

| 许可                       | 张数  | 义务                               |
| -------------------------- | ----- | ---------------------------------- |
| 本项目自绘（卦象结构示意） | 1     | CC BY-SA 4.0                       |
| 公有领域                   | 28    | 无强制署名义务，仍保留来源         |
| CC0 1.0                    | 8     | 无强制署名义务，仍保留来源         |
| **CC BY-SA 4.0**           | **4** | **署名、注明变更、以相同方式共享** |

逐张的 Commons 原题与许可见 [`assets/pics/README.md`](assets/pics/README.md)（人工台账，是唯一人工来源）。派生的署名数据由 [`tools/build_images.py`](tools/build_images.py) 从台账生成到 `web/src/lib/images.gen.ts`，网页的图注与「关于 → 图像来源」据此自动渲染。

**变更声明**：派生图相对原图只做三件事——等比缩放到目标长边（hero 1600 / content 1000 / thumb 400）、转码为 WebP、带 alpha 的压到白底；不裁切、不改色、不增删内容。依据 CC BY-SA 4.0 第 3 条这属于「修改」，转载时请一并注明。

需要署名的四张：

| 文件                     | Commons 原题                                                                                                                        | 作者                                                                                                |
| ------------------------ | ----------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| `01_蓍草五十根`          | [File:Yarrow stalks for I Ching.JPG](https://commons.wikimedia.org/wiki/File:Yarrow_stalks_for_I_Ching.JPG)                         | [CharlieHuang](https://commons.wikimedia.org/wiki/User:CharlieHuang)                                |
| `01_蓍草植株`            | [File:Yarrow (Achillea millefolium).jpg](https://commons.wikimedia.org/wiki/File:Yarrow_(Achillea_millefolium).jpg)                 | [Petar Milošević](https://commons.wikimedia.org/wiki/User:PetarM)                                   |
| `03_前汉书_宋刻本`       | [File:前漢書宋福唐郡庠刻宋元遞修本.jpg](https://commons.wikimedia.org/wiki/File:前漢書宋福唐郡庠刻宋元遞修本.jpg)                   | [松照庵](https://commons.wikimedia.org/wiki/User:%E6%9D%BE%E7%85%A7%E5%BA%B5)                       |
| `06_朱熹_石刻自画像拓本` | [File:Zhu Xi (stone rubbing, Fujian Museum).jpg](https://commons.wikimedia.org/wiki/File:Zhu_Xi_(stone_rubbing,_Fujian_Museum).jpg) | [向史公哲曰](https://commons.wikimedia.org/wiki/User:%E5%90%91%E5%8F%B2%E5%85%AC%E5%93%B2%E6%9B%B0) |
