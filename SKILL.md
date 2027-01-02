---
name: chapterflow
description: 面向番茄小说等中文商业网文连载的全流程创作 Skill（开书立意/书名简介/黄金三章/卷纲与场景卡/正向包隔离执笔/独立新鲜眼审稿/轻量体检去AI味精修/旧稿逆向导入/样本蒸馏）。如环境已安装专用外部 Skill，可按需协同分流（如纯润色不改剧情交接 humanizer-zh、超复杂多线 Canon 交接 novel-control-station、普通从零纯文学/泛小说交接 chinese-novelist）；若未安装对应外部 Skill，一律由 ChapterFlow 本身完整兜底承接。
---

# ChapterFlow v0.4.0

**商业公式**：点开率（书名/简介/前三段钩子）× 完读率（节奏/兑现密度/喘息/人味）× 追读率（章末钩子/3–5 章核心循环/情绪翻转）。  
**最高设计原则**：**少限制、多描述**——硬限制只守三类，其余一律用具体正向画面、人物欲求与成品读感驱动，不设机械配额。

## 4 模式骨架与商业指标责任（按需只读对应手册）
- **构思（Conceive）** → [modes/conceive.md](modes/conceive.md)：负责**点开率 + 追读率**（书名简介、核心循环、黄金三章、卷纲/批量章纲、单章场景卡、人物语言指纹与旧稿导入）
- **执笔（Write）** → [modes/write.md](modes/write.md)：负责**完读率 + 钩子落地**（正向执笔包：book-card 精简版 + 上章结尾 800–1200 字原文 + 出场人物语言指纹 + 1 段文风锚例 + 场景卡 + 正向 Do 清单；**严禁加载审稿清单与错题本**）
- **审稿（Review）** → [modes/review.md](modes/review.md)：负责**完读率 + 追读率守门**（独立未参与执笔上下文；PASS 须同时满足无硬伤 + 原句证明情绪翻转或信息释放；REVISE 仅重写最弱一场，最多两轮）
- **精修（Polish）** → [modes/polish.md](modes/polish.md)：负责**完读率终检**（`lint_prose.py` 硬/软分级体检 + 删除比例保护；未装 `humanizer-zh` 时可兜底纯润色）

## 3 类不可破的硬限制
1. **安全底线**：新稿只写 `<PROJECT_DIR>/drafts/`；记忆更新只提草案，经作者确认后才用脚本合并；默认不碰 Obsidian；永不自动发布。
2. **事实账**：严守信息边界（人物只知其所知）、物理/时空/资源守恒、对手按自身最优解出招、破局靠已有筹码与真实代价（见 [craft/logic-principles.md](craft/logic-principles.md)）。
3. **防未来泄漏**：读取前情一律走 `scripts/collect_context.py`，确定性拦截当前章及未来章节/剧透行。

## 模块索引（按需加载）
- 能力卡：`cards/`（开篇钩子、爽点兑现、对话声音、转场、章末钩子、概念预算、读者冷读测试、跨章一致性审计、旧稿导入）
- 模板与台账：`templates/`（书卡、场景卡、卷纲、人物卡、风格卡、记忆增量）· `ledger/`（伏笔、人物、资源三表）
- 蒸馏与题材：`distill/README.md`（3–5 章作者自有样本蒸馏与改稿回流）· `packs/`（6 份五段结构深度题材卡）
- 心法与评测：`craft/`（`logic-principles.md`、`prose-taste.md`、`write-positive.md`、`mistake-log.md` 仅审稿可读）· `eval/`（3 题材 × 3 场景卡盲读与 A/B 评测）
- 脚本：`scripts/collect_context.py` · `count_words.py` · `lint_prose.py` · `style_fingerprint.py` · `merge_memory.py`
