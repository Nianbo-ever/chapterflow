# Changelog

## [0.6.8] - 2027-01-02 — 模块化重构、核心瘦身、创新/卷纲按需模块、角色卡入状态账与删旧抵新
- **核心层瘦身（≤1,500 字硬上限）**：`scripts/assemble_pack.py` 将新空间首章规程注入由 2,316 字压减为 ≤950 字高密度物理摘录，包头显式标注 `规程字数：X/1500 字` 并设硬裁剪上限；11 个核心规程文件总字数经删旧抵新净降（严格低于 v0.6.7 基线 24,845 字）。
- **按需模块拆出**：新建 `modules/innovation.md`（每 5 章触发：声明调用 `adhd`/`brainstorming` 机制或等价手工剪掉前 3 默认骨架产 3 远方向 + 三需求/创新五维收敛 + 作者共创停点）与 `modules/volume-outline.md`（每卷约 10 章触发：阶段目标/爽点阶梯/伏笔台账，动态细纲受约束不锁死）；`merge_memory.py` 新增 `skeleton_fp` 骨架指纹登记与近 10 章重复打回（`SKELETON_REPEAT`）。
- **角色卡入状态账（数据非规程）**：`story_state.json` 新增 `character_profiles`（欲望/恐惧/底线/决策启发式/表达DNA/内在矛盾），自动投影 `ledger/character-profiles.md` 并注入执笔包；`modes/review.md` 新增写后 POV 启发式检查与对手每 5 章 ≥1 处非功能戏核查。
- **删旧抵新与接缝检测**：删减合并 `craft/write-positive.md`、`modes/conceive.md`、`modes/review.md` 中 4 处失效/重复规程；`scripts/lint_prose.py` 新增近邻段动作复读接缝检测 `ACTION_SEAM_REPEAT` 与多章 `check_skeleton_duplication`；全量 **31/31 回归测试通过**（386 文件）。

## [0.6.7] - 2027-01-02 — 文笔层 D1/D6、文武节奏、时间锚与新空间物理、对手收益核查与评测口径冻结
- **文笔层 D1/D6**：`templates/scene-card.md` 新增「贯穿意象（氛围+冲突发动机）」；`distill/anchors/anchors.json` 补齐 5 条原创「意境」范文锚点（总 35 条）；`scripts/lint_prose.py` 新增 `LOW_DISTINCT_2`（`< 0.72` 软警告）；`scripts/assemble_pack.py` 适配注入 `blader/humanizer`（MIT 署名，许可全文存 `licenses/MIT-humanizer.txt`）去 AI 味规程。
- **文武节奏**：`scripts/merge_memory.py` `chapter_history` 与 `check-rotation` 新增 `文/武` 标签，校验 `WEN_STREAK`（文戏连续 ≤2 章）与 `SUPPRESS_NEEDS_ACTION`（压制型至少一半靠武戏实现）。
- **执行质量**：`story_state.json` 新增 `time_anchor`（日期/时段/距事件天数）并投影 `ledger/time-anchor.md`；`assemble_pack.py` 检测新空间首章自动全量注入 `physics-cheatsheet.md`；`merge_memory.py apply` 自动对账缺少正文依据句的增减项（`MISSING_EVIDENCE_QUOTE`）。
- **对手可信度**：`modes/review.md` 与 `templates/scene-card.md` 新增「对手收益核查（无理由配合打回）」与「对手简版信息账与误判（他以为的 vs 实际的 + 信息来源）」。
- **评测口径冻结与 GEPA 接口**：`eval/README.md` 冻结八维整数制、硬伤确凿/疑点分报与固定评测集；新增 `scripts/gepa_evaluator.py` 预留 `optimize_anything` 评估器接口与均值/标准差统计；全量 **30/30 回归测试通过**（384 文件）。

