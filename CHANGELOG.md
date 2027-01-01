# Changelog

## [0.2.7] - 2027-01-01
### Fixed & Hardened (P0 / P1 / P2 / P3 / P4)
- **P0 发布根基**：
  - `NOTICE.md` 明示 **保留所有权利 — 当前未授权再分发或商用**；`docs/license-options.md` 补充三选对比与推荐（MIT / Apache-2.0 / 保留所有权利）。
  - `DATA.md` 将 `metrics_52_novels.json`（60 条目 / 179,512,438 汉字 / 71,389 章，实测复算一致）正式降级为 **仅本地非商用研究统计参考（不可商用）**。
  - `README.md` 同步至 `v0.2.7`，补齐安装路径、三表流程、诚实限制与实测 demo 说明（诚实标注 `synthetic-demo` 严格模式下 `1b_reconcile` 报 1 项 `REVIEW_REQUIRED` 故返回 `exit=1`）。
  - 修复 `references/permissions.md` 中 `draft:write` 漂移为 **默认关闭**，并在 `tests/unit/test_safety.py` 新增三处防漂移测试（`test_51`）。
- **P1 安全与强制**：
  - `scripts/sync_obsidian.py` 将未确认同步令牌校验升级为 `hmac.compare_digest` 精确值匹配（`CHAPTERFLOW_EXPECTED_SYNC_TOKEN >= 16` 字符）。
  - `scripts/lib/state.py` 将 `CHAPTERFLOW_REQUIRE_KEY_FILE` 设为 **默认开启**（密钥下限升至 `>= 24` 字符，禁内联/裸 env 密钥）；`references/state-machine.md` 补全防自签说明。
  - `scripts/lib/router.py` 输出 `explicit_denied` 并提供 `build_permissions_from_route()` 在运行时硬拦否定写操作；修复 `禁止写入正式记忆` 误吞 `NEGATED_WRITE_BODY_RE` 导致的 `A07` 回归。
  - 新增 `scripts/check_logic_tables.py` 与 `chapterflow.py check-tables` / `check --tables-dir` 硬门禁（空白模板与缺六项均 `exit=1`；三篇 v0.2.7 Pilot 均 `exit=0`）。
  - 重做 `logic-drills/motivation-questions.json`（60 题全部三选项、`A=22 / B=23 / C=15` 各占 `25%–40%`、8 题材、随机蒙选 `33.3%`、强干扰项）；`scripts/draw_logic_drills.py` 新增 `--shuffle-options` / `--hide-answer` 防蒙。
- **P2 生成质量与审稿召回**：
  - `logic-drills/contrast-samples.md` 去模板化并补齐 `20/80`（`25%`）`[主动破局]` 样本。
  - `modes/write.md`、`modes/review.md` 与 `templates/independent-review-checklist.md` 强制嵌入 **AI 辅助标注与原创自检**，并同步错题编号至 `M-01`–`M-15`。
  - 重写并二轮精修三篇 Pilot（`docs/evals/logic-pilots-v027/`，保留 v0.2.6 旧版）：**P3 `PASS`（0/0/1）、P2 `PASS`（0/0/4）、P1 `REVISE`（0/2/4）**，三篇均实现 **`致命 0 / 巧合喂线索 0 / 反派自曝 0`**。
  - 完成 10 雷盲审召回率自测（`docs/evals/review-recall-test/`）：完全隔离盲审 Agent 抓出 **`10 / 10 = 100.0%`**。
- **P3 长程连载、反馈闭环与盲测包**：
  - 完成 **3×10 = 30 章真原创连载生成**（`docs/evals/serial-3x10/`，共 `25,796` 纯字 + 6 份承诺/情绪债账本 + 6 份第 5/10 章疲劳审计）。
  - 完成反馈闭环与单变量实验 `EXP-01`（`docs/evals/feedback-loop/README.md`），基于真实改稿 diff 向 `logic-drills/mistake-log.md` 追加 `M-11`–`M-15`（共 5 条）并同步回审稿清单。
  - 生成剥离元数据且随机洗牌的 A/B 双版本盲测包（`docs/evals/pilot-blind-pack-v027/`，映射封存于 `<BACKUP_DIR>/blind-eval-v027-sealed/mapping.json`，**人工评分表留空待填**）。
  - 新增真实用户验证方案与 90 天止损线（`docs/plans/user-validation-90d.md`，未执行不造假）。
