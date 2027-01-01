# ChapterFlow v0.2.5 最终交付 Walkthrough

- **交付日期**：2027-01-01
- **主目录**：`<SKILL_DIR>`
- **当前状态**：`v0.2.5` — **停在本地待作者审查状态**（未 commit、未 push、未上传发布、未创建 `LICENSE`；4 个规则模块自 `holdout_v025` 创作前全程保持 SHA-256 冻结未调参）

> **诚实性声明**：
> 1. **12 套件 `chapterflow.py eval --include-perf --json` 如实返回 `FAIL`（`exit=1`）**：11/12 套件通过，仅全新外部盲测 `holdout_v025_ood` 因 `logic` 与 `entity` `FPR=0.75 > 0.50` 诚实触发门禁阻断，**未放宽阈值、未偷修冻结规则**。
> 2. **72 章人工盲评未由 AI 代填**：AI 不能冒充人类评分者伪造人工打分。盲评包 72 篇文件、`scoring_sheet.csv` 与外部独立 `mapping` 已通过 SHA-256 完整性校验（`PACK_VERIFIED_PENDING_HUMAN_SCORES`），且校验器现已硬拒 `ai_`/`bot_`/`llm_`/`agent_` 前缀评分者冒充人工（`REJECTED_NON_HUMAN_RATER`）。

---

## 1. 全新外部隔离 32 篇首次盲测（`holdout_v025`，规则冻结未调参）

- **运行器 / 报告 / 冻结哈希**：[run_holdout_v025.py](../../tests/holdout_v025/run_holdout_v025.py) · [v025-blind-holdout-report.json](../audits/v025-blind-holdout-report.json) · [v025-frozen-rule-hashes.json](../audits/v025-frozen-rule-hashes.json)
- **语料规模**：8 个隔离作者子智能体创作，4 轨 ×（4 阳 + 4 阴）= **32 篇**（1,584–1,915 纯汉字，未读 `scripts/`/`tests/`/`config/`/`docs/`）
- **门禁阈值**：`--max-fpr 0.50 --max-fnr 0.25` → **退出码 `1`（FAIL）**

| 轨道 | 篇数 | TP | FN | TN | FP | FNR | FPR | 定位准确率 | 阴性误报候选数 | 阴性非阻断代词建议 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **logic** (`reconcile.py`) | 8 | 4 | 0 | 1 | **3** | `0.0%` | **`75.0%`** | `4/4` | `3` | `0` |
| **language** (`language_integrity.py`) | 8 | 4 | 0 | 3 | 1 | `0.0%` | `25.0%` | `4/4` | `1` | `0` |
| **entity** (`entities.py`) | 8 | 4 | 0 | 1 | **3** | `0.0%` | **`75.0%`** | `4/4` | `5` | `0` |
| **metaphor** (`metaphors.py`) | 8 | 4 | 0 | **4** | **0** | **`0.0%`** | **`0.0%`** | **`4/4`** | **`0`** | `0` |

### 冻结状态下暴露的全部 7 篇阴性误报根因（留待 v0.2.6）
- `entity`（3 篇）：`h25_entity_neg_01`（`结果听见下面院`/`楼下院` — 单字后缀 `院` 咬入 `院子`）、`h25_entity_neg_02`（`反手一把扣住司`/`别让那两个司` — 单字后缀 `司` 咬入 `司机`）、`h25_entity_neg_04`（`楼下大厅`）。
- `language`（1 篇）：`h25_lang_neg_01`（拟声词 `'咔哒咔哒'` 触发 `repeated_word_candidate`）。
- `logic`（3 篇，**0 知识越界误报、0 资源误报**）：`h25_logic_neg_01`/`02`（`event_anchor_not_found`）、`h25_logic_neg_03`（`event_order_mismatch`）。

> **透明注**：首次执行 `run_holdout_v025.py` 前仅将 `h25_entity_pos_01..04.meta.json` 中作者使用的 `polarity: "positive"` 字段兼容映射为 `label: "pos"`（仅改测试驱动，未改 4 个冻结规则模块）。

---

## 2. 回归集结果（已暴露样本，不计作独立盲测）