## [0.6.6] - 2027-01-02 — 连载上限升级（压制双要件、地图扩张、清点节制、误判去套路与巧合拦截）
- **压制级释放双要件落地**：`templates/scene-card.md`、`modes/review.md` 与 `eval/README.md` 确立压制型操作定义（对手当场吃瘪[公开失面/损失筹码/被迫让步] **且** 主角地位可见上升，缺一降级），场景卡必填三格（谁吃瘪/损失什么/主角地位差），行动级批评前置审查，审稿按定义独立复核、写手自评不算数。
- **地图扩张规程（空间层）**：`scripts/merge_memory.py` 扩展 `location_zone` 与 `activity_radius`，`check-rotation` 校验「每 5 章至少 1 个新空间（楼外/地下/邻栋/街道）且带新势力或新规则；连续 3 章同一空间触发 `SAME_LOCATION_STREAK` 并标软伤」。
- **清点节制**：改写 `craft/write-positive.md` 第 11 条与 `scripts/assemble_pack.py` 投影提示（全量账仅供写手核对，正文只写变化量与见底警告）；`scripts/lint_prose.py` 新增 `INVENTORY_DUMP` 检测单段连续 ≥4 个物资数字。
- **误判去套路**：改写 `craft/write-positive.md` 第 14 条与场景卡为概率制（每 3 章 1–2 次）+ 四类轮换（信息误判/时机误判/人心误判/代价低估，同类型连续 ≤1 次，无误判章用代价或对手强招撑张力）；`check-rotation` 新增 `MISJUDGMENT_REPEAT` 与 `MISJUDGMENT_OVERUSE` 统计校验。
- **巧合拦截**：`modes/review.md` 行动级批评新增第 5 条巧合核查（逐转折追问删掉巧合是否仍成立，不成立改为主角主动造条件或对手最优行动副作用）；全量 **29/29 回归测试通过**。

## [0.6.5] - 2027-01-02 — 连载工程升级（状态四层扩容、动态轮换、行动级批评、即时上下文与释放分级）
- **叙事状态追踪扩容（NstAgent）**：`scripts/merge_memory.py` 的 `story_state.json` 扩容 `props`（道具账：位置/持有者）、`spatial`（空间账：家具/门窗/陷阱）、`protagonist_hypotheses`（主角推测+证实状态，未证实严禁写成事实）与 `chapter_history`，自动投影 `ledger/props.md`、`spatial.md`、`hypotheses.md`、`chapter-history.md`；`gate_check.py` 新增 `--require-prev-state` 强制上一章状态入账才可写下章；`collect_context.py` 新增 `--search` 安全检索旧章原文细节。
- **动态细纲与场景轮换（DOME）**：`modes/conceive.md` 改为基于当前状态只展开下一章细纲；落地五类场景轮换（隔门/外出/群像/行动/交易，同类连续 ≤2 章、交易章禁纯砍价），`merge_memory.py check-rotation` 自动校验连续违规。
- **行动级批评（MAGNET 审稿前移）**：`modes/review.md` 新增场景卡前置「行动级批评」审查对手行动清单并输出问题清单，`gate_check.py` 支持 `action-critique-pass` / `action-critique-revise` 门控。
- **上下文工程（Anthropic JIT）**：`scripts/assemble_pack.py` 按场景类型即时精选注入相关物理速查片段 + 跨题材段均带 + 感官锚点配额 + 对手三问，包头标注注入清单与估算 token 数；`scripts/lint_prose.py` 新增跨题材默认段均带检测（防 29–30 碎段）与 `DOOR_GAP_PHYSICS` 门缝递物尺寸检测。
- **释放当量分级**：`templates/scene-card.md`、`modes/review.md`、`eval/README.md` 与 `check-rotation` 落地三级释放（止损型/获利型/压制型，每 3 章 ≥1 压制型、止损连续 ≤2 章，名不副实降级记录）；全量 **28/28 回归测试通过**。