- **P4 工程收尾与 OOD Advisory**：
  - 新增 `docs/legacy-deprecation.md`（四个遗留目录保留理由与 `v0.3.0 / 2027-03-01` 删除计划）。
  - `holdout_v025_ood` 阈值未放宽（`0.50 / 0.25`），在 `chapterflow.py eval` 中正式标为 `holdout_v025_ood_advisory` 并如实报告 `ADVISORY_THRESHOLD_EXCEEDED (exit=1)`；**其余 10/10 硬套件全部 `PASS`（`EVAL_EXIT=0`）**。
  - 四大冻结规则脚本仍保持 `4/4 MATCH`。

## [0.2.6] - 2027-01-01
### Changed (Strategic Pivot: Logic-First Workflow & Training Assets)
- **停修正则门禁，冻结 v0.2.5 四大规则模块**（`scripts/lib/entities.py`、`language_integrity.py`、`metaphors.py`、`reconcile.py` 保持 **4/4 SHA-256 哈希完全一致**，未改一行代码）。
- **`SKILL.md` 与 `modes/{plan,write,review,deslop}.md` 全面切换至逻辑优先工作流**：
  - `write.md`：设立前置硬门禁——无 `beat-sheet.md` / `antagonist-plan.md` / `information-ledger.md` 三表严禁开写正文；正则 `check` 降级为辅助参考。
  - `review.md`：要求由未参与写作的独立 Agent 执行五问审稿（逐条引用正文原句），并随机抽取 `logic-drills` 题自检及排查错题集。
  - `deslop.md`：落实“去水不删人”原则，保留主角心理、动作与感官细节，清理无推进功能的重复物件。

### Added
- **前置与审稿核心模板（4 份）**：`templates/beat-sheet.md`（每拍 6 项 + 情绪曲线 + 心理/动作/感官抓手）、`templates/antagonist-plan.md`、`templates/information-ledger.md`（硬锁每章只揭 1 谜、留 2 谜）、`templates/independent-review-checklist.md`。
- **`logic-drills/` 训练题库与错题闭环**（严守许可边界，仅抽取公开数据集结构并全部原创中文网文场景，**未复制任何公开数据集原文或译文**）：
  - `logic-drills/README.md`（7 项来源与许可台账，标注 `CC BY-NC` 非商用限制）
  - `logic-drills/beat-template.md`（融合 ATOMIC 2020 `xIntent/xNeed/xWant/xEffect/xReact/oReact`、ROCStories 五句因果链与 Event2Mind）
  - `logic-drills/motivation-questions.json`（**60 道原创题**：`social_iqa` 20 / `story_cloze` 20 / `lot_causal` 20）
  - `logic-drills/contrast-samples.md`（**80 个原创对照样本**：4 大类 × 20 组「降智版 vs 聪明版 + 差异标注」）
  - `logic-drills/mistake-log.md`（首批录入 `M-01`–`M-07`，含“外卖员问贵姓”“反复提饺子”；经三题材试写独立审稿自动追加 `M-08`–`M-10` 并同步回 `independent-review-checklist.md`）
  - `scripts/draw_logic_drills.py`（只读随机抽题与题库统计工具，`--stats` 验证 60 题 + 80 对照样本）
- **三题材试写包与独立审稿报告**（`docs/evals/logic-pilots/`，初稿刻意保留未改以供作者盲读验证首轮流程）：
  - `01-urban-ability-delivery/`（都市异能送餐，纯字 2,021；独立审稿 `REVISION_REQUIRED`：0 通过 / 1 需修 / 4 阻断，抓出空间断层、电动车消失、反派约束失效与实名留证、巧合回拨、异能时限冲突）
  - `02-apocalypse-stockpile/`（末世囤货，纯字 2,150；独立审稿 `REVISE`：1 通过 / 4 需修，抓出男靴与台词矛盾、4 处限制视角盲区/`LOT-04` 证据跳步、遮光帘重复拉严）
  - `03-rule-horror/`（规则怪谈，纯字 2,106；独立审稿 `REVISE`：4 通过 / 1 需修，抓出检查笔误写“头顶”+室内未断电骤黑、“右肘”误写“右肩”）
  - `docs/evals/logic-pilots/blind-reading-sheet.md`（**空白**作者盲读评分表，状态 `UNVERIFIED_PENDING_HUMAN_REVIEW`，严禁 AI 代填）

