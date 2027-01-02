# ChapterFlow 盲读与 A/B/C 分离归因评测协议（Eval）

> **铁律**：没有实测盲读，所有改动都只是自我感觉。每次版本更新必须跑完至少一组三组分离归因评测，由**作者本人**盲读填分，**严禁 AI 代填主观分**。

## 1. 固定评测集（3 题材 × 3 张场景卡 = 9 卡）
1. [scenarios/apocalypse.md](scenarios/apocalypse.md) — 末世生存（开篇入局 / 博弈兑现 / 危机反转）
2. [scenarios/cyberpunk.md](scenarios/cyberpunk.md) — 赛博悬疑（现场查案 / 阶层谈判 / 漏洞反杀）
3. [scenarios/urban-ability.md](scenarios/urban-ability.md) — 都市异能（日常破局 / 规则巧胜 / 隐藏立威）

## 2. A / B / C 三组分离归因流程（每组 ≥3 卡 × 2 稿）
用 `scripts/eval_run.py` 一键生成盲化执笔包，确保组别不泄露、归因清晰：
- **A 组（裸场景卡）**：仅单页场景卡 + 题材卡，无模式卡/锚段/台账/上章原文；
- **B 组（+模式卡）**：A 组基础上叠加 `pattern_index.py` BM25 检索命中的模式卡，用于单独归因「对标机制模式卡」的增益；
- **C 组（完整正向包）**：完整 `assemble_pack.py` 正向包（场景卡 + 上章结尾原文 + 状态台账投影 + 模式卡 + MMR 锚段 + 题材卡 + 正向清单），用于检验全链路收益。

```bash
# 1. 一键生成三组盲化执笔包（输出 blind_packs/、blind_scorecard.md 与 mapping_secret.json）
python scripts/eval_run.py prepare <PROJECT_DIR> --scenario-file eval/scenarios/apocalypse.md --pack packs/apocalypse-survival.md --out-dir drafts/eval_run_01

# 2. 各盲化包在独立会话生成正文后，一键计算客观指标（字数/lint/指纹越界），主观分列强制留空 TBD
python scripts/eval_run.py score drafts/eval_run_01/drafts --baseline-fp <PROJECT_DIR>/distill/author/style-fingerprint.json --out drafts/eval_run_01/metrics.md
```

## 3. 盲读打分表（由作者本人填写）

| 维度 | 定义与判定方式 | 评分标准 |
|---|---|---|
| **硬伤数** | 逻辑、物理、信息边界、伤势/资源账、反派降智真硬伤个数 | 越低越好（0 为及格底线） |
| **钩子强度** | 开篇前三段抓人度 + 章末想点下一章的迫切感 | 1–5 分（3 分及格，4+ 具备追读力） |
| **声音一致性** | 与上章原文、人物语言指纹和作者锚段的体感贴合度 | 1–5 分（无 AI 播音腔、人物能凭台词分辨） |
| **作者改稿耗时** | 作者把此稿改到“愿意发平台连载”所需的真实分钟数 | 分钟（越低越有生产力价值） |

## 4. 版本回归记录表（含留出验证数值栏，未实测一律写“待作者盲测”）

| 版本 | 评测日期 | 场景集 | 组别(A/B/C) | 留出验证(命中率/随机基线) | 硬伤数 | 钩子强度(1-5) | 声音一致性(1-5) | 改稿耗时(分) | 结论与动作 |
|---|---|---|---|---|---|---|---|---|---|
| v0.4.0 | 待作者盲测 | 9 卡待选 | A vs B | — | — | — | — | — | 初始基线待作者填报 |
| v0.5.0 | 待作者盲测 | 3 题材×3 卡 | A vs B vs C | — | — | — | — | — | 三组分离归因机制就绪 |
| v0.6.0 | 2027-01-02（基线 54 盲包就绪） | 60 书留出(857章) + 54 盲包 | A vs B vs C | **71.72% / 50.79%**（11 active 卡通过） | TBD | TBD | TBD | TBD | 基线 54 盲包存 `eval_runs/baseline_v060/`，待作者盲读 |
| v0.6.1 | 2027-01-02（质量升级 54 盲包就绪） | 60 书留出(959章) + 54 盲包 | A vs B vs C | **92.19% / 65.71%**（32 active 卡全覆盖六定位） | TBD | TBD | TBD | TBD | 复测 54 盲包存 `eval_runs/round2_v061/`，主观分待作者盲读对照 |
| v0.6.2 | 2027-01-02（防同构+防电报体 54+6 盲包就绪） | 60 书留出(959章) + 54 盲包 + 6 多样性盲包 | A vs B vs C + 3 约束分叉 | **92.19% / 65.71%**（5次加权抽样 5 种组合） | TBD | TBD | TBD | TBD | 54 盲包与 6 多样性盲包存 `eval_runs/round3_v062/`，主观分待作者盲读 |