## [0.6.4] - 2027-01-02 — 对手智商下限、主角合理误判、物理速查表与六层评测协议
- **对手智力下限与泄漏动机**：`craft/write-positive.md` 与 `craft/logic-principles.md` 明确对手信息泄漏四类合法动机（试探/威胁/内讧失控/放饵）及窃听碎片+允许误推操作法；`templates/scene-card.md` 新增「对手三问登记表（知道/想要/最优打法）」，`modes/review.md` 升级逐对手核查。
- **主角失误配额与信息限流**：`craft/write-positive.md` 新增第 14 条「每章 ≥1 次合理误判或可见代价（防零失误剧本感）」与第 15 条「新人物/势力/算计每章 ≤3 个、间隔 ≥400 字、每点后留一拍消化」；同步更新 `cards/concept-budget.md` 与 `templates/scene-card.md`。
- **技能来源登记与物理速查表**：新建 `craft/physics-cheatsheet.md`（门锁等级/钉子/绳索/燃料消耗 + 陷阱机关承重/角度/材料/触发四维对数）；场景卡增技能来源登记，审稿强制核查。
- **群像分带 Lint 与双人戏平衡**：`cards/ensemble-cast.md` 补群像段均 35–50 与动作段合并碎段法，`scripts/lint_prose.py` 新增 `--scene-type ensemble` 分带警告；`cards/dialogue-voice.md` 增双人戏第三方在场感与对话目标中途翻转。
- **六层评测协议与 `metrics.py` 口径统一**：`eval/README.md` 对齐 EACL 2026 WebNovelBench 八维定义与权重，删商业感觉分改「爽点三拍核查 + 钩子核查 + Pairwise 位置交换」；新建 `eval/reader-personas.md` 五人格真实反应层；`scripts/metrics.py` 新增 `--describe-spec` 三大口径声明与回归测试。
- **收尾与验证**：版本号升 `v0.6.4`，全量 **27/27 回归测试通过**（382 文件、`SKILL.md` 26 行 / 1,843 字符）。

## [0.6.3] - 2027-01-02 — 修辞锚点、四项硬伤专项核查、当章兑现、对话去重与四层评测工具化
- **任务一·修辞锚点**：`craft/write-positive.md` 新增第 12 条「感官锚点与场景内比喻」；`distill/anchors/anchors.json` 扩充 5 条原创修辞类锚点（`ANC-R1..R5`，总计 30 条）；`scripts/lint_prose.py` 新增可扩展套话比喻词表检测 `CLICHE_METAPHOR`（软警告）。
- **任务二·硬伤专项核查**：`modes/review.md` 新增物理/身份时间线/信息一致/技能迁移四项专项核查清单与固定输出格式，要求 0 硬伤亦须显式声明四项已查。
- **任务三·当章兑现**：`craft/write-positive.md` 新增第 13 条「当章可见兑现（60%–85% 位置，与章末钩子分别设计）」；`templates/scene-card.md` 升级「当章兑现点」为必填字段；`modes/review.md` 增加未落地软伤门禁。
- **任务四·对话去重**：`cards/dialogue-voice.md` 增补单一指控不复读与三人以上群像身份标记台词规程；`scripts/lint_prose.py` 新增对话行 4-gram 重叠检测 `DIALOGUE_4GRAM_REPEAT`（带段落定位）。
- **任务五·四层评测协议与 `scripts/metrics.py`**：新增零依赖 `scripts/metrics.py`（单文件字数/段均/对话占比/Distinct-2/Distinct-3/4-gram 重复率 + 多文件两两重叠率），接入 `chapterflow.py review metrics`；`eval/README.md` 文档化四层评测协议（WebNovelBench 八维权重 + 商业三项 / `metrics.py` / Pairwise 位置交换 / 硬伤底线）并扩展记录表列。
- **任务六·分叉组合抽样与池扩容**：`templates/branch-constraints.json` 四类各扩至 10 条（共 40 条）并内置 8 组互斥规则；`scripts/branch_constraint.py` 支持 `--combo`（人物+策略+结尾）自动互斥重抽与全部 ID/种子记录。
- **收尾与验证**：版本号升 `v0.6.3`，三约束重写三稿（`eval_runs/round4_v063/`）全过 `LINT:PASS`、`Distinct-2` 升至 `0.873/0.890/0.900`，全量 **26/26 回归测试通过**（380 文件）。

