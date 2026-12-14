# 三种交付物共用一条构建期数据管道

`assets/` 下的 Markdown 与 JSONL 是人工校订的源，CLI 程序、Web 站点与 Agent 技能都需要机器可读数据。早先的 Web 样机里出现过 `hexagrams.json`、`notes.json`、`words.json` 三份共 846 KB 的产物，仓库里却**找不到任何生成脚本**，clone 后无法重建——这使它们成为孤儿产物。故决定：只允许 `tools/build_dataset.py` 一条生成路径，由源生成 `data/*.json`（入库但标 `generated`），三种交付物一律消费该产物，CLI 与技能在此之上再裁剪出自己的嵌入副本。

## Consequences

- 改一个字的注疏必须重新生成全链路，不能只改下游；CI 增加「重生成后无 diff」检查，防止手改产物。
- 样机里那三份 JSON 不得直接搬入仓库，必须由脚本重新产出后才能入库。
- 技能的离线数据是派生副本，其字段裁剪规则也属于该脚本。
