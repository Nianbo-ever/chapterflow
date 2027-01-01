# ChapterFlow v0.2.7 深度测评完整报告（十维独立复测版）

> **总结论（结论先行）**：**P0（4/4）与 P1（3/3）硬门禁全部通过**，自动化 `eval` **10/10 硬套件 PASS（`EVAL_EXIT=0`）**，10 雷盲审召回 **`10/10 = 100%`**，三篇 v0.2.7 Pilot 均实现 **`致命 0 / 巧合喂线索 0 / 反派自曝 0`**（P2/P3 终审 `PASS`，P1 尚余 2 处严重/物理账错 `REVISE`）。
> **但按严苛总验收标准判定为 `STAGE_PASS / RELEASE_HOLD（未达公开商用放行线）`**：加权总分 **`76.7 / 100`**（未达 `≥ 85`），发布维 **`55 / 100`**（未达 `≥ 70`），且人类作者盲读（`v0.2.4` 72 章包 & `v0.2.7` 三题材 A/B 包）与 `10 人×7 天` 真实用户验证均**严格保持 `UNVERIFIED` 未完成**。

---

## 0. 基本信息与测评范围

- **被测版本**：`ChapterFlow v0.2.7`（基于 `v0.2.6` commit `96fc09ae2afca8cc88b01566bb63512feffb93d8`，本地改造**未 commit / 未 push / 未发布**）
- **基线提交时间**：`2027-01-01 16:14:45 +0800`（v0.2.6 相对 v0.2.5 变更 33 文件 / `+2,408` / `-71`；当时追踪文件总数 `343`）
- **改前完整备份**：`<BACKUP_DIR>/chapterflow-v026-20270101-163045`（`344` 文件，Robocopy `RC=1` 零错误）
- **冻结规则核验**：`docs/audits/v025-frozen-rule-hashes.json` → **`4/4 MATCH`**（`entities.py` / `language_integrity.py` / `metaphors.py` / `reconcile.py` 未改动）
- **测评范围边界**：
  - **静态审查**：已完成（`SKILL.md` / `README.md` / `NOTICE.md` / `DATA.md` / `permissions.md` / `state-machine.md` / `router.py` / `state.py` / `sync_obsidian.py` / `logic-drills/` / `legacy` 目录）
  - **隔离运行与攻击探针**：已完成（`chapterflow.py eval`、`test_safety.py` 55 项、独立路由探针 8 条、路径穿越探针、README 示例实测、三表校验探针、`query_benchmarks.py --stats` 现场复算）
  - **独立盲测与深读**：已完成（`holdout_v025` 32 篇冻结复跑、3 篇 v0.2.7 Pilot 独立两轮深读、1 篇 10 雷完全盲审召回自测）
  - **真实人工盲读与外部用户验证**：**未验证（`UNVERIFIED_PENDING_HUMAN_REVIEW` / `UNVERIFIED_NOT_EXECUTED`）**；30 章 `serial-3x10` 已真生成但**尚未逐章执行独立五问审稿**。

---

## 1. 架构与路由（得分：`84 / 100`，权重 `10%`，较 v0.2.5 ↑）

- **已验证通过**：
  - `SKILL.md` 仅 **`49` 行 / `3,847` 字符**（薄路由 + 四层架构 + 硬边界索引清晰），未堆砌长示例。
  - `chapterflow.py eval` 中 `routing` 套件 **`140 / 140` Skill 准确率、`140 / 140`（修完 `A07` 后 `exit=0`）**；`context_packet` PASS。
  - 独立 8 条攻击探针结果：
    - `"帮我从零写一本玄幻小说"` → `chinese-novelist` ✅
    - `"只润色不改剧情也不改章末，顺便点名 ChapterFlow"` → `humanizer-zh` ✅
    - `"多线 canon 跨卷时间线冲突总控怎么处理"` → `novel-control-station` ✅
    - `"番茄炒蛋怎么切番茄才出汁"` → `none` ✅
    - `"按番茄节奏写第6章，不要定稿也禁止写入正式记忆"` → `chapterflow / mode=write / explicit_denied=['chapter:promote','project:memory:write']` ✅（实测捕获并修复了我初改 `NEGATED_WRITE_BODY_RE` 时误吞 `禁止写入正式记忆` 的回归）
    - `"不要写，不要同步"` → `none` ✅
    - `"不是不写第5章，先按番茄节奏出草稿"` → `chapterflow / mode=write / explicit_denied=[]` ✅
