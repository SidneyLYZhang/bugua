# 卜卦 Agent 技能（3 个）

三个可独立使用的 Agent 技能，全部**自包含、可离线**：数据已内嵌在各自 `data/` 目录，不需要安装本项目的 CLI，也不需要联网。

正文以各技能的 `SKILL.md` 为准，本表只是索引。

| 技能 | 一句话 | 数据 |
|---|---|---|
| `bugua-divination` | 带你**亲手**走完揲蓍法（18 变）或铜钱法（6 掷），每一变替你对账 | `data/hexagram-table.txt`（64 卦一览，5 KB）|
| `bugua-reading` | 由六位爻值（6/7/8/9）**取辞**：定本卦变卦、按七条取主读文本、引原文与注疏 | `data/hexagrams.txt`（经文全文，84 KB）、`data/notes-digest.txt`（注疏摘要，123 KB）|
| `bugua-yijing-study` | 带读经文：学习路径、读音与破读、训诂四法、术语与常见误解 | `data/words.txt`（281 条字词，248 KB）|

## 安装

技能就是「一个目录 + 一份 `SKILL.md`」。把需要的目录整个复制到你所用客户端的技能目录即可；三个技能互不依赖，可以只装其中一个。

### Claude Code / DeepSeek Harness 等读取 `skills/` 目录的客户端

```bash
git clone https://github.com/SidneyLYZhang/bugua.git
mkdir -p ~/.claude/skills        # 或 ~/.dsh/skills，按你的客户端而定
cp -r bugua/skills/bugua-*       ~/.claude/skills/
```

### 其他客户端

把 `bugua-*/` 目录放进该客户端约定的技能目录（例如 OpenAI 的 `~/.codex/skills/`、Cursor 的 `.cursor/skills/`）。若客户端不支持技能目录，直接把 `SKILL.md` 的内容贴进对话首条消息也能用，但那样**会丢掉 `data/` 数据**，解读质量会下降。

### 验证安装

对你的 Agent 说：

> 我这一卦是 7 8 9 7 8 6，第一个数是初爻。请帮我解卦。

正确行为：它会先确认爻序方向，算出本卦与变卦，按动爻个数（此例 1 个动爻，在九三）取主读文本，并从数据里逐字引用爻辞，最后给出不含事件预测的解读。

此例的标准答案是：六爻自初至上为 阳、阴、阳、阳、阴、阴，**本卦为丰（雷火丰，离下震上）**；动爻是九三与上六，**变卦为噬嗑（火雷噬嗑，震下离上）**；动爻 2 个，按七条应读本卦两条动爻爻辞，**以上六为主**。若 Agent 给出别的卦名，多半是爻序方向搞反了——这也正是要求先确认方向的原因。

## 立场

这三个技能都遵守同一份输出契约：**不预测事件、不评价灵验、医疗/法律/投资/他人隐私与生死四类拒答**，解读固定分为「卦象 / 主读文本 / 注疏与字音 / 几种可能理解 / 可自省的问题」，并明确标注「AI 生成，非预言」。详见仓库 `doc/adr/0007-non-superstition-output-contract.md`。

## 数据从哪来

三个技能的 `data/` 由 `tools/build_skills.py` 从仓库根 `data/` 生成（而 `data/` 又由 `tools/build_dataset.py` 从 `assets/` 的 Markdown 与 JSONL 生成）。**不要手改 `data/` 下的文件**，改源后重新生成即可。
