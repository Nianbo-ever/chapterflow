# 模式：规划与细纲（Plan）

> 预算：≤ 8,000 中文字符。按需读 1 份 `packs/genres/<genre>/planning.md` + [logic-gates.md](../references/logic-gates.md) + [entity-governance.md](../references/entity-governance.md)。

## 执行步骤
1. **书级合同（Book Contract）**：开书时先填 `templates/book-contract.md`（并符合 `schemas/book-contract.schema.json`），锁定读者/承诺/发动机/反承诺/命名风格卡/比喻偏好与禁用表面标记。
2. **明确章节功能**（勿每章套同一高压四拍）：`入局 / 推进 / 兑现 / 反扑 / 关系 / 经营 / 线索 / 代价 / 蓄势 / 爆发`。
3. **先建因果图，再出 Brief**：用 `schemas/scene-causal-graph.schema.json` 构建场景因果图，并运行 `chapterflow.py check-logic <graph.json> --chapter <N>` 确保无孤儿结果、孤儿行动、知识越界、时间/空间/资源冲突与巧合救场。
4. **事前实体治理**：检查 `memory/entity_registry.json`；默认每章新增具名实体 ≤ 2 个（重要实体 ≤ 1 个），一次性路人优先使用身份称呼。
5. **生成章节 Brief**：按 `templates/chapter-brief.md` 写入因果摘要、情绪账本、知识边界、状态变化、实体预算、比喻预算、不可改事实、钩子偿还计划。
6. **停点**：仅交付规划与 Brief，**等作者拍板，绝不偷跑正文**。