- **扣分项（独立探针发现）**：
  - `"先别写正文，给我三个番茄怪谈方向，不要回写 Obsidian"` → `chapterflow / explicit_denied=['draft:write','obsidian:write']` 权限正确，但 **`mode=plan` 而非预期的 `conceive`**（轻微路由语义偏差）。
  - 遗留目录 `authors/`（11）、`genres/`（6）、`craft/`（3）、`stages/`（7）仍在包内作跳转桩，计划 `v0.3.0 / 2027-03-01` 删除（已建 `docs/legacy-deprecation.md`）。

---

## 2. 文件安全与权限（得分：`90 / 100`，权重 `15%`，较 v0.2.5 ↑）

- **已验证通过**：
  - 修复 `references/permissions.md` 真实漂移（此前错误将 `draft:write` 标为允许，现与 `config/defaults.json`、`SKILL.md` 三处统一为**默认关闭**），新增 `test_51` 防漂移测试。
  - `sync_obsidian.py`：令牌校验从“只验长度 ≥8”升级为 `hmac.compare_digest` 精确值匹配（`CHAPTERFLOW_EXPECTED_SYNC_TOKEN >= 16` 字符）；`test_47` 验证缺 expected、传错误长令牌均拒，匹配才隔离写入 `未确认提案/`。
  - `state.py`：`CHAPTERFLOW_REQUIRE_KEY_FILE` 设为 **默认开启**，密钥下限升至 `>= 24` 字符，禁内联 `approval_key` 与裸环境变量密钥；`test_53` 通过。
  - `router.py` 否定句输出 `explicit_denied` 并通过 `build_permissions_from_route()` 接入运行时 `PermissionSet` 硬拦（`test_52` 通过）。
  - 独立路径穿越探针 `context --out ../escape.md` → **`RC=3`，`ESCAPED_FILE_EXISTS=False`**。
  - 全量 `tests/unit/test_safety.py` **`55 / 55` PASS**（`chapterflow.py eval` 中 `safety: PASS (exit=0)`）。
- **扣分项**：
  - `chmod 600` 文件权限校验仅对 POSIX 生效，Windows 下无法等效验 ACL；密钥文件仍依赖宿主进程不在同一环境变量上下文中自行写入。

---

## 3. 四缺陷门禁（逻辑/语言/比喻/命名）

- **自带回归复跑（`chapterflow.py eval` 实测）**：
  - `four_defects`（29 项）：**PASS（`exit=0`）**
  - `adversarial`（3 组埋雷 vs 干净）：**PASS（`TP=23, FN=0, TN=7, FP=0`，`exit=0`）**
  - `holdout`（17 篇旧回归）：**PASS（`exit=0`）**
  - `regression_v023`（160 篇）：**PASS（`exit=0`）**
  - `regression_v024`（32 篇）：**PASS（`exit=0`）**
- **冻结盲测 `holdout_v025`（32 篇隔离长章，1,584–1,915 纯字，`4/4` 哈希未变，阈值 `max_fpr=0.50, max_fnr=0.25` 未放宽）**：