## [0.6.2] - 2027-01-02 — 多样性分叉与防电报体质感校准
- **任务一·场景卡分叉约束池**：新增 `templates/branch-constraints.json`（人物/主角策略/局势/结尾四类 × 6 条 = 24 条）与 `scripts/branch_constraint.py`（支持 `--seed` 复现、`--exclude` 防重、`--inject-scene-card`）；更新 `templates/scene-card.md` 与 `modes/conceive.md`，明确同场景连写多稿必换约束。
- **任务二·加权随机检索与反套路清单**：`scripts/pattern_index.py` 与 `scripts/assemble_pack.py` 改为置信度加权不放回随机抽样（同场景 5 次实测产出 5 种不同模式卡组合，`--seed` 固定 100% 复现，包头标注抽中卡与权重，支持 `drawn_count` 追踪与 `audit-unused` 审查）；新增 `distill/ANTI_CLICHE.md` 规程并接入 `modes/review.md` 撞车核查。
- **任务三·段均带放宽与资源账数字具体化**：`packs/platform-tomato.md` 段均带放宽至 **35–55 字**（起点 50–95 / 晋江 40–75），同步更新 `scripts/lint_prose.py` 阈值；`assemble_pack.py` 强化资源账具体数字投影提示，`craft/write-positive.md` 增补第 11 条数字具体化操作法（带正反例）。
- **任务四·盲读裁判包就绪**：`scripts/eval_run.py` 客观表补全「对话占比」列并新增 `diversity` 子命令；产出 54 份 v0.6.2 A/B/C 盲包 + 6 份多样性分叉盲包（`eval_runs/round3_v062/`），更新 `eval/README.md`，主观分留空 `TBD` 待作者盲读。
- **任务五·收尾与实测口径对齐**：版本号升 `v0.6.2`，全量 **25/25 回归测试通过**（379 文件、`SKILL.md` 26 行 / 1,843 字符）。

## [0.6.1] - 2027-01-02 — 文本质量专项升级（操作级改造、32 张六定位模式卡、25 段锚段库与平台节奏精调）
- **任务一·A/B/C 54 稿基线盲包**：升级 `scripts/eval_run.py` 支持多场景文件 + `--repeats` + 四项客观指标列（纯字数/段均字数/Lint/指纹偏差），产出 54 份基线盲化执笔包。
- **任务二·描述颗粒度操作化**：全面改写 `craft/write-positive.md`、`modes/write.md` 与 13 张 `cards/`，全部落地数字带、交锋轮次、四步拆解与可检验判据；`scripts/lint_prose.py` 新增 `--platform` 段均字数带与对话占比带软警告检测。
- **任务三·模式卡库扩容与多样性去重**：扩大 60 本书蒸馏范围至 4,066 训练章 + 959 留出章，`scripts/distill_aggregate.py` 新增同定位 Jaccard 相似度去重；产出 **32 张 `active` 模式卡**（六定位全覆盖：入局 6 / 推进 4 / 兑现 6 / 喘息 6 / 反转 5 / 高潮 5），留出命中率 **`92.19%` vs 随机基线 `65.71%`**，新增+推翻增量占比 **56.2%**。
- **任务四·锚段库装弹**：新建 `distill/anchors/anchors.json`（开场/博弈/兑现/喘息/章末五类 × 5 段 = 25 段原创带完整四标签锚段），`scripts/assemble_pack.py` 联动八维指纹主导色调 + 场景定位 + MMR 自动选 1–2 段注入并在包头标注来源与功能标签。
- **任务五·平台节奏参数精调**：`platform-tomato.md`、`platform-qidian.md`、`platform-jjwxc.md` 全部操作化为经蒸馏校准的数字参数带，与 `lint_prose.py --platform` 联动。
- **任务六·口径诚实对齐**：修正 `.gitignore`（`books/` → `/books/`），将 60 本书纯抽象蒸馏档案 `distill/books/` 纳入 Git 追踪，README 实测 **376 文件**与 `test_13` 全绿一致。
- **任务七·复测 54 盲包就绪**：生成新一轮 54 份盲化执笔包（`eval_runs/round2_v061/`）并更新 `eval/README.md`，全量 **24/24 回归测试通过**。

## [0.6.0] - 2027-01-02 — 60 本书全量实测蒸馏、增量筛与三重验证、内容加厚与统一 CLI