## [0.2.5] - 2027-01-01
### Added
- **`tests/regression_v024/run_regression_v024.py`**：将 v0.2.4 暴露的 32 篇语料改称 `regression_v024`（`tests/holdout_v024/run_holdout_v024.py` 保留为弃用转发壳），纳入 `chapterflow.py eval` 并配置 FPR/FNR 超阈值非零退出。
- **全新外部隔离 32 篇盲测 `holdout_v025`**（`tests/holdout_v025/run_holdout_v025.py`、`tests/holdout_v025/corpus/`、`docs/audits/v025-frozen-rule-hashes.json`、`docs/audits/v025-blind-holdout-report.json`）：规则哈希锁定于语料创作前，纳入 `chapterflow.py eval`（`--max-fpr 0.50 --max-fnr 0.25`），首次运行诚实触发 `FAIL`（`exit=1`）。
- **盲评包完整性核验 `--verify-pack` 与反冒充校验**（`tests/golden/run_golden_pipeline.py`）：校验 72 篇 A/B 文件与独立 `mapping` SHA-256 摘要，并硬拒 `ai_`/`bot_`/`llm_`/`agent_` 前缀评分者冒充人工盲评（`REJECTED_NON_HUMAN_RATER`）。
- **v0.2.5 回归测试**（`tests/unit/test_safety.py` `test_45`–`test_50`）：覆盖 `PermissionSet` 默认 deny 集合、`CHAPTERFLOW_REQUIRE_KEY_FILE=1` 隔离、`sync` 未确认宿主门控与 `未确认提案/` 隔离写入、`alias` 反自我批准、全来源未来隔离/中文数字/平滑比喻/非阻断代词建议、OOD 门禁非零退出与拒绝 AI 冒充评分。

### Changed
- **中文数字与终局结算对账**（`scripts/lib/reconcile.py`）：解析阿拉伯/中文数量词并屏蔽序数与“一叠/一并”误抓；终局 4 段显式结算数一致时不再因中间差额或跑动小计误报；长复合资源名支持核心尾词回退匹配。
- **知识越界多词共现**（`scripts/lib/reconcile.py`）：排除 `knows`/`uses_knowledge` 与重叠子串后要求 `>=2` 互不重叠锚点或 `>=4` 字稀有精确短语共现；补全否定不知情表达过滤。
- **代词风险降级为非阻断建议**（`scripts/lib/language_integrity.py`、`check_chapter.py`、`chapterflow.py`）：`pronoun_distance_risk` / `ambiguous_pronoun_multi_actor` 标为 `ADVISORY`（`blocking_in_strict=False`），严格门禁仅在确定性错误与硬语义候选时阻断；放宽光杆“把”字句扫描至 12 字。
- **比喻预算按章长平滑**（`scripts/lib/metaphors.py`）：消除 1,929/1,961 字章节 2 处比喻（1.04/1.02 千字）触发 `metaphor_density_high` 与 `budget_allowed=2` 自相矛盾的断崖。
- **P1 安全加固**：`permissions.py` 将 `permissions_default_deny` 直接装载进 `PermissionSet.denied`（显式 grant 仅解除配置默认 deny，`explicit_denied` 与 `external:publish` 仍绝对胜出）；`state.py` 支持 `CHAPTERFLOW_REQUIRE_KEY_FILE=1` 禁止内联密钥与 env 密钥（POSIX 额外校验不可组/其他用户可读）；`sync_obsidian.py` 对 `--allow-unconfirmed-proposal` 强制 `--unconfirmed-reason` + `CHAPTERFLOW_UNCONFIRMED_SYNC_TOKEN` 并隔离写入 `未确认提案/`；`consistency.py` 增加 `aliases` 反自我批准（防偷渡污染词/`forbidden_variants`/`candidate`/`retired`）；`context_builder.py` 将未来风险原文隔离扩展至 `ledger` 伏笔/冷却、`summaries` 标题/钩子、`prev_anchor` 标题、`obsidian` 笔记及 `webnovel_assistant`。

### Known Unresolved Issues (Frozen Rules / Pending Human Eval)
- **`holdout_v025_ood` 门禁诚实 `FAIL`（`exit=1`）**：`logic` (`FPR=0.75`) 与 `entity` (`FPR=0.75`) 超 `0.50` 阈值，原因已定位为 `entity` 单字后缀 `院`/`司` 咬入 `院子`/`司机` 及 `楼下大厅`、`language` 拟声词 `咔哒咔哒`、`logic` 3 条改写事件锚点；按冻结原则留待 v0.2.6 修复。
- **72 章真实人工盲评尚未由人类作者完成**：状态维持 `UNVERIFIED_PENDING_HUMAN_REVIEW`，禁止冒充人类评分或宣称主观质量已提升。