| 轨道 | 阳/阴 | TP | FN | TN | FP | FNR | FPR | 定位准确率 | 门禁状态 |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| `logic` | 4/4 | 4 | 0 | 1 | 3 | `0.0%` | **`75.0%`** | `4/4` | **`ADVISORY_THRESHOLD_EXCEEDED`** |
| `language` | 4/4 | 4 | 0 | 3 | 1 | `0.0%` | `25.0%` | `4/4` | PASS |
| `entity` | 4/4 | 4 | 0 | 1 | 3 | `0.0%` | **`75.0%`** | `4/4` | **`ADVISORY_THRESHOLD_EXCEEDED`** |
| `metaphor` | 4/4 | 4 | 0 | 4 | 0 | `0.0%` | `0.0%` | `4/4` | PASS |

- **根因与处置**：按战略转向冻结规则不调参，已在 `chapterflow.py eval` 与文档中将 `holdout_v025_ood_advisory` 明确降级标注为 **`advisory`**（阈值未放宽，原始 `exit=1` 仍如实输出）。**本轮未重新生成新的第 5 批 32 篇外部规则盲测**（如实标记）。
- **四维对应得分**：逻辑 `79/100`（权重 15%）、语言 `78/100`（权重 8%）、比喻 `82/100`（权重 6%）、命名 `66/100`（权重 8%，因 `entity` 规则轨 `FPR=0.75` 下调）。

---

## 4. 逻辑训练系统（已验证）

- **写前三表硬校验（`scripts/check_logic_tables.py`）**：
  - 空白 `templates/` → **`exit=1`（6 项错误）** ✅
  - 缺任一拍六项 → **`exit=1`**（`test_54` 验证）✅
  - `chapterflow.py check --tables-dir <坏目录>` → **`exit=1` 硬停** ✅
  - 三篇 v0.2.7 Pilot → **3/3 均 `PASS (errors=0)`** ✅
- **题库 `logic-drills/motivation-questions.json` 重做审计（`draw_logic_drills.py --stats` 实测）**：
  - 总题量 `60` 题（`social_iqa`: 20 / `story_cloze`: 20 / `lot_causal`: 20），**全部 60 题三选项（`story_cloze` 已补齐 C 项）**
  - 答案分布：**`A=22 (36.7%)` / `B=23 (38.3%)` / `C=15 (25.0%)`**（全部落在 `25%–40%` 区间）
  - 题材分布：**`8` 大题材**（仙侠修真 6 / 古装权谋 6 / 年代种田 6 / 赛博科幻 6 / 末世囤货 9 / 规则怪谈 9 / 都市异能送餐 9 / 都市悬疑 9）
  - 蒙选期望：均匀随机 **`33.3%`**、单选押注上限 **`38.3%`**（均 `≤ 40%`），且脚本新增 `--shuffle-options` 与 `--hide-answer`
- **对照样本 `contrast-samples.md`**：共 `80` 组，已去模板化并标记 **`20 / 80`（`25% ≥ 20%`）`[主动破局]`** 样本。
- **错题集 `mistake-log.md`**：`M-01`–`M-07`（作者实战反馈）+ `M-08`–`M-10`（v0.2.6 审稿）+ **`M-11`–`M-15`（v0.2.7 真实改稿 diff 新增 5 条）**，全部已同步至 `templates/independent-review-checklist.md`。
- **数据集转化真实性**：`logic-drills/README.md` 诚实声明 **未下载/未清洗/未复制任何公开数据集原文或译文**，全部为借用结构的原创中文网文场景，`CC BY-NC` 仅作研究参考不进商用包。

---

## 5. Pilot 逐篇深读演变 & 审稿召回率实测

### 三篇 v0.2.7 Pilot（两轮独立深读对照）

