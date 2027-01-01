---
name: chapterflow
description: 专用于番茄小说商业连载节奏、明确点名 ChapterFlow、番茄题材包、章节质量门禁（因果/实体/比喻/语言完整性）或授权接入 Obsidian 钩子库的创作与校验 Skill。普通中文小说从零创作优先使用 chinese-novelist；复杂多线 Canon 总控优先使用 novel-control-station；只润色且不改剧情、结构与章末时优先使用 humanizer-zh。不会因泛泛提到小说、续写、润色、玩梗或作者风格而自动触发。
---

# ChapterFlow v0.2.6 (Logic-First Edition)

四层架构：**Router**（触发/分权）→ **Orchestrator**（状态机/停点/事务/恢复）→ **Knowledge Packs + Logic Drills**（`packs/` · `logic-drills/`）→ **Tools**（`scripts/chapterflow.py` 与 `scripts/draw_logic_drills.py`）。

质量优先级（不可倒置）：**生成期逻辑（节拍表/反派计划/信息表）→ 独立审稿五问 → 连续性 → 理解与情绪 → 语言完整性 → 节奏与文风 → 字数**。

> **战略转向**：五版验证表明，单纯靠正则规则门禁查不出真逻辑问题且误报高。本版停修正则门禁，改为把逻辑训练进**写前生成流程 + 独立审稿五问 + 错题集闭环**。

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
python <SKILL_DIR>/scripts/chapterflow.py context <PROJECT_DIR> --chapter <N> --json
python <SKILL_DIR>/scripts/chapterflow.py check <draft.md> --registry <entity_registry.json> --causal-graph <graph.json> --brief <brief.json> --draft-mode --json
```
退出码：`0` 成功 / `1` 检查未通过 / `2` 参数错误 / `3` 读写失败 / `4` 权限不足 / `5` 部分完成 / `10` 内部错误。

## 4. 硬边界（不可绕过）
1. **最小默认分权**：`draft:write`、`context:obsidian:read`、`obsidian:write`、`project:memory:write`、`chapter:promote`、`external:publish` **默认全部关闭**（显式 `deny` 优先于 `grant`）；`external:publish` 永不自动允许。
2. **草稿隔离**：草稿绝不自动进入 Canon；记忆先产出 `state-delta` 提案，经作者确认后才写入。
3. **三表先行（无节拍表禁写正文）**：写正文前必须备齐 [templates/beat-sheet.md](templates/beat-sheet.md)（每拍含目标/动机/知识边界/对方反制/代价/状态变化）、[templates/antagonist-plan.md](templates/antagonist-plan.md)（目标/资源/底线/失败条件/每步算计）与 [templates/information-ledger.md](templates/information-ledger.md)（每章只揭 1 谜、留 2 谜）。
4. **真/软隔离与独立五问**：宿主支持隔离子 Agent 时，执笔仅收三表 + `modes/write.md`；审稿必须由未参与写作的 Agent 按 [templates/independent-review-checklist.md](templates/independent-review-checklist.md) 执行五问并逐条引用原句。
5. **错题集闭环**：作者每次反馈新问题或抽题答错，自动追加至 [logic-drills/mistake-log.md](logic-drills/mistake-log.md) 并同步审稿清单。
6. **暂停红线**：① 与已确认 Canon 冲突；② 核心角色不可逆生死/规则颠覆；③ 缺少前情或缺少三表；④ 权限未授予。

## 5. 按需参考与训练库索引
- **逻辑训练库**：[logic-drills/README.md](logic-drills/README.md) · [beat-template.md](logic-drills/beat-template.md) · [motivation-questions.json](logic-drills/motivation-questions.json) · [contrast-samples.md](logic-drills/contrast-samples.md) · [mistake-log.md](logic-drills/mistake-log.md)
- **模板**：[beat-sheet.md](templates/beat-sheet.md) · [antagonist-plan.md](templates/antagonist-plan.md) · [information-ledger.md](templates/information-ledger.md) · [independent-review-checklist.md](templates/independent-review-checklist.md)
- **参考**：[routing.md](references/routing.md) · [permissions.md](references/permissions.md) · [state-machine.md](references/state-machine.md) · [context-budget.md](references/context-budget.md) · [writer-packet.md](references/writer-packet.md)
- 数据口径与许可见 [DATA.md](DATA.md) 与 [logic-drills/README.md](logic-drills/README.md)（`CC BY-NC` 数据集仅作研究参考，不复制原文，不进商用包）。
