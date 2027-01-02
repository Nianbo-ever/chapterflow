# 模式：构思与商业规划（Conceive）

- **负责商业指标**：**点开率**（书名/简介/黄金三章前三段）× **追读率**（3–5 章核心循环、卷纲波浪、章末钩子）

## 支持的 5 种规划形态（按需切入）

### 1. 书名与简介打磨（服务点开率）
- 输出 3–5 组备选书名（前 8 字立住卖点、反差或核心筹码）；
- 简介控制在 120–220 字，按「当下困境 → 独有筹码与规则反差 → 首次打脸/破局悬念 → 强钩子收口」写出具体画面，避免抽象口号。

### 2. 开书立意与核心循环设计（服务追读率）
- 填写 1 页 [templates/book-card.md](../templates/book-card.md)，定死一句话卖点、**3–5 章核心循环**、主角欲望/恐惧/筹码代价、长期对手与世界观硬规则；
- 为主要出场角色建立 [templates/character-card.md](../templates/character-card.md)，尤其写透**语言指纹**（句长、高频词域、口癖、绝不会说的词）。

### 3. 黄金三章专项 & 卷纲/批量章纲
- 使用 [templates/volume-outline.md](../templates/volume-outline.md)：
  - **黄金三章专项**：第 1 章前三段立异常与处境、第 2 章验筹码边界与首次博弈、第 3 章给首轮清晰兑现并甩出驱动未来 10 章的大钩子（按需加载 [cards/opening-hook.md](../cards/opening-hook.md)、[cards/chapter-cliffhanger.md](../cards/chapter-cliffhanger.md)）；
  - **卷纲与批量章纲**：按 3–5 章一个核心循环排好“压迫 → 博弈 → 兑现 → 喘息”波浪，再拆到每章 2–3 行章纲。

### 4. 单章走向决策 → 扩充版单页场景卡
1. **读前情与查台账（连载续写必做）**：
   - 运行 `python scripts/collect_context.py <PROJECT_DIR> --chapter <N> --max-chars 3000` 安全读取已确认前情（自动拦截未来章节与未来剧透行）；
   - 运行 `python scripts/merge_memory.py check-stale <PROJECT_DIR> --chapter <N>` 查看久未出场角色与逾期伏笔（**只提醒不阻断**）。
2. **给 2–3 套真正不同的走向**（标注推荐方案，每套 5–7 行）：
   - **开场画面与核心冲突**：主角要做成什么、谁/什么在硬拦他？
   - **对手最优解**：反派按自身利益最合理的出招是什么？
   - **破局筹码与代价**：主角凭什么已有筹码撬动局面？付出什么代价？
   - **本章兑现点与章末钩子**：情绪如何翻转？结尾局势发生什么不可逆变化？
3. **停点**：等作者拍板后，展开为 1 页 [templates/scene-card.md](../templates/scene-card.md)（含开场钩子、3–5 个情节点、场景序列进出状态、兑现点、章末钩子与硬约束），再转入 [modes/write.md](write.md)。*(仅当作者明确要求“直通出章”且无设定冲突时，可直接选用推荐方案进执笔。)*

### 5. 旧稿逆向导入
若作者已有存稿章节，按 [cards/import-manuscript.md](../cards/import-manuscript.md) 逆向梳理设定、人物语言指纹与 `ledger/` 初始三表，**严禁覆盖原稿**，所有反推内容标注 `[反推-待作者确认]`。