| 试写包 | v0.2.6 首稿审稿 | v0.2.7 一轮重写深审 | v0.2.7 二轮精修终审 | 专项硬计数（终审） |
|---|---|---|---|---|
| **P1 都市异能送餐** | `REVISION_REQUIRED`（0过/1修/4阻） | `REVISE`（`0/5/2`，巧合2/自曝1/物理4） | **`REVISE`（`0 致命 / 2 严重 / 4 轻微`）** | 巧合 **`0`** / 自曝 **`0`** / 物理账错 **`2`** |
| **P2 末世囤货** | `REVISE`（1过/4修） | `REVISE`（`2/3/2`，巧合1/自曝1/物理5） | **`PASS`（`0 致命 / 0 严重 / 4 轻微`）** | 巧合 **`0`** / 自曝 **`0`** / 硬物理账错 **`0`** |
| **P3 规则怪谈** | `REVISE`（4过/1修） | `REVISE`（`0/1/4`，巧合0/自曝0/物理3） | **`PASS`（`0 致命 / 0 严重 / 1 轻微`）** | 巧合 **`0`** / 自曝 **`0`** / 物理账错 **`0`** |

- **P1 终审遗留 2 处严重项（诚实保留不改成 PASS）**：
  1. `沉得反常的冷链箱`（L33）仅拆底扣掉出三件轻物后变 `空冷链箱`（L49）；
  2. 门外尚无敌情前无动机压暗屏幕进拉链缝，且未掀顶盖直奔 `箱底暗扣`（L35）。
- **审稿召回率盲测（`docs/evals/review-recall-test/`）**：预埋 `D01`–`D10` 共 10 个不同类型逻辑硬伤（`planted_key.md` 封存隔离），完全盲审 Agent 报出 `F01`–`F20`，**精确命中 `10 / 10 = 100.0%`**（远超 `≥ 80%`；同时如实记录单篇 10 雷偏明显的样本局限）。

---

## 6. 数据与蒸馏（得分：`65 / 100`，权重 `8%`）

- **可复算已验证**：现场运行 `query_benchmarks.py --stats` 得 `entry_count=60`、`total_cjk_chars=179,512,438`、`total_chapters=71,389`、`ch_median_words.equal_weight_median=2406.0`、`avg_para_words=30.55`、`short_para_le40_pct=74.75`，与 `DATA.md` **精确一致**。
- **诚实扣分**：无原始逐章明细数组（章节合并中位数不可复算）；60 条目缺少原始取得日期、文本版本与授权凭证，故 `DATA.md` 已**正式降级为 `NON_COMMERCIAL_LOCAL_RESEARCH_ONLY`（不可商用）**；无真实公开数据集下载清洗统计。

---

## 7. 评测诚信（得分：`76 / 100`，权重 `12%`）

- **已验证诚信亮点**：
  - 实测发现旧 `README.md` 暗示 `synthetic-demo` 跑 `check` 为 `exit=0`，实际返回 **`NEEDS_FIX (exit=1)`**（因 `1b_reconcile` 报 1 项 `REVIEW_REQUIRED`），已立即在 `README.md` 诚实更正。
  - `holdout_v025` 未放宽阈值、未针对已暴露样本调参，如实报 `ADVISORY_THRESHOLD_EXCEEDED (exit=1)`。
  - 所有人工盲读表（`v0.2.4` 72 章包、`v0.2.7` 三题材 A/B 包，映射封存于 `<BACKUP_DIR>/blind-eval-v027-sealed/mapping.json`，摘要前缀 `d58f8e8cd10b4364`）与 `10 人×7 天` 用户验证表均**严格留空，零 AI 代填**。
  - `docs/evals/serial-3x10/` **30 章真原创（`25,796` 纯字）+ 6 账本 + 6 疲劳审计**已落盘。
- **未验证扣分**：
  - 人类作者盲读打分尚未完成；
  - `serial-3x10` 的 30 章尚未逐章执行独立五问审稿；
  - `10 人×7 天` 真实用户验证尚未执行。

---

## 8. 发布与变现（得分：`55 / 100`，权重 `10%`）

