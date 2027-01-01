# ChapterFlow v0.2.6 改造进度追踪（逻辑优先训练版）

- **主目录**：`<SKILL_DIR>`
- **改前完整备份**：`<BACKUP_DIR>/chapterflow-v025-20270101-160040`（318 文件 / SHA-256 0 失配）
- **冻结规则校验**：`docs/audits/v025-frozen-rule-hashes.json` → **4/4 MATCH**（`entities.py` / `language_integrity.py` / `metaphors.py` / `reconcile.py` 未改动）
- **当前状态**：`v0.2.6` **停在本地待作者审查状态**（未 commit、未 push、未上传发布、未创建 `LICENSE`）

## 七项任务完成总览

| 任务 | 状态 | 核心交付物与校验结果 |
|---|---|---|
| 任务一：节拍表先行 | **已完成** | `templates/beat-sheet.md` + `logic-drills/beat-template.md`（每拍 6 项必填）；`modes/write.md` 设为开写前硬门禁 |
| 任务二：反派计划先行 | **已完成** | `templates/antagonist-plan.md`（目标/资源/底线/失败条件/每步算计） |
| 任务三：信息表 | **已完成** | `templates/information-ledger.md`（谁知/何时知/读者知，硬锁每章揭 1 谜、留 2 谜） |
| 任务四：独立审稿清单 | **已完成** | `templates/independent-review-checklist.md`（未参与写作的独立 Agent 执审，逐问附原句引用） |
| 任务五：错题集 | **已完成（已实战闭环）** | `logic-drills/mistake-log.md` 首批录入 `M-01`–`M-07`；三篇试写独立审稿后追加 `M-08`–`M-10` 并同步回审稿清单 |
| 任务六：数据集转化（不喂正文） | **已完成（仅结构转化）** | `logic-drills/README.md`（来源与许可表，标注 `CC BY-NC` 非商用）、`motivation-questions.json`（60 题）、`contrast-samples.md`（80 组对照）、`scripts/draw_logic_drills.py`；**未下载或复制任何公开数据集原文** |
| 任务七：情绪与细节 | **已完成** | 节拍表与 `modes/deslop.md` 固化「压抑→侥幸→恐惧/爆发→钩子」+ 主角心理/动作/感官细节必备（去水不删人） |

## 三题材试写与独立审稿结果（`docs/evals/logic-pilots/`）

| 试写包 | 纯字数（`count_words.py`） | 前置三表 | 独立审稿判定 | 主要抓出缺陷 |
|---|---|---|---|---|
| `01-urban-ability-delivery`（都市异能送餐） | `2,021`（PASS） | 齐备 | `REVISION_REQUIRED`（0过/1修/4阻） | 门外→门内空间断层与电动车消失、反派约束失效与实名留证、巧合回拨、异能 2 小时规则 vs 昨夜、视角越界（`SIQA-13` 踩坑） |
| `02-apocalypse-stockpile`（末世囤货） | `2,150`（PASS） | 齐备 | `REVISE`（1过/4修） | 男靴威慑 vs 台词矛盾、4 处限制视角盲区/`LOT-04` 证据跳步、遮光帘重复拉严 |
| `03-rule-horror`（规则怪谈） | `2,106`（PASS） | 齐备 | `REVISE`（4过/1修） | 手持检查笔误写“头顶”且室内未断电骤黑、“右肘”误写“青紫的右肩” |

> **说明**：三篇试写初稿刻意保留未经返修的原始状态，以便作者真实评估“三表+隔离执笔+独立五问审稿”首轮能抓出多少真问题。

## 未完成 / 未验证 / 人工待办
- **作者盲读打分未完成**：`docs/evals/logic-pilots/blind-reading-sheet.md` 严格留空（`UNVERIFIED_PENDING_HUMAN_REVIEW`），严禁 AI 代填。
- **三篇试写初稿尚未按独立审稿清单返修重审**：等待作者先确认是否要按修复清单跑第二轮改稿复审，或先亲自盲读初稿抓更多错题。
- **历史遗留未验证项**：v0.2.4 72 章 A/B 盲评包（`blind-eval-v024/blind_pack/scoring_sheet.csv`）仍待人类评分；v0.2.5 `holdout_v025_ood` 仍为如实 `FAIL`（本轮按要求停修正则门禁）；`LICENSE` 未创建；未 git commit / push。