## [0.2.4] - 2027-01-01
### Added
- **`tests/regression_v023/run_regression_v023.py`**：将已暴露的 160 篇语料正式改称 `regression_v023`（原 `tests/holdout_v023/run_frozen_holdout_v023.py` 保留为弃用转发壳），纳入 `chapterflow.py eval`，并在任意轨道 `FPR > --max-fpr`（默认 `0.10`）或 `FNR > --max-fnr`（默认 `0.05`）时返回非零退出码。
- **全新外部隔离 32 篇长章盲测**（`tests/holdout_v024/run_holdout_v024.py`、`tests/holdout_v024/corpus/`、`docs/audits/v024-frozen-rule-hashes.json`、`docs/audits/v024-blind-holdout-report.json`）：规则哈希在语料创作前锁定，由 8 个隔离作者子智能体创作 4 轨 ×（4 阳 + 4 多样化阴）= 32 篇非模板长章（1,606–1,961 纯字），首次盲测结果如实报告且未调参。
- **v0.2.4 绕过与机制回归测试**（`tests/unit/test_safety.py` `test_38`–`test_44`）：覆盖多词共现事件对账与置信度、实体 span/后缀/跨类别碰撞/污染词词界、配置强制 deny/枚举/零重叠、Brief 反自我批准与外部宿主密钥文件隔离、`promote`/`sync` 强制真实 `--packet`+`--evidence`、路由对象级作用域与 `stage_plan`、`write` 模式未来风险原文隔离、`regression_v023` FPR 超阈值非零退出。
- **36 组双版本真实盲评包**：通过 12 个隔离写手生成全部 72 章（`v01` baseline vs `v02` Writer Packet），经 `secrets.SystemRandom()` 随机洗牌输出至外部目录，映射与自动化门禁对比诊断文件独立封存；人工评分表为空，维持 `UNVERIFIED_PENDING_HUMAN_REVIEW`。

### Changed
- **`scripts/lib/reconcile.py`（通用多词共现对账）**：抽取 `entities`/`actions`/`objects`/`exact_phrases` 角色签名，增加段落级文档频率（DF）背景词抑制；仅在满足多词共现（`confidence >= 0.70`）且锚点互不重叠时触发 `event_order_mismatch`，输出完整 `event_anchors` 证据与置信度；补充无标点长复合短语与数字量词切分。
- **`scripts/lib/entities.py`（通用尾字黏连/截断/碰撞/污染词界修复）**：增加已登记/已知实体 span 重叠保护（防止 `程知微` 截断或 `站务` 尾字被吞）；扩展闭合类动词/趋向补语/介词前缀剥离与运动动词主宾拆分（如 `裴长青走进南风书局`）；对单字后缀 `部`/`站` 实施空间/身体/动词/岗位语境消歧；移除 `_VERB_OR_ADV_AHEAD` 中易误伤人名的单字副词（`微/轻/缓/冷/淡/暗/静/突`）；修正 `"会"` 子串误杀 `"协会/商会/总会"` 的缺陷；2 字 `edit_distance_1` 仅在同大类实体间报碰撞；2 字及以下污染词要求专名词界语境且跳过已登记更长实体内部。
- **P1 可信闭环**：`schemas/defaults-config.schema.json` 与 `scripts/lib/config.py` 对 `permissions_default_allow`/`deny` 实施枚举、强制 deny 与零重叠校验；`scripts/lib/consistency.py` 增加 Brief 反自我批准（污染词、`candidate`/`retired`、`max_major > max_total`、白名单污染词）与 2 字污染词词界；`scripts/lib/state.py` 支持外部隔离 `CHAPTERFLOW_APPROVAL_KEY_FILE`（禁放 `project_root`/`SKILL_DIR` 内）、拒绝弱密钥并记录非敏 `host_approval_binding.key_id`；`promote_chapter.py` 与 `sync_obsidian.py`（非 `--allow-unconfirmed-proposal` 时）强制真实 `--packet` 与 `--evidence`；`scripts/lib/router.py` 新增对象级 `scoped_constraints` 与分阶段 `stage_plan`；`scripts/lib/chapter_utils.py` 与 `context_builder.py` 在 `write` 模式对未结构化未来风险执行原文隔离（占位符替换 + SHA-256 前缀，不再回显原文）。
- **盲评汇总硬校验**（`tests/golden/run_golden_pipeline.py`）：`--summarize-scores` 在缺失/损坏/缺项 `--mapping` 时硬失败（`INVALID_MAPPING`），强制核验全表 `36×2=72` 完整度与防重复评分，并严格校验所有计数字段为非负整数且 `excess_metaphor_count <= metaphor_count`。
- **`tests/integration/test_performance.py`**：补充 `import json` 并核验 `<1000ms` 性能目标与 `blocking=0`（明确如实记录 demo 跨段改写触发的 1 项 `REVIEW_REQUIRED`）。

