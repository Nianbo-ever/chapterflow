# ChapterFlow v0.5.0

**定位**：面向番茄、起点、晋江等中文商业网文连载的全流程创作 Skill（零外部依赖）。  
**商业公式**：**点开率**（扫榜/书名/简介/前三段钩子）× **完读率**（节奏/兑现/喘息/事实账/人味）× **追读率**（章末钩子/3–5 章核心循环/情绪翻转）。  
**最高设计原则**：**少限制、多描述**——硬限制只守三类（安全底线 / 事实账 / 防未来泄漏与硬门控），其余全部写成具体正向描述，不设机械配额。

---

## 4 模式骨架与指标责任
1. **构思（[modes/conceive.md](modes/conceive.md)）** → **点开率 + 追读率**：`market/` 开书前扫榜、`author-profile.md` 跨项目偏好继承与三层冷启动问答、书名简介、黄金三章、卷纲、场景卡、模式卡检索与旧稿导入。
2. **执笔（[modes/write.md](modes/write.md)）** → **完读率 + 钩子落地**：先过 `gate_check.py` 门控，再由 `assemble_pack.py` 一键组装 ≤6000 字正向包（上章结尾 800–1200 字原文 + 台账投影 + BM25 模式卡 + MMR 锚段 + 场景卡 + 正向清单 + 题材/平台卡）；**严禁加载 `modes/review.md` 与 `craft/mistake-log.md`**。
3. **审稿（[modes/review.md](modes/review.md)）** → **完读率 + 追读率守门**：必须换未参与执笔的独立新鲜眼上下文；`PASS` 须无硬伤且引原句证明情绪翻转或信息释放；`REVISE` 只重写最弱一场最多两轮；过审确认后入账 `state/story_state.json` 并投影台账。
4. **精修（[modes/polish.md](modes/polish.md)）** → **完读率终检**：`lint_prose.py` 套话 + 三类结构招式软警告 + 删除比例与整段删除保护；未装 `humanizer-zh` 时本地兜底。

---

## 核心脚本（全部零外部依赖）
```bash
# 1. 硬门控（scene-confirmed / review-pass / delta-confirmed）与执笔包一键组装
python scripts/gate_check.py check <PROJECT_DIR> --chapter 5 --stage write
python scripts/assemble_pack.py <PROJECT_DIR> --chapter 5 --scene-card drafts/ch05_scene.md --out drafts/ch05_write_pack.md

# 2. 结构化故事状态入账（单一事实源 story_state.json -> 投影 ledger/*.md）、信念查询与遗忘提醒
python scripts/merge_memory.py apply <PROJECT_DIR> drafts/ch05_delta.md --confirm
python scripts/merge_memory.py query-belief <PROJECT_DIR> --character "陆远"
python scripts/merge_memory.py check-stale <PROJECT_DIR> --chapter 5

# 3. 蒸馏管线：切章骨架校验 -> 跨章聚合与成卡门槛 -> BM25 检索 -> 留出验证自动降级
python scripts/distill_extract.py validate drafts/raw_extract.jsonl
python scripts/distill_aggregate.py aggregate drafts/raw_extract.jsonl --out-dir <PROJECT_DIR>/distill
python scripts/pattern_index.py search <PROJECT_DIR>/distill/patterns --query "兑现 打脸"
python scripts/distill_validate.py <PROJECT_DIR>/distill/patterns drafts/holdout.jsonl --demote

# 4. 体检、分布指纹与改稿回流闭环
python scripts/count_words.py <PROJECT_DIR>/drafts/ch05.md
python scripts/lint_prose.py <PROJECT_DIR>/drafts/ch05_polished.md --compare-original <PROJECT_DIR>/drafts/ch05.md
python scripts/style_fingerprint.py extract ch01.md ch02.md ch03.md > distill/author/style-fingerprint.json
python scripts/feedback_loop.py record <PROJECT_DIR> --chapter 5 --draft drafts/ch05.md --edited chapters/ch05.md

# 5. A/B/C 三组盲测一键组装与客观指标汇总（主观分强制留空 TBD）
python scripts/eval_run.py prepare <PROJECT_DIR> --scenario-file eval/scenarios/apocalypse.md --out-dir drafts/eval_01
```

---

## 实测结构指标（v0.5.0，脚本自动核验）
- **可加载 Skill 文件数**：**69 个**（含 `.gitignore`，不含 `.git` 与 `__pycache__`）
- **入口 [SKILL.md](SKILL.md)**：**26 行 / 1,901 字符**
- **自带回归测试**：`python tests/test_chapterflow.py`（**19/19 通过**）

目录结构：`modes/`（4 模式）· `market/`（4 份扫榜与选题决策）· `cards/`（9 张能力卡）· `templates/`（8 模板）· `ledger/`（4 张投影台账与说明）· `distill/`（抽取规程与三类产物管线）· `craft/`（4 份心法/正向清单/错题本）· `packs/`（6 份题材卡 + 3 份平台包）· `eval/`（A/B/C 三组盲测与 9 卡场景集）· `docs/`（[REFERENCES.md](docs/REFERENCES.md) 溯源登记）· `scripts/`（13 脚本）· `tests/`（19 项自动化测试）。

---

## 安全底线、参考溯源与评测声明
- 三类硬限制见 [SKILL.md](SKILL.md)；全部参考仓库机制与独立实现差异登记于 [docs/REFERENCES.md](docs/REFERENCES.md)。
- 真实写作质量提升须由作者按 [eval/README.md](eval/README.md) 亲自盲读裁定，严禁 AI 代填主观分。
- 本仓库当前未签入开源 `LICENSE`，**保留所有权利，不可分发/不可商用**（见 [NOTICE.md](NOTICE.md)）。