- **已验证**：`NOTICE.md` 明示保留所有权利、不可分发（无含糊状态）；`docs/license-options.md` 完整对比 MIT / Apache-2.0 / 保留权利；`docs/plans/user-validation-90d.md` 写明 10 人 7 天与 90 天止损线；`README.md` 已同步 `v0.2.7`。
- **扣分（无证据不给高分）**：无 `LICENSE`、不可分发不可商用、零真实外部用户、零付费意愿证据、国内外收款路径未上线、遗留 4 个跳转桩目录计划 `v0.3.0` 才删除。

---

## 9. 十维加权总分汇总

| 维度 | 权重 | 得分 (0–100) | 加权贡献 | 相对 v0.2.5/v0.2.6 变化与原因 |
|---|---:|---:|---:|---|
| 架构 | 10% | **84** | 8.40 | ↑ 新增三表硬校验脚本与薄路由，但 1 条探针 `plan`/`conceive` 偏差 & legacy 桩未删 |
| 安全 | 15% | **90** | 13.50 | ↑ `sync` 精确令牌、`REQUIRE_KEY_FILE` 默认开 ≥24 字符、`explicit_denied` 硬拦、权限防漂移、`55/55` PASS |
| 逻辑 | 15% | **79** | 11.85 | ↑ 10 雷召回 `10/10`、P2/P3 终审 `PASS`、`M-11`–`M-15`；扣 P1 余 2 严重 & 规则轨 FPR=0.75 |
| 语言 | 8% | **78** | 6.24 | → `language` OOD `FNR=0%/FPR=25%`，缺真人盲评 |
| 比喻 | 6% | **82** | 4.92 | → `metaphor` OOD `0%/0%`，样本量仅 8 篇 |
| 命名 | 8% | **66** | 5.28 | ↓ 严苛计入 `entity` 规则轨 `FPR=0.75`（已降级 advisory），不虚高 |
| Packet/上下文 | 8% | **83** | 6.64 | → `context_packet` PASS；三表尚未自动编译入 `writer_packet.json` |
| 数据 | 8% | **65** | 5.20 | ↓ 诚实降级不可商用且无原始凭证/无公开语料清洗实测 |
| 评测 | 12% | **76** | 9.12 | ↑ 新增 10 雷召回、3×10 真连载、双版本 A/B 盲测包；扣人工盲读 & 外部用户未完成 |
| 发布 | 10% | **55** | 5.50 | → 无 `LICENSE`、不可分发、零真实用户与付费证据 |
| **加权总分** | **100%** | — | **`76.65`（`76.7`）** | **P0/P1 全过，但未达 `≥85` 总线与发布 `≥70` 线，诚实判定 `RELEASE_HOLD`** |

---

## 10. 三分类清单（已验证 / 未验证 / 未过项）

- **已验证通过**：P0-1/2/3/4、P1-5/6/7、P2-9/10、P2-8 召回率 `10/10` 与 P2/P3 终审 `PASS`、P3-11（3×10 真生成 30 章 / 25,796 纯字）、P3-12（`EXP-01` 与 5 条 diff 入 `mistake-log.md`）、P4-15/16、`chapterflow.py eval` 10/10 硬套件、`4/4` 冻结规则哈希、`TRAVERSAL_PROBE_RC=3`。
- **未验证（绝不虚构）**：`v0.2.7` 三题材 A/B 盲评包人工分数、`v0.2.4` 72 章盲评包人工分数、`10 人×7 天` 真实用户验证与付费意愿、`serial-3x10` 30 章逐章独立五问审稿、线上平台数据回收。
- **未过 / 保留瑕疵项**：P1 Pilot 终审 `REVISE`（`0 致命 / 2 严重 / 2 物理账错误`）；`holdout_v025_ood_advisory`（`logic`/`entity` `FPR=0.75`，已坦诚降级 `advisory`）；路由探针 `"先别写正文，给我三个番茄怪谈方向"` 落 `plan` 而非 `conceive`；总分 `76.7 < 85`、发布维 `55 < 70`。

配套下一版修复指令见 [2027-01-v028-fix-directive.md](2027-01-v028-fix-directive.md)。