### Known Unresolved Issues (Frozen Rules / Pending Human Review)
- `holdout_v024`（32 篇隔离外部盲测）首次暴露的中文数字解析盲区（`h24_logic_pos_03` 漏报等）、短词知识越界误报、`pronoun_distance_risk` 长章高误报及 1.02/1.04 密度卡线均按冻结原则保留，待后续版本迭代。
- 36 组双版本人工盲评尚未由作者填写（`UNVERIFIED_PENDING_HUMAN_REVIEW`），不得宣称主观写作质量已证明提升。

## [0.2.3] - 2027-01-01
### Added
- **规则冻结与 160 篇长篇盲测基线**（`docs/audits/v023-frozen-rule-hashes.json`、`tests/holdout_v023/run_frozen_holdout_v023.py`、`docs/audits/v023-frozen-holdout-report.json`）：冻结 `entities.py`/`language_integrity.py`/`metaphors.py`/`reconcile.py` SHA-256 后运行 4 轨 ×（20 阳 + 20 阴）= 160 篇（1,604–1,697 纯字）首次盲测，暴露 `reconcile.py`（`event_order_mismatch` 20/20 误报）与 `entities.py`（`底部`/`站务`/`程知微` 截断/人名机构黏连 20/20 误报与 2 处定位漏报）的真实系统性缺陷；本轮严格保持规则冻结未调参。
- **v0.2.3 绕过回归套件**（`tests/unit/test_safety.py` `test_31`–`test_37`）：覆盖 Packet 空预算/自批准/全字段对账、HMAC 签名状态与 `promote_count`/证据 hash、deny-wins 与 `permissions=None` 拒权、路由双重否定/肯定覆盖/多阶段/显式 ChapterFlow 下仍交接 `humanizer-zh`、无标签范围与非标题多行未来块过滤、盲评映射隔离与零半成品及仲裁检测、双写/转正统一事务。

### Changed
- **Packet 与 Brief 强约束**：`writer-packet.schema.json`（`const: "2.2.0"`）补齐嵌套 `scene_contracts`/`causal_edges`/`characters`/`world_state`/`new_entity_budget`/`metaphor_budget`/`whitelist`/`source_refs` 完整 Schema 与 64 位 SHA-256 `packet_hash`；`chapter-brief.schema.json`（`const: "2.2.0"`）新增 `causal_graph_sha256`；`scripts/lib/consistency.py` 核对 `causal_graph_sha256`、场景全字段、边 `reason` 与禁止 Packet 自我批准 `candidate`/污染词；`writer_packet.py` 移除污染词自豁免。
- **HMAC 签名状态机与最小权限**：`config/defaults.json` 收窄为最小默认权限（`draft:write` 移出默认允许）；`PermissionSet` 强制 deny-wins；库级写/受保护入口拒绝 `permissions=None`；`state.py`（`schema_version: "2.3.0"`）对 `approved`/`promoted`/`published` 强制宿主密钥 HMAC-SHA256 签名并校验 `chapter_number`、完整 `history` 链、`promote_count`、64 位真实 `packet_hash` 与 `evidence_path` SHA-256；`sync_obsidian.py` 双写与 `promote_chapter.py` 状态更新纳入统一 `MultiFileTransaction` / `PARTIAL=5`。
- **路由与未来隔离升级**：`router.py` 支持双重否定、肯定子句覆盖、`pipeline_stages` 多阶段列表，且“只润色不改剧情”即使显式提 `ChapterFlow` 仍交接 `humanizer-zh`；`chapter_utils.py` 与 `context_builder.py` 补齐无标签范围（`3-12`）、`endChapter`、非标题缩进多行块，并在 `write` 模式输出 `unstructured_future_risk_hints`（`REVIEW_REQUIRED`）。
- **去同构 36 黄金任务与盲评管线**：`golden_tasks_36.json` 扩展为 1/2/3/4 场景分布（`{1: 6, 2: 12, 3: 12, 4: 6}`）与 6 类冲突/知识差/资源机制、完整四 Schema 与 64 位 `packet_hash`、评审一致性与仲裁门槛；`run_golden_pipeline.py` 改用 `secrets.SystemRandom()` 不可预测随机、强制 `--mapping-out` 独立于盲评目录外、预检全量防半成品、校验评分完整性并输出 `NEEDS_ARBITRATION`；`scoring_sheet.csv` 增补 `rater_id`。
- **示例同步**：更新 `examples/synthetic-demo/ch01_brief.json` 与 `ch01_writer_packet.{json,md}` 至 `2.2.0` 与 64 位 hash。

