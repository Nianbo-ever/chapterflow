# 模式：构思与商业规划（Conceive）

- **负责商业指标**：**点开率**（书名/简介/黄金三章前三段）× **追读率**（3–5 章核心循环、卷纲波浪、章末钩子）

## 支持的 6 种规划形态（按需切入）

### 0. 开书前扫榜与选题决策（可选，服务点开率）
新书定方向前，按 [market/README.md](../market/README.md) 走完三步轻量表：
1. [market/rank-snapshot.md](../market/rank-snapshot.md)（采集目标平台公开榜单的抽象卖点结构，不录原文）；
2. [market/genre-trend.md](../market/genre-trend.md)（提炼上升组合与饱和雷区）；
3. [market/topic-decision.md](../market/topic-decision.md)（拍板后直接导出「目标读者」与「一句话卖点」填入 `book-card.md`）。

### 1. 书名与简介打磨（服务点开率）
- 输出 3–5 组备选书名（前 8 字立住卖点、反差或核心筹码）；
- 简介控制在 120–220 字，按「当下困境 → 独有筹码与规则反差 → 首次打脸/破局悬念 → 强钩子收口」写出具体画面，避免抽象口号。

### 2. 开书冷启动分层问答与核心循环设计（服务点开率 + 追读率）
- **先读作者画像**：检查工作区或 `~/.chapterflow/author-profile.md`（模板见 [templates/author-profile.md](../templates/author-profile.md)）。凡已记录的平台、文风、视角与禁忌偏好**直接继承，跳过对应问题**，不让作者重复交代。
- **三层递进问答**（每次只问一层、每层最多 3 问，作者给关键词即可展开）：
  - **第一层·商业锚点**：① 这本书给哪类读者看、用什么一句话反差钩住点开？② 主角开局卡在什么切身死局里？③ 选定哪个平台包（`packs/platform-*.md`）与题材卡（`packs/*.md`）？
  - **第二层·博弈引擎**：① 主角手里的独有筹码是什么，它的**硬代价与上限**在哪里？② 前 3–5 章靠什么核心循环持续出爽感或悬念？③ 长期对手想要什么、凭什么不能一波推平？
  - **第三层·声音与人设**：① 主角与首位核心对手的**语言指纹**（句长、职业词域、绝不会说的话）？② 全书不可违背的世界观硬规则（最多 5 条）？
- **直接落盘**：三层答完后，直接生成 1 页 [templates/book-card.md](../templates/book-card.md) 与主要角色的 [templates/character-card.md](../templates/character-card.md)（若作者顺带表达了长期偏好，提示是否追加进 `author-profile.md`）。

### 3. 黄金三章专项 & 卷纲/批量章纲
- 使用 [templates/volume-outline.md](../templates/volume-outline.md)：
  - **黄金三章专项**：第 1 章前三段立异常与处境、第 2 章验筹码边界与首次博弈、第 3 章给首轮清晰兑现并甩出驱动未来 10 章的大钩子（按需加载 [cards/opening-hook.md](../cards/opening-hook.md)、[cards/chapter-cliffhanger.md](../cards/chapter-cliffhanger.md)）；
  - **卷纲与批量章纲**：按 3–5 章一个核心循环排好“压迫 → 博弈 → 兑现 → 喘息”波浪，再拆到每章 2–3 行章纲。

### 4. 动态细纲与场景轮换 → 扩充版单页场景卡（DOME 机制）
1. **基于当前状态只展开下一章细纲（不锁死全书走向）**：
   - 运行 `python scripts/collect_context.py <PROJECT_DIR> --chapter <N> --max-chars 3000` 安全读取已确认前情（写手需要核对旧章物品/台词细节时可运行 `--search "<关键词>"`）；
   - 运行 `python scripts/merge_memory.py check-rotation <PROJECT_DIR> --next-scene-type <类型> --next-release-tier <等级> --next-location-zone <空间区> --next-misjudgment-type <误判类型> --next-pace-mode <文|武>` 查询状态账事实、时间锚、未证实推测清单，并自动校验五项连载配比：
     - **五类场景轮换与文武节奏**：`隔门 / 外出 / 群像 / 行动 / 交易` 同类连续 ≤2 章；**文戏（谈判/对账/登记）连续 ≤2 章，超限强制换武戏（行动/冲突/物资变动）**；压制型释放至少一半靠武戏行动实现；`交易` 章必带非交易副线或冲突升级；
     - **地图扩张（空间层）**：**每 5 章至少 1 个新空间**（楼外 / 地下 / 邻栋 / 街道）且新空间必带**新势力或新规则**；新空间首章由 `assemble_pack.py` 自动全量注入 `physics-cheatsheet.md`；主角活动半径登记进 `story_state.json`，连续 3 章同一空间标软伤；
     - **三级释放配比**：`止损型 / 获利型 / 压制型`，**每 3 章至少 1 次压制型，止损型连续 ≤2 章**；压制型必须同时满足「对手当场吃瘪 + 主角地位可见上升」；
     - **误判去套路**：概率制 **每 3 章 1–2 次**，四类轮换（`信息误判 / 时机误判 / 人心误判 / 代价低估`），同类型连续 ≤1 次；无误判章用代价或对手强招撑张力；
   - 运行 `python scripts/merge_memory.py check-stale <PROJECT_DIR> --chapter <N>` 查看久未出场角色与逾期伏笔（只提醒不阻断）；
   - （若项目已有 `distill/patterns/`）运行 `python scripts/pattern_index.py search <PROJECT_DIR>/distill/patterns --query "<本章冲突关键词>"` 检索 2–3 张高置信模式卡辅助填场景卡。
2. **给 2–3 套真正不同的下一章细纲方案**（标注推荐方案，每套 5–7 行，明确场景类型 / 对手 / 释放等级 / 新信息点）：
   - **开场画面与核心冲突**：主角要做成什么、谁/什么在硬拦他？
   - **对手三问与最优打法**：每个对手知道什么、想要什么、最合理的出招是什么？
   - **破局筹码、合理误判与代价**：主角凭什么已有筹码撬动局面？犯哪条合情理误判、付什么代价？
   - **释放等级与章末钩子**：本章是止损型/获利型/压制型？结尾局势发生什么不可逆变化？
3. **停点、多样性防同构与前置行动级批评**：
   - 等作者拍板后，展开为 1 页 [templates/scene-card.md](../templates/scene-card.md)；
   - **必抽分叉约束**：运行 `python scripts/branch_constraint.py --combo --seed <N>` 从 40 条约束池组合抽取并记录全部 ID 与种子（连写多稿用 `--exclude` 防重复）；
   - **必写避开走向**：按 [distill/ANTI_CLICHE.md](../distill/ANTI_CLICHE.md) 列出 3 条默认套路骨架；
   - **前置行动级批评（MAGNET 审稿前移）**：进入执笔前，先按 [modes/review.md](review.md) 对场景卡执行「行动级批评」，审查对手行动是否最优打法、是否与前章同构、泄漏动机是否成立；不合格直接打回改细纲，通过后登记 `gate_check.py mark --event action-critique-pass` 与 `scene-confirmed`，且上一章已完成状态更新，方可转入 [modes/write.md](write.md)。

### 5. 旧稿逆向导入
若作者已有存稿章节，按 [cards/import-manuscript.md](../cards/import-manuscript.md) 逆向梳理设定、人物语言指纹与 `ledger/` 初始三表，**严禁覆盖原稿**，所有反推内容标注 `[反推-待作者确认]`。
