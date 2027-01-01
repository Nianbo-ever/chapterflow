---
name: chapterflow
description: 专用于番茄小说商业连载节奏、明确点名 ChapterFlow、番茄题材包、章节质量门禁（因果/实体/比喻/语言完整性）或授权接入 Obsidian 钩子库的创作与校验 Skill。普通中文小说从零创作优先使用 chinese-novelist；复杂多线 Canon 总控优先使用 novel-control-station；只润色且不改剧情、结构与章末时优先使用 humanizer-zh。不会因泛泛提到小说、续写、润色、玩梗或作者风格而自动触发。
---

# ChapterFlow v0.2.3

四层架构：**Router**（触发/分权）→ **Orchestrator**（状态机/停点/事务/恢复）→ **Knowledge Packs**（`packs/`）→ **Tools**（`scripts/chapterflow.py` 与 `scripts/lib/`）。

质量优先级（不可倒置）：**逻辑 → 连续性 → 理解 → 语言完整性 → 节奏与文风 → 字数**。

## 1. 路径约定
- `<SKILL_DIR>`：本 `SKILL.md` 所在目录（只读内置 `config/`、`references/`、`modes/`、`packs/`、`schemas/`、`templates/`、`scripts/`、`data/`）。
- `<PROJECT_DIR>`：用户作品目录（仅在授权 scope 内读写）。运行期缓存一律落盘本机系统缓存目录，不写回 `<SKILL_DIR>`。

## 2. 模式索引（严格按需读取）

| 模式 | 交付物 | 上下文预算（中文字符） | 手册 | 停点 |
|---|---|---|---|---|
| **Plan** | Book Contract / 细纲 / 因果图 | ≤ 8,000 | [modes/plan.md](modes/plan.md) | 等作者拍板，不偷跑正文 |
| **Conceive** | 2–3 套走向 / 连章纲 | ≤ 14,000 | [modes/conceive.md](modes/conceive.md) | 等作者拍板，不偷跑正文 |
| **Write** | Writer Packet → 草稿 → 门禁 → 记忆提案 | 规划 ≤ 14,000 / 执笔 ≤ 6,500 | [modes/write.md](modes/write.md) | 仅写 `drafts/`，不入 Canon |
| **Review** | 五轨审稿与门禁报告 | ≤ 10,000 | [modes/review.md](modes/review.md) | 只出问题清单，不改稿 |
| **Deslop** | L1/L2/L3 最小精修与复测 | 原稿 + 规则 ≤ 3,000（L1） | [modes/deslop.md](modes/deslop.md) | 守逻辑与语言完整性 |
| **Craft** | 机制/数据/技法参考 | ≤ 3,000 | [modes/craft.md](modes/craft.md) | 只答参考，不动作品 |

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
3. **写前治理**：正文只能使用已登记实体或本章批准的新增实体；先建因果图再写正文；初稿允许 `+15%` 缓冲保完整。
4. **真/软隔离诚实标注**：宿主支持隔离子 Agent 时，执笔仅收 `writer-packet` + `modes/write.md`；否则标记为软隔离。
5. **暂停红线**：① 与已确认 Canon 冲突；② 核心角色不可逆生死/规则颠覆；③ 缺少前情且无可用输入；④ 权限未授予。

## 5. 按需参考索引
- [routing.md](references/routing.md) · [permissions.md](references/permissions.md) · [state-machine.md](references/state-machine.md) · [context-budget.md](references/context-budget.md) · [writer-packet.md](references/writer-packet.md)
- [logic-gates.md](references/logic-gates.md) · [entity-governance.md](references/entity-governance.md) · [metaphor-policy.md](references/metaphor-policy.md) · [language-integrity.md](references/language-integrity.md) · [evaluation.md](references/evaluation.md)
- 数据口径与限制见 [DATA.md](DATA.md)；旧 `stages/`、`genres/`、`authors/`、`craft/` 路径仅保留跳转说明（完整旧示例已移出可加载包至作者本地备份）。
- `route` 输出的是 `suggested_permissions`（建议，非授权）；`check` 及单项检查子命令默认 `strict=True`；`--allow-missing-gates` 诊断模式返回 `PARTIAL=5`。