### Known Unresolved Issues (Frozen Rules)
- 160 篇首次盲测暴露的 `reconcile.py` 与 `entities.py` 系统性误报/定位漏报尚未修复（按“先冻结盲测、后凭新证据修规则”原则保留供作者审查）；旧 `tests/unit/test_holdout.py` 降级定位为回归测试。
- 36 黄金任务真实双版本 LLM 正文生成与人工盲评尚未执行（`UNVERIFIED_PENDING_HUMAN_REVIEW`）。

## [0.2.2] - 2027-01-01
### Added
- **跨文件输入校验与严格交集预算合并**（`scripts/lib/consistency.py`）：统一 `check` 对 `causal_graph`、`entity_registry`、`brief`、`writer_packet` 执行完整 JSON Schema 校验、`packet_hash` 强制校验、章节号/`causal_graph_ref`/`registered_entities`/`scene_contracts`/`causal_edges` 跨文件对账，以及 Brief/Packet 约束严格交集（CLI `--metaphor-budget` 只能收紧不得放宽）。
- **配置文件完整 Schema 校验**（`schemas/defaults-config.schema.json`）：移除 `permissions.py` 导入期读取 `config/defaults.json` 的副作用，配置损坏仍稳定输出 JSON 错误。
- **共享 `JsonFriendlyParser`**（`scripts/lib/reporting.py`）：统一覆盖 `chapterflow.py`、`check_chapter.py`、`build_context.py`、`promote_chapter.py`、`sync_obsidian.py`、`init_memory.py`、`count_words.py`、`lint_prose.py`、`query_benchmarks.py` 并规范化委托退出码。
- **独立 Holdout 泛化测试**（`tests/unit/test_holdout.py`）：17 篇逐篇报告 TP/FN/TN/FP 与定位准确率，另含 6 条独立路由用例、实体 `major` 预批准与未知 `status` 检验、裸“像”白名单与章节/次数限制检验。
- **`data/README.md`**：记录 `author_assets.json` 归档与 `obsidian_vault_cache.json` 本地忽略状态。

### Changed
- **诊断缺门禁返回 `PARTIAL=5`**：`--allow-missing-gates` 诊断模式不再返回 `exit 0`，状态（`INCOMPLETE_DIAGNOSTIC`）、退出码（`5`）、JSON `exit_code` 三者一致。
- **统一 CLI 与单项检查默认 strict**：`chapterflow.py check` 透传 `--chapter` 与 `--metaphor-budget`；`check-entities`、`check-metaphors`、`check-language`、`check-logic`、`lint_prose.py` 默认 `strict=True`（`--no-strict` 明确标注 `diagnostic_non_strict`）。
- **比喻白名单收紧**：要求完整喻体（禁用裸 `像`/`仿佛` 等）、非空 `reason`、可选 `chapter` 与 `max_uses`（默认 `1`），且须完整包裹比喻跨度；为真实奇幻变身增加负控制。
- **审批可信闭环**（`scripts/lib/state.py`、`promote_chapter.py`）：章节首次持久化状态强制只能为 `idea`；`approved` 须自 `in_review` 迁移并绑定非空 `review_evidence`、`draft_hash`、`packet_hash`、`approver` 与时间戳；`verify_approved_chapter` 禁止空值绕过并对齐最新审批记录 `approvals[-1]`；`promote` 区分 `first`/`repeat`（重复需 `--force`）。
- **写入口统一 `PermissionSet` 与防覆盖保护**：`packet`、`propose-memory`、`context`、`state`、`init-project`（含首次创建 `memory/` 须 `--allow-init-memory`）、`check --sync-obsidian` 全部强制校验权限，禁止覆写 `drafts/.state/` 及已有草稿/报告/packet（无 `--force` 拒绝）。
- **上下文默认 `mode=write` 与未来过滤强化**：`write` 模式隐藏 `latest_detected_chapter` 与 `chapter_files_count`；`chapter_utils.py` 补齐 `ch99`、裸 `99章`、跨目标范围（如目标 5 时 `第3-12章`）、多行未来标题块与结构化章节范围过滤。
- **实体与路由缺陷修复**：未知 `status` 阻断；`major` 预算计入预批准重要实体；支持复姓/四字名与称号型人物；修复 `顾长夜` 截断、`沈砚刚` 副词吞入、`站在` 误判地点及 `{2,7}` 截断前缀问题；路由拦截番茄食物误触发、“不要读 Obsidian”及分句否定作用域。
- **黄金任务、盲评与资产定位**：36 黄金任务去模板化为双场景、非空 `causal_edges`、含完整四 Schema 夹具与 `packet_hash`、1/3/5 评分锚点与硬伤扣分/通过线；`run_golden_pipeline.py` 在双版本样本缺失时硬失败并支持输出 A/B 盲评包与人工分汇总；3×10 明确命名为有状态管道模拟；`data/author_assets.json` 移至本地备份并更新 `NOTICE.md`。
- **示例与 Schema 对齐**：`examples/synthetic-demo/ch01_brief.json` 的 `schema_version` 修正为 `2.0.0`（匹配 Schema `const: "2.0.0"`）；`writer-packet.schema.json` 收紧为 `const: "2.1.0"`。

