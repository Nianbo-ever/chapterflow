---
name: chapterflow
description: 专用于明确点名 ChapterFlow、番茄/起点/晋江商业网文连载流程（扫榜选题/开书冷启动/黄金三章/卷纲与场景卡/正向包隔离执笔/独立新鲜眼审稿/结构招式去AI味/带增量筛与留出验证的样本蒸馏/台账入账）的中文网文 Skill。如环境已安装专用外部 Skill，可按需协同分流（纯润色不改剧情交接 humanizer-zh、超复杂多线 Canon 交接 novel-control-station、普通从零泛小说交接 chinese-novelist）；若未安装对应外部 Skill，一律由 ChapterFlow 兜底承接。不因泛泛提到小说、续写或润色触发。
---

# ChapterFlow v0.6.8

**商业公式**：点开率（扫榜/书名/简介/前三段钩子）× 完读率（节奏/兑现/喘息/事实账/人味）× 追读率（章末钩子/3–5 章循环/情绪翻转）。  
**最高原则**：**少限制、多描述**——硬限制只守三类，其余用具体正向画面与成品读感驱动，不设机械配额。统一 CLI：`python scripts/chapterflow.py --help`。

## 4 模式骨架与指标责任（按需只读对应手册）
- **构思** → [modes/conceive.md](modes/conceive.md)：**点开率 + 追读率**（`market/` 扫榜与 7 题材实测趋势卡、作者画像冷启动问答、书名简介、黄金三章、卷纲、场景卡、稀疏模式卡检索与旧稿导入）
- **执笔** → [modes/write.md](modes/write.md)：**完读率 + 钩子落地**（先过 `gate` 门控，再由 `chapterflow.py write` 一键组装 ≤6000 字正向包；**严禁加载 `modes/review.md` 与 `craft/mistake-log.md`**）
- **审稿** → [modes/review.md](modes/review.md)：**完读率 + 追读率守门**（独立新鲜眼上下文，见 `docs/agents/`；PASS 须无硬伤 + 原句证明情绪翻转/信息释放；REVISE 仅重写最弱一场最多两轮；过审后半自动候选提取并经确认入账）
- **精修** → [modes/polish.md](modes/polish.md)：**完读率终检**（`lint_prose.py` 套话 + 10 类结构招式软警告 + 删除比例保护；未装 `humanizer-zh` 时本地兜底）

## 3 类不可破的硬限制
1. **安全底线**：新稿只写 `<PROJECT_DIR>/drafts/`；状态入账与风格卡回流必须作者显式 `--confirm`；默认不碰 Obsidian；书籍原文严禁入库；永不自动发布。
2. **事实账**：信息边界（`character_beliefs` 信念层）、物理/时空/资源守恒、对手按最优解出招、破局靠已有筹码与代价（见 [craft/logic-principles.md](craft/logic-principles.md)）。
3. **防未来泄漏与硬门控**：前情采集走 `collect_context.py`，关键阶段切入走 `gate_check.py`。

## 模块索引（按需加载）
- 市场、模块与模板：`market/`（扫榜与 7 题材趋势卡）· `modules/`（按需加载：`innovation.md` 每 5 章创新 / `volume-outline.md` 每卷卷纲）· `templates/`（8 模板）
- 能力与题材：`cards/`（13 张 ≥1000 字能力卡）· `packs/`（12 份题材卡 + 3 份平台包）· `craft/`（心法、正向清单、审稿错题本）
- 蒸馏与评测：`distill/`（先验增量筛 + 五路抽取 + 60 书实测 11 active 模式卡 + 留出验证与生命周期）· `eval/`（A/B/C 三组盲测）· `docs/agents/`（三角色子代理规程）· `docs/REFERENCES.md`
- 统一入口与脚本：`scripts/chapterflow.py`（转发 `write` / `review` / `distill` / `eval` / `gate` / `state` 共 16 脚本，含预留 `gepa_evaluator.py`）