| 套件 | 篇数 | 阈值 | 状态 | 摘要 |
|---|---:|---|---|---|
| `regression_v023` | 160 | `FPR<=0.10, FNR<=0.05` | **PASS (`exit=0`)** | 四轨全 `0%/0%`、`loc=80/80` |
| `regression_v024`（旧 `holdout_v024`） | 32 | `FPR<=0.50, FNR<=0.05` | **PASS (`exit=0`)** | 四轨全 `FNR=0.0%`、`loc=16/16`；logic `FPR=50%` (0 阻断)、lang/ent/met `FPR=25%`（`neg_advisory=5`） |

---

## 3. P0/P1 升级要点

- **P0 规则升级**：中文数字解析（`十`/`九`/`十四`/`十五`/`两` 等 + 终局 4 段显式结算校验 + 核心尾词回退）、知识越界多词共现（排除 `knows`/重叠子串）、代词风险降级为非阻断建议（`advisory_candidates`，`blocking_in_strict=False`）、比喻预算按章长平滑（1,500–2,499 字允许 2 处，不再因 `1.04/k` 断崖误报）。
- **P1 安全加固**：
  1. `deny` 直接进入 `PermissionSet.denied`（`PermissionSet.default().denied` 覆盖全部 6 项敏感默认拒绝域，显式 `explicit_denied` 与 `external:publish` 绝对胜出）；
  2. `state.py` 新增 `CHAPTERFLOW_REQUIRE_KEY_FILE=1` 强制外部密钥文件隔离（拒内联/env 密钥，拒符号链接与项目内/Skill 内路径，POSIX 检查 `chmod 600`）；
  3. `sync_obsidian.py` 对 `--allow-unconfirmed-proposal` 强制 `--unconfirmed-reason` 与 `CHAPTERFLOW_UNCONFIRMED_SYNC_TOKEN` 宿主门控，并隔离写入 `ChapterFlow自动资产/未确认提案/`；
  4. `consistency.py` 新增 `aliases` 反自我批准（防通过 `aliases` 偷渡污染词、`forbidden_variants`、`candidate`/`retired` 实体）；
  5. `context_builder.py` 将未结构化未来风险原文隔离扩展至全来源（`setting`、`ledger` 状态/伏笔/冷却、`summaries` 标题/正文/钩子、`prev_anchor`、`obsidian` 笔记、`webnovel_assistant`）。

---

## 4. 72 章盲评包核验与自动化 12 套件总评

- **72 章盲评包核验**（`run_golden_pipeline.py --verify-pack`）：
  - `status`: **`PACK_VERIFIED_PENDING_HUMAN_SCORES`**（`exit=1`）
  - `present_blind_files`: `72/72`、`missing_files`: `[]`
  - `mapping_stored_outside_pack`: `true`（`mapping_sha256_prefix=fdf4810d507ea8ce`）
  - `blind_pack_digest_sha256`: `87fd2260d1c4f1d68dda7d3d0a5d8a239bd0590eff0ddfe9b6ea4816c737ab74`
  - `score_summary`: `UNVERIFIED_PENDING_HUMAN_REVIEW`（`filled_rows=0`）
- **12 套件 `chapterflow.py eval --include-perf --json`**（**`EVAL_EXIT=1`**）：
  - PASS（11）：`safety`（**50/50 OK**）、`four_defects`、`adversarial`、`holdout`、`regression_v023`、`regression_v024`、`routing`、`context_packet`、`serial_sim_3x10`、`golden_pipeline`、`performance`
  - FAIL（1，如实阻断）：`holdout_v025_ood`（`exit=1`）

---

## 5. 备份与回滚

- **v0.2.4 修改前完整备份**（249 业务文件，SHA-256 0 失配）：`<BACKUP_DIR>/chapterflow-v024-20270101-145047`
- **v0.2.5 最终检查点清单**：`<BACKUP_DIR>/checkpoints/cp-11-v025-final-manifest.json`
- **回滚至 v0.2.4（PowerShell）**：
```powershell
Rename-Item '<SKILL_DIR>' '<BACKUP_DIR>/chapterflow-v025-rolledback'
Copy-Item '<BACKUP_DIR>/chapterflow-v024-20270101-145047' '<SKILL_DIR>' -Recurse
```
