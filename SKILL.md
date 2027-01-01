---
name: chapterflow
description: 专用于番茄小说商业连载节奏、明确点名 ChapterFlow、番茄题材包、章节质量门禁（因果/实体/比喻/语言完整性）或授权接入 Obsidian 钩子库的创作与校验 Skill。普通中文小说从零创作优先使用 chinese-novelist；复杂多线 Canon 总控优先使用 novel-control-station；只润色且不改剧情、结构与章末时优先使用 humanizer-zh。不会因泛泛提到小说、续写、润色、玩梗或作者风格而自动触发。
---

# ChapterFlow v0.2.7 (Logic-First Edition)

四层架构：**Router**（触发/分权/`explicit_denied`）→ **Orchestrator**（状态机/停点/事务/恢复）→ **Knowledge Packs + Logic Drills**（`packs/` · `logic-drills/`）→ **Tools**（`chapterflow.py` · `check_logic_tables.py` · `draw_logic_drills.py`）。

质量优先级（不可倒置）：**写前三表脚本校验 → 隔离执笔 → 独立审稿五问 → AI标注与原创自检 → 连续性 → 理解与情绪 → 语言完整性 → 节奏与文风 → 字数**。

> **战略定位与诚实声明**：规则型 OOD（`holdout_v025` `logic`/`entity`）因 `FPR=0.75` 已降级为 `advisory` 辅助参考（**阈值未放宽**）。仓库当前未签入 `LICENSE`，**保留所有权利、不可分发/不可商用**；`metrics_52_novels.json` 降级为仅本地非商用统计参考；人工盲评尚未完成（`UNVERIFIED_PENDING_HUMAN_REVIEW`）。

## 1. 路径约定
- `<SKILL_DIR>`：本 `SKILL.md` 所在目录（只读内置 `config/`、`references/`、`modes/`、`packs/`、`schemas/`、`templates/`、`scripts/`、`data/`）。
- `<PROJECT_DIR>`：用户作品目录（仅在授权 scope 内读写）。运行期缓存一律落盘本机系统缓存目录，不写回 `<SKILL_DIR>`。

## 2. 模式索引（严格按需读取）

| 模式 | 交付物 | 上下文预算（中文字符） | 手册 | 停点 |
|---|---|---|---|---|
| **Plan** | Book Contract / 反派计划卡 / 信息表 / 节拍表 | ≤ 8,000 | [modes/plan.md](modes/plan.md) | 等作者拍板，不偷跑正文 |
| **Conceive** | 2–3 套走向 / 连章纲 | ≤ 14,000 | [modes/conceive.md](modes/conceive.md) | 等作者拍板，不偷跑正文 |
| **Write** | 三表齐备 → 隔离执笔 → 独立五问审稿 → 记忆提案 | 规划 ≤ 14,000 / 执笔 ≤ 6,500 | [modes/write.md](modes/write.md) | **无节拍表禁写正文**；仅写 `drafts/` |
| **Review** | 独立审稿五问（逐条引原句）+ 错题核查 + 随机抽题 | ≤ 10,000 | [modes/review.md](modes/review.md) | 未参与执笔的 Agent 执行，只出报告 |
| **Deslop** | L1/L2/L3 最小精修（**去水不删人**） | 原稿 + 规则 ≤ 3,000（L1） | [modes/deslop.md](modes/deslop.md) | 守逻辑、心理与感官细节 |
| **Craft** | 机制/数据/逻辑对照参考 | ≤ 3,000 | [modes/craft.md](modes/craft.md) | 只答参考，不动作品 |

## 3. 统一 CLI（文本 / `--json`）
```bash
python <SKILL_DIR>/scripts/chapterflow.py route "<请求>" --json
python <SKILL_DIR>/scripts/check_logic_tables.py <TABLES_DIR> --json
python <SKILL_DIR>/scripts/chapterflow.py context <PROJECT_DIR> --chapter <N> --json
python <SKILL_DIR>/scripts/chapterflow.py check <draft.md> --tables-dir <TABLES_DIR> --registry <entity_registry.json> --causal-graph <graph.json> --brief <brief.json> --draft-mode --json
```
退出码：`0` 成功 / `1` 检查未通过 / `2` 参数错误 / `3` 读写失败 / `4` 权限不足 / `5` 部分完成 / `10` 内部错误。

## 4. 硬边界（不可绕过）
1. **最小默认分权与否定硬拦**：默认仅允许 `context:chat`、`context:project:read`、`project:memory:propose`；`draft:write`、`context:obsidian:read`、`obsidian:write`、`project:memory:write`、`chapter:promote`、`external:publish` **默认全部关闭**。否定句解析写入 `explicit_denied` 并在运行时硬拦；`CHAPTERFLOW_REQUIRE_KEY_FILE` 默认开启（外部密钥文件 `>=24` 字符）；`sync --allow-unconfirmed-proposal` 校验令牌精确值。
2. **草稿隔离**：草稿绝不自动进入 Canon；记忆先产出 `state-delta` 提案，经作者确认后才写入。
3. **三表先行（脚本硬校验，不过即停）**：写正文前必须通过 `python <SKILL_DIR>/scripts/check_logic_tables.py <目录>`（缺表/占位符/缺每拍六项直接 `exit=1` 硬停），齐备 [templates/beat-sheet.md](templates/beat-sheet.md)、[templates/antagonist-plan.md](templates/antagonist-plan.md) 与 [templates/information-ledger.md](templates/information-ledger.md)。
4. **真/软隔离与独立五问**：宿主支持隔离子 Agent 时，执笔仅收三表 + `modes/write.md`；审稿必须由未参与写作的 Agent 按 [templates/independent-review-checklist.md](templates/independent-review-checklist.md) 执行五问并逐条引用原句，附 AI 辅助标注与原创自检。
5. **错题集闭环**：作者反馈、改稿 diff 或抽题答错持续追加至 [logic-drills/mistake-log.md](logic-drills/mistake-log.md) 并同步审稿清单（当前 `M-01`–`M-15`）。
6. **暂停红线**：① 与已确认 Canon 冲突；② 核心角色不可逆生死/规则颠覆；③ 缺少前情或缺少三表；④ 权限未授予。

## 5. 按需参考与训练库索引
- **逻辑训练库**：[logic-drills/README.md](logic-drills/README.md) · [beat-template.md](logic-drills/beat-template.md) · [motivation-questions.json](logic-drills/motivation-questions.json) · [contrast-samples.md](logic-drills/contrast-samples.md) · [mistake-log.md](logic-drills/mistake-log.md)
- **模板**：[beat-sheet.md](templates/beat-sheet.md) · [antagonist-plan.md](templates/antagonist-plan.md) · [information-ledger.md](templates/information-ledger.md) · [independent-review-checklist.md](templates/independent-review-checklist.md)
- **参考**：[routing.md](references/routing.md) · [permissions.md](references/permissions.md) · [state-machine.md](references/state-machine.md) · [context-budget.md](references/context-budget.md) · [writer-packet.md](references/writer-packet.md)
- 数据口径与许可见 [DATA.md](DATA.md) 与 [logic-drills/README.md](logic-drills/README.md)（`CC BY-NC` 数据集仅作研究参考，不复制原文，不进商用包）。