### 七大任务完整升级
- **任务一·60 本书全量蒸馏与工程引擎升级（1.1–1.10）**：
  - 本机完成 60 本网文全量蒸馏（2,591 章训练集[开篇 30 章 + 中段完整大高潮] + 857 章最后 20% 留出验证集），零原文句子、零角色专名入库；
  - 新增 `distill/PRIOR_CHECK.md`（先验清单与三类产物增量筛）、升级 `distill/EXTRACT_PROTOCOL.md` 为五路并行抽取视角；
  - `scripts/distill_aggregate.py` 升级为三重验证成卡（证据 / 预测力 / 非显而易见）、跨书合并与冲突保留、高频未成卡遗漏扫描；
  - `scripts/distill_validate.py` 新增模式卡生命周期状态机（推翻率 ≥50% 或留出不达标降级 `observe`，观察项连续两轮达标升回 `active`）；实测 60 本书留出命中率 **`71.72%` vs 随机基线 `50.79%`**（11 张 `active` 卡留存检索池，增量分布：新增 4 / 加深 7 / 推翻 3）；
  - `scripts/style_fingerprint.py` 升级为文风八维分布指纹（新增情感色调词典法、意象词类、人物称谓习惯、句式复杂度、段落节奏曲线与 A 类题材基线增量筛）。
- **任务二·蒸馏产物接入写作与盲测链路**：实测 `assemble_pack.py` 命中真实蒸馏模式卡（3,336 字 ≤ 6,000）与 `eval_run.py` 生成 9 份 A/B/C 盲化执笔包，留出验证真实数值写入 `eval/README.md`。
- **任务三·内容厚度补强**：`packs/` 新增 6 份题材包（都市脑洞、玄幻升级、现言甜宠、古言宅斗、年代文、游戏竞技，全 15 份均 ≥900 字并吸收蒸馏抽象机制）；`cards/` 新增 4 张能力卡（打斗场面、感情戏推进、群像调度、日常温馨）并将原 9 张全部加厚至 ≥1,000 字、≥2 对正反例（13 张最低 1,039 字）。
- **任务四·去 AI 味规则扩充**：`scripts/lint_prose.py` 新增 7 类结构招式软警告（排比三连、形容词堆砌、心理直述、环境套话、对话标签冗余、感叹号滥用、总结式收尾，累计 10 类结构招式），改写示范写入 `craft/prose-taste.md`，3 份 `eval/scenarios/` 零误报。
- **任务五·market 层真实数据化**：`market/rank-snapshot.md` 增加数据来源与抓取日期及每周手动更新规程；基于 60 本书蒸馏元数据在 `market/trends/` 生成 7 份真实题材趋势卡。
- **任务六·自动化最后一公里**：新增统一 CLI `scripts/chapterflow.py`（`write`/`review`/`distill`/`eval`/`gate`/`state`）、`docs/agents/` 三角色标准子代理规程（含单代理手动降级步骤）、`merge_memory.py propose` 半自动候选变更提取与 `apply --confirm` 模式卡生命周期联动。
- **任务七·文档、许可与开源准备**：新增 `LICENSE.candidate`（MIT 全文待作者确认启用）、`licenses/` 存入仓颉与女娲 MIT 原文、`docs/REFERENCES.md` 扩展至全部 12 个参考来源；重写 `README.md` 首屏单点卖点；全量测试 **24/24 通过**（352 文件、`SKILL.md` 26 行 / 1,843 字符）。

## [0.5.0] - 2027-01-02 — 完整蒸馏管线、结构化单一事实源、自动组装包、硬门控与 A/B/C 盲测
- 确立单一事实源 `story_state.json` 与投影台账、蒸馏脚本栈、`assemble_pack.py`、`feedback_loop.py`、`gate_check.py`、`eval_run.py` 与 3 份平台包（19/19 测试通过）。

## [0.4.0] - 2027-01-02 — 商业闭环、正向执笔包、样本蒸馏与全量脚本修复
- 确立点开率 × 完读率 × 追读率商业责任制，升级正向执笔包、9 张能力卡、6 份五段深度题材卡与 5 个核心脚本（13/13 测试通过）。
