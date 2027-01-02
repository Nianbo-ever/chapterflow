# ChapterFlow v0.4.0

**定位**：面向番茄小说等中文商业网文连载的全流程创作 Skill（零外部依赖）。  
**商业公式**：**点开率**（书名/简介/开篇三段钩子）× **完读率**（节奏/兑现密度/喘息/人味）× **追读率**（章末钩子/3–5 章核心循环/情绪翻转）。  
**最高设计原则**：**少限制、多描述**——只保留三类硬限制（安全底线 / 事实账 / 防未来泄漏），其余写作要求全部写成具体正向画面与成品读感，不设机械配额。

---

## 4 模式骨架与指标责任
1. **构思（[modes/conceive.md](modes/conceive.md)）** → 负责**点开率 + 追读率**：书名与简介打磨、3–5 章核心循环、黄金三章专项、卷纲/批量章纲、扩充版单页场景卡、人物语言指纹与旧稿逆向导入。
2. **执笔（[modes/write.md](modes/write.md)）** → 负责**完读率 + 钩子落地**：只喂正向执笔包（`book-card` 精简版 + 上章结尾 800–1200 字原文 + 出场人物语言指纹 + 1 段作者自有文风锚例 + 单页场景卡 + 正向 Do 清单 `craft/write-positive.md` + 可选题材卡/能力卡），**严禁加载审稿清单与错题本**。
3. **审稿（[modes/review.md](modes/review.md)）** → 负责**完读率 + 追读率守门**：必须换未参与执笔的独立新鲜眼上下文；`PASS` 须同时满足「无硬伤」且「能引原句证明情绪翻转或信息释放至少发生一次」；`REVISE` 只重写最弱一场，最多两轮。
4. **精修（[modes/polish.md](modes/polish.md)）** → 负责**完读率终检**：`scripts/lint_prose.py` 硬/软两级体检 + 删除比例与整段删除保护；如环境未安装 `humanizer-zh`，由本模式完整兜底承接。

---

## 常用脚本（全零外部依赖）
```bash
# 1. 安全只读前情采集（优先保最近章结尾，严控字符上限，拦截未来泄漏与符号链接）
python scripts/collect_context.py <PROJECT_DIR> --chapter 5 --max-chars 3000 --tail-chars 1000 --json

# 2. 客观语义段字数体检
python scripts/count_words.py <PROJECT_DIR>/drafts/ch05.md

# 3. 轻量 prose lint 与精修删除比例保护
python scripts/lint_prose.py <PROJECT_DIR>/drafts/ch05_polished.md --compare-original <PROJECT_DIR>/drafts/ch05.md

# 4. 作者自有样本风格指纹提取 / 新章偏差比对 / 改稿 diff 回流
python scripts/style_fingerprint.py extract ch01.md ch02.md ch03.md --json > distill/style-fingerprint.json
python scripts/style_fingerprint.py compare distill/style-fingerprint.json drafts/ch05.md
python scripts/style_fingerprint.py diff-feedback drafts/ch05.md chapters/ch05.md

# 5. 台账遗忘提醒（只提醒不阻断）与作者确认后一键合并记忆增量
python scripts/merge_memory.py check-stale <PROJECT_DIR> --chapter 5
python scripts/merge_memory.py apply <PROJECT_DIR> drafts/ch05_delta.md --confirm
```

---

## 实测结构指标（v0.4.0，脚本自动核验）
- **可加载 Skill 文件数**：**49 个**（含 `.gitignore`，不含 `.git` 与 `__pycache__`）
- **入口 [SKILL.md](SKILL.md)**：**27 行 / 1,778 字符**
- **自带回归测试**：`python tests/test_chapterflow.py`（**13/13 通过**）

目录结构：`modes/`（4 模式）· `cards/`（9 张按需能力卡）· `templates/`（6 模板）· `ledger/`（3 张状态台账与说明）· `distill/`（样本蒸馏协议）· `craft/`（4 份心法/正向清单/错题本）· `packs/`（6 份五段结构深度题材卡，各 910–999 字）· `eval/`（3 题材 × 3 场景卡盲读与 A/B 评测）· `scripts/`（5 脚本）· `tests/`（13 项自动化测试）。

---

## 安全底线与评测声明
- 三类硬限制见 [SKILL.md](SKILL.md)；所有真实写作质量提升须由作者按 [eval/README.md](eval/README.md) 亲自盲读裁定，严禁 AI 代填主观分。
- 本仓库当前未签入开源 `LICENSE`，**保留所有权利，不可分发/不可商用**（见 [NOTICE.md](NOTICE.md)）。
