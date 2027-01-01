# ChapterFlow v0.2.5 改造进度追踪

- **主目录**：`<SKILL_DIR>`
- **v0.2.4 完整备份**：`<BACKUP_DIR>/chapterflow-v024-20270101-145047`（249 业务文件 / SHA-256 0 失配）
- **v0.2.5 规则冻结清单**：`docs/audits/v025-frozen-rule-hashes.json`（在 `holdout_v025` 语料创作前锁定，4/4 SHA-256 未变）
- **回归集**：
  - `tests/regression_v023/run_regression_v023.py`（160 篇）：PASS（四轨 `0%/0%`）
  - `tests/regression_v024/run_regression_v024.py`（32 篇，旧 `holdout_v024` 降级改称）：PASS（`FNR=0.0%`、`loc=16/16`）→ `docs/audits/v025-regression-v024-report.json`
- **全新隔离外部 32 篇首次盲测**：`tests/holdout_v025/run_holdout_v025.py` → `docs/audits/v025-blind-holdout-report.json`（规则冻结未调参，**门禁诚实返回 `FAIL` / `exit=1`**）
- **72 章盲评包核验**：`PACK_VERIFIED_PENDING_HUMAN_SCORES`（`blind_pack_digest_sha256=87fd2260d1c4f1d68dda7d3d0a5d8a239bd0590eff0ddfe9b6ea4816c737ab74`，`mapping_sha256_prefix=fdf4810d507ea8ce`，`filled_rows=0`）
- **v0.2.5 最终检查点清单**：`<BACKUP_DIR>/checkpoints/cp-11-v025-final-manifest.json`
- **当前状态**：`v0.2.5` **停在本地待作者审查状态**（未 commit、未 push、未上传发布、未创建 `LICENSE`）

## 里程碑总览

| 阶段 | 状态 | 核心交付与真实结果 |
|---|---|---|
| **P0 · 规则升级** | **已完成（已冻结）** | 中文数字解析（阿拉伯/中文数量词+终局 4 段结算比对）、知识越界多词共现（排除 `knows` 与重叠子串）、代词风险降级为非阻断建议（`advisory_candidates`）、比喻预算按章长平滑（消除 1,929 字 1.04/k 断崖） |
| **P0 · 回归与 OOD 纳入 `eval`** | **已完成** | `holdout_v024` 改称 `regression_v024`（PASS, `REG24_EXIT=0`）；`holdout_v025_ood` 纳入 `eval` 且超阈值返回非零（`EVAL_EXIT=1`） |
| **P0 · `holdout_v025` 首次盲测（未调参）** | **如实 FAIL（exit 1）** | 4 轨×(4阳+4阴)=32 篇（1,584–1,915 纯字）：`metaphor` 0%/0% (`loc 4/4`)；`language` `FNR=0%/FPR=25%` (`loc 4/4`)；`logic` `FNR=0%/FPR=75%` (`loc 4/4`, 0 知识/资源误报)；`entity` `FNR=0%/FPR=75%` (`loc 4/4`) |
| **P0 · 72 章盲评包核验** | **包已校验，人工分待填** | `--verify-pack` 校验 72 篇文件、`scoring_sheet.csv` 与外部 `mapping` 均完整合法；拒绝 AI/bot/LLM `rater_id` 冒充人工评分；**人类作者未填写评分前保持 `UNVERIFIED_PENDING_HUMAN_REVIEW`** |
| **P1 · 安全与可信闭环** | **已完成** | `deny` 直接进入 `PermissionSet.denied`；`CHAPTERFLOW_REQUIRE_KEY_FILE=1` 宿主密钥文件隔离；`sync` 未确认宿主门控（需 reason + `CHAPTERFLOW_UNCONFIRMED_SYNC_TOKEN`）且隔离写入 `未确认提案/`；`alias` 反自我批准；全来源未来剧透原文隔离 |
| **自动化 12 套件 `eval`** | **11/12 PASS, 1/12 诚实 FAIL (`EVAL_EXIT=1`)** | 仅 `holdout_v025_ood` 因 `logic`/`entity` `FPR=0.75 > 0.50` 如实返回失败；`safety` **50/50 OK** |

## 未完成 / 未验证 / 人工待办
- **72 章真实人工盲评尚未完成**：本人（AI）不能冒充人类评分者伪造人工打分；请作者打开 `<BACKUP_DIR>/blind-eval-v024/blind_pack/scoring_sheet.csv` 打分后运行 `--verify-pack` / `--summarize-scores`。
- **`holdout_v025` 暴露的新误报留待 v0.2.6 修复**（一旦基于其修规则，须先改称 `regression_v025`）：`entity` 单字后缀 `院`/`司` 咬入 `院子`/`司机` 及 `楼下大厅`；`language` 拟声词 `咔哒咔哒`；`logic` 3 条改写事件锚点。
- **暂缓**：`LICENSE` 未创建；本地忽略文件 `data/obsidian_vault_cache.json` 待手工清理。