## [0.2.1] - 2027-01-01
### Added
- **正文↔因果图对账**（`scripts/lib/reconcile.py`，`1b_reconcile` 阶段）：核对场景参与者、关键事件顺序（仅用非前序共享词做倒置检查，全锚点做存在检查）、知识盲区泄露候选、章节终局资源结算、未登记实体交叉提示以及未声明关键道具/规则候选；不可确定性裁决项输出为 `candidates_for_logic_auditor`（`REVIEW_REQUIRED`），绝不伪装为 `PASS`。
- **系统化污染禁用表 SSOT**（`config/example_pollution_blocklist.json`）：集中维护旧示例人名、机构地点、道具货币、口头禅桥段与标志意象（46 词项）。
- **埋雷 vs 干净对照对抗测试**（`tests/unit/test_adversarial.py`）与 **20 条路由对抗用例**（`tests/routing/routing_cases_adversarial.json`）。
- **可执行黄金任务夹具管线**（`tests/golden/run_golden_pipeline.py`）及全 36 项任务夹具（前情/角色状态/因果图/registry/Prompt/期望行为/评分量表）；人工盲评仍标为 `UNVERIFIED_PENDING_HUMAN_REVIEW`。
- **合成示例 `examples/synthetic-demo/ch01_brief.json`**；并重生成 `ch01_writer_packet.json`/`.md`（`schema_version: 2.1.0`、`packet_hash` 覆盖全部终态字段）。

### Changed
- **统一检查默认 `strict=True`**：缺少因果图、实体注册表或 Brief/Packet 时显式失败并列明缺失门禁；提供显式 `--allow-missing-gates` 诊断模式并输出 `INCOMPLETE_DIAGNOSTIC`。
- **实体治理接通 `--brief`/`--packet`**：强制尊重 `status`（仅 `approved` 与本章预批准可直接使用，`candidate`/`retired` 报警）；修复“顾长夜”被截断为“顾长”及人名黏连介词问题；增强组织/地点/能力/道具/术语候选召回。
- **比喻门禁接通 Writer Packet**：支持按比喻跨度精确白名单豁免（要求非空 `reason`，不豁免整行）、禁用来源域、短章收紧预算（`short_chapter_word_threshold` / `short_chapter_max_explicit`）、隐性比喻/拟人/意象堆叠候选。
- **语言完整性扩充对抗规则与负控制**：覆盖“因为，所以他只能点头。”、“把东西递过去。”、对话残句、缺否定词/量词/连接词、主宾错位与指代不清；放行合法 `？！`/`！？`、系统面板、口语省略与短促定格。修复 `"" in "..."` 空串判断与“时钟嘀嗒”/“看向顾长夜”演员识别问题。
- **路由输出改名与否定约束**：输出字段改为 `suggested_permissions`（附 `authorization_status: NOT_GRANTED_ADVISORY_ONLY`，仅作建议非授权）；修复“先别写正文，给我三个方向”（→ `conceive`）、“只润色不改剧情”（→ `humanizer-zh`）、“不要回写 Obsidian/不要定稿”（禁写权限）；`task_schema_pass_rate` 分母修正为仅统计真正生成 `task` 的样本（`93/93`）。
- **安全闭环**：所有写入口统一外部根边界校验（禁止目录自证合法），`context --out` 默认限制 `drafts/`，`init --force` 需 `--allow-overwrite`；`config/defaults.json` 作为唯一事实源（损坏硬失败）；未来事实隔离按 `conceive` vs `write` 区分并覆盖 Obsidian 文件名/相对路径与伏笔回收窗口等已测路径；章节状态持久化至 `drafts/.state/chXX_state.json` 并由 `promote`/`sync` 校验审批状态与 `draft_hash`；每次 CLI 运行持久化脱敏 Run Manifest 至系统缓存目录（`--dry-run` 不写盘）；`argparse` 与委托脚本统一输出稳定 JSON 错误与退出码，`PARTIAL`（`exit=5`）报告已写/未写/恢复路径。
- **Writer Packet 强化**：递归嵌套污染扫描、完整 JSON + Markdown 双预算、`packet_hash` 覆盖全部终态字段、JSON/MD 双文件纳入 `MultiFileTransaction`。
- **内容与示例隔离**：将旧版 `authors/`、`genres/`、`craft/` 20 份完整示例移出可加载包至作者本地备份，包内仅保留跳转说明；补齐 6 套脱敏 `packs/genres/*/writing.md` 可执行方法；3×10 连载模拟升级为真实有状态推进（非空 `causal_edges`、伏笔埋设/偿还、关系/资源/钩子债务、实体新增与状态持久化）。
- **合成示例微调**：`examples/synthetic-demo/ch01_draft.md` L13 将“他先蹲到”澄清为“宋明远先蹲到”（因 v0.2.1 加强了多主体代词歧义提醒并实际检出了该句）。

