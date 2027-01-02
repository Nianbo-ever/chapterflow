# ChapterFlow v0.6.8

> **单点核心卖点：带先验增量筛与留出验证的中文商业网文蒸馏管线**——不靠空泛“写得更有张力”的常识提示词，而是从真实爆款对标书与作者自有样本中，通过「先验清单 → 五路并行抽取 → 三重验证成卡 → 跨书合并/冲突保留 → 留出验证自动淘汰 → 稀疏 BM25 + MMR 自动组装」闭环，把可验证的商业机制直接送进每一章的执笔决策点（零原文入库、零角色专名、零外部依赖）。

### 60 本书全量实测蒸馏数据（2027-01-02，真实跑出）
- **蒸馏规模**：60 本中文商业网文（训练集 **4,066 章**[每本开篇 45 章 + 2 段中段高潮]，留出验证集 **959 章**[严格取每本最后 20% 章节不参与蒸馏]）
- **三重验证成卡与六定位全覆盖**：**34 张**通过三重验证（证据 + 预测力 + 非显而易见），**32 张** `active` 模式卡通过留出验证并留存稀疏检索池（入局 6 / 推进 4 / 兑现 6 / 喘息 6 / 反转 5 / 高潮 5），增量分布：**新增 9 / 推翻 9 / 加深 14（新增+推翻占 56.2%）**
- **留出验证实测**：**整体命中率 `92.19%` vs 随机基线 `65.71%`（`+26.48%`）**；2 张未跑赢基线自动降级为 `observe`
- **内置 35 段原创锚段库**：`distill/anchors/anchors.json` 覆盖开场/博弈/兑现/喘息/章末/修辞/意境七类（每类 5 段，含 5 段场景内感官锚点与 5 段意境发动机范文），由 `assemble_pack.py` 联动八维色调与 MMR 自动注入
- **版权与隔离核查**：原书目录已加入 `.gitignore`，仓库内（含已纳入 Git 追踪的 `distill/books/` 60 书纯抽象档案）零原文句子、零角色专名

---

## 全流程商业闭环（点开率 × 完读率 × 追读率）
**最高原则**：**少限制、多描述**——硬限制只守三类（安全底线 / 事实账 / 防未来泄漏与硬门控），其余一律用详细正向画面与成品读感驱动，不设机械配额。

1. **构思（[modes/conceive.md](modes/conceive.md)）** → **点开率 + 追读率**：`market/` 每周扫榜规程 + 7 题材 60 书实测趋势卡、`author-profile.md` 跨项目偏好继承与三层冷启动问答、书名简介、黄金三章、卷纲、场景卡、稀疏模式卡检索与旧稿导入。
2. **执笔（[modes/write.md](modes/write.md)）** → **完读率 + 钩子落地**：先过 `gate` 硬门控，再由 `chapterflow.py write` 一键组装 ≤6,000 字正向包（上章结尾 800–1200 字原文 + 单一事实源台账投影 + 稀疏 BM25 模式卡 + MMR 锚段 + 题材/平台包 + 正向清单）；**严禁加载 `modes/review.md` 与 `craft/mistake-log.md`**。
3. **审稿（[modes/review.md](modes/review.md)）** → **完读率 + 追读率守门**：独立新鲜眼上下文（三角色标准规程见 `docs/agents/`）；`PASS` 须无硬伤且引原句证明情绪翻转或信息释放；`REVISE` 只重写最弱一场最多两轮；过审后半自动提取候选变更，作者确认入账 `state/story_state.json` 并同步更新模式卡生命周期计数。
4. **精修（[modes/polish.md](modes/polish.md)）** → **完读率终检**：`lint_prose.py` 套话 + 10 类结构招式软警告 + 删除比例与整段删除保护；未装 `humanizer-zh` 时本地兜底。

---

## 统一 CLI 入口（全部零外部依赖）
```bash
python scripts/chapterflow.py --help
python scripts/chapterflow.py gate check <PROJECT_DIR> --chapter 5 --stage write
python scripts/chapterflow.py write <PROJECT_DIR> --chapter 5 --scene-card drafts/ch05_scene.md --out drafts/ch05_write_pack.md
python scripts/chapterflow.py review lint drafts/ch05_polished.md --compare-original drafts/ch05.md
python scripts/chapterflow.py distill search distill/patterns --query "兑现 打脸" --positioning 兑现
python scripts/chapterflow.py state propose <PROJECT_DIR> --chapter 5 --draft drafts/ch05.md --out drafts/ch05_delta.md
python scripts/chapterflow.py state apply <PROJECT_DIR> drafts/ch05_delta.md --confirm --patterns-dir distill/patterns --used-patterns P-11
python scripts/chapterflow.py eval prepare <PROJECT_DIR> --scenario-file eval/scenarios/apocalypse.md --out-dir drafts/eval_01
```

---

## 实测结构指标（v0.6.8，脚本自动核验，与 Git 追踪完全一致）
- **可加载 Skill 文件数**：**386 个**（含已纳入 Git 的 60 本书纯抽象蒸馏档案与 `.gitignore`，不含 `.git` 与 `__pycache__`）
- **入口 [SKILL.md](SKILL.md)**：**26 行 / 1,929 字符**
- **自带回归测试**：`python tests/test_chapterflow.py`（**31/31 通过**）

目录结构：`modes/`（4 模式）· `modules/`（按需模块：每 5 章创新发散收敛 + 每卷分层卷纲）· `market/`（扫榜规程 + 7 题材实测趋势卡）· `cards/`（13 张 ≥1000 字能力卡）· `packs/`（12 份题材卡 + 3 份平台包，全 ≥900 字）· `templates/`（8 模板 + 40 条分叉约束池）· `ledger/`（投影台账：人物/档案/信念/资源/伏笔/道具/空间/时间锚/推测/轮换）· `distill/`（先验增量筛 + 五路抽取规程 + 60 书抽象档案 + 32 active 模式卡 + 35 段锚段库）· `craft/`（5 份心法/精简正向清单/审稿错题本/物理速查表）· `eval/`（冻结六层评测协议、五人格读者层与 9 卡场景集）· `docs/`（`agents/` 三角色规程 + [REFERENCES.md](docs/REFERENCES.md) 14 来源溯源）· `licenses/`（MIT 参考许可原文，含 humanizer）· `scripts/`（16 脚本，含统一 CLI `chapterflow.py`、`metrics.py` 与 `gepa_evaluator.py`）· `tests/`（31 项自动化测试）。

---

## 许可与开源状态声明
- 根目录已准备 MIT 协议候选文件 [LICENSE.candidate](LICENSE.candidate)，**尚未正式启用**，等待作者最终确认后再重命名为 `LICENSE`（详见 [NOTICE.md](NOTICE.md)）。
- 全部 12 个参考开源项目的机制来源与差异登记于 [docs/REFERENCES.md](docs/REFERENCES.md)；所有主观盲读分须由作者按 [eval/README.md](eval/README.md) 亲自填写，严禁 AI 代填。