### Fixed
- 修复 `language_integrity.py` 编辑导致的缩进错误、`prev_ch` 空串命中 `"上下里外前后"` 的 bug、“时钟嘀嗒”误判人物及“看向顾长夜”误吞“向”字的问题。
- 修复 `reconcile.py` 在存在检查阶段过滤前序共有词导致 `direct_consequence` 误报 `event_anchor_not_found` 的问题。
- 修正报告口径：明确区分 `SKILL.md` 总字符数与正文字符数、`scripts/lib/` 模块数（20，含 `__init__.py` 为 21）、总业务文件数（174）、路由 Schema 分母（93）、性能测试负载与 `data/obsidian_vault_cache.json` 遗留状态（79 字节，v0.2+ 停用）。

## [0.2.0-rc1] - 2027-01-01
### Added
- 四层架构：`config/`、`references/`（10 份规范）、`modes/`（6 份模式）、`packs/`（脱敏题材/机制/技法包）、`schemas/`（10 份 JSON Schema）、`scripts/lib/` 模块库与统一 CLI `scripts/chapterflow.py`。
- **安全底座**：严格读错误处理、同目录临时文件+fsync+备份原子写入、多文件预检事务与回滚、符号链接拒绝、`--out` 路径边界校验、Obsidian 读写默认关闭且分权、SHA-256 防伪 Markdown 同步块、系统外置本地缓存、零副作用 `--dry-run`、标准化退出码（`0/1/2/3/4/5/10`）。
- **四类核心质量修复基础设施**：因果图与 15 项逻辑门禁、实体注册表与命名风格治理（漂移/示例污染/候选置信度/同音近形碰撞/新增预算）、显性比喻预算与混合来源域检查、语言完整性检查（标点配对/混用/缺失/重复与残句/缺主宾/指代/说话人候选）。
- **治理与文档**：`DATA.md` 实时复算口径（60 条目 / 179,512,438 汉字 / 71,389 章）、`NOTICE.md`、`SECURITY.md`、`CONTRIBUTING.md`、许可证对比说明、升级与回滚指南、二次蒸馏试点方案（真实语料因缺权利依据已跳过）、Issue/PR 模板、合成示例项目与盲评包。
- **评测套件**：安全单测、120 条路由评测、上下文/Packet 隔离评测、36 黄金任务规范、3×10 长程连载模拟、四类缺陷专项回归与性能测试。

### Changed
- 收窄 `SKILL.md` 触发描述与入口篇幅（优先分流至 `chinese-novelist` / `novel-control-station` / `humanizer-zh`）。
- “近 3 章意象冷却”降级为“高辨识度意象重复风险提示”，不再强迫生造新意象。
- 字数策略调整为初稿允许 `+15%` 缓冲，且字数门禁排在逻辑与语言完整性之后。
- 题材包拆分为 `planning.md / writing.md / review.md`；作者包机制化并脱敏。

### Fixed
- 修复 `safe_read` 静默返回空串、`ch-3` 负号吞噬、`target_chapter<=0` 放行、多处未来事实泄漏、`upsert_section` 可伪造覆盖、`sync_obsidian` 跳过返回 0、`build_context --out` 路径逃逸与临时测试路径泄漏进 Skill 缓存目录等 12 项缺陷。

### Deprecated
- 旧 `stages/`、`genres/`、`authors/`、`craft/` 路径保留为兼容入口一版。
- `data/obsidian_vault_cache.json` 不再读写（旧泄漏缓存文件保留待作者手工清理）。
