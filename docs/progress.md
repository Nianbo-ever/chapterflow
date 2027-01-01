# ChapterFlow v0.2.4 改造进度追踪

- **主目录**：`<SKILL_DIR>`
- **v0.2.3 完整备份**：`<BACKUP_DIR>/chapterflow-v023-20270101-123926`（180 业务文件 / SHA-256 0 失配）
- **v0.2.4 规则冻结清单**：`docs/audits/v024-frozen-rule-hashes.json`（在 `holdout_v024` 语料创作前锁定，4/4 SHA-256 未变）
- **原 160 篇回归套件**：`tests/regression_v023/run_regression_v023.py`（已降级改称 `regression_v023`，纳入 `eval`，`--max-fpr 0.10 --max-fnr 0.05` 超阈值非零退出）→ `docs/audits/v024-regression-v023-report.json`
- **全新外部隔离 32 篇首次盲测**：`tests/holdout_v024/run_holdout_v024.py` → `docs/audits/v024-blind-holdout-report.json`
- **36 组双版本真实盲评包**：`<BACKUP_DIR>/blind-eval-v024/blind_pack/`（72 章，`secrets.SystemRandom()` 不可预测洗牌；映射独立封存于 `<BACKUP_DIR>/blind-eval-v024/sealed_mapping/mapping_hidden.json`）
- **v0.2.4 最终检查点清单**：`<BACKUP_DIR>/checkpoints/cp-10-v024-final-manifest.json`
- **当前状态**：`v0.2.4` 通用误报修复、`regression_v023` 门禁、32 篇外部隔离首次盲测、P1 可信闭环、36 组双版本真实正文生成与盲评包交付完成，**停在本地待作者审查状态**（未 commit、未 push、未上传、未发布、未创建 `LICENSE`）

## 里程碑总览

| 阶段 | 状态 | 核心交付与真实结果 |
|---|---|---|
| v0.2.0-rc1 – v0.2.3 | 已完成 | 四层架构、11 Schema、HMAC 状态机、历史 160 篇冻结基线留存 |
| **v0.2.4 · 通用误报修复 + `regression_v023`** | **已完成** | `reconcile.py` 改为角色签名+段落 DF 过滤+多词共现+置信度；`entities.py` 改为 span 保护+动词前缀剥离+`部`/`站`/`微` 语法消歧+跨类别碰撞过滤+短污染词词界语境。`regression_v023` 160/160 PASS（四轨 `FPR=0.0%`、`FNR=0.0%`、`loc=80/80`；已不再称独立 holdout） |
| **v0.2.4 · 外部隔离 32 篇首次盲测** | **已完成（未调参）** | 4 轨 ×（4 阳 + 4 多样化阴）= 32 篇（1,606–1,961 纯字）：`entity` TP=4/FN=0/TN=3/FP=1 (`FPR=25%`, `loc=4/4`)；`metaphor` TP=4/FN=0/TN=2/FP=2 (`FPR=50%`, `loc=4/4`)；`language` TP=4/FN=0/TN=1/FP=3 (`FPR=75%`, `loc=3/4`)；`logic` TP=3/FN=1/TN=0/FP=4 (`FPR=100%`, `loc=3/4`) |
| **v0.2.4 · P1 可信闭环** | **已完成** | 配置强制 deny + 范围枚举 + 零重叠；Brief 反自我批准（污染词/`candidate`/`max_major > max_total`/白名单）；宿主审批密钥文件隔离与弱密钥拒绝；`promote`/`sync` 强制真实 `--packet`+`--evidence`；路由对象级作用域与 `stage_plan`；`write` 模式未来风险原文隔离（占位替换 + SHA-256 摘要，不泄露原文） |
| **v0.2.4 · 36 双版本真实生成 + 盲评校验** | **正文与盲评包就绪，人工评分待填** | 72/72 章已由 12 个隔离写手生成并洗牌入包；`scoring_sheet.csv`（72 行空表）经 `run_golden_pipeline.py` 核验保持 `UNVERIFIED_PENDING_HUMAN_REVIEW`；已补齐全表完整性、重复评分、mapping 缺失硬失败（`INVALID_MAPPING`）与非负整数计数/`excess <= metaphor` 校验 |
| **v0.2.4 · 自动化 10 套件评测** | **已完成（空闲复跑 10/10 PASS，exit 0）** | `safety` 44/44、`four_defects` 29/29、`adversarial` 3/3、`holdout` 4/4、`regression_v023` 160/160、`routing` 140/140 & Schema 93/93、`context_packet` 6/6、`serial_sim_3x10` 3/3、`golden_pipeline` 36/36、`performance` 4/4（单章 869.2ms；demo 五件套因新对账规则输出 1 项 `REVIEW_REQUIRED`，blocking=0） |

## 未完成 / 未验证 / 人工待办
- **人工盲评未完成（禁止宣称主观写作质量已提升）**：`<BACKUP_DIR>/blind-eval-v024/blind_pack/scoring_sheet.csv` 待作者按 A/B 盲稿填写评分；自动化门禁对比诊断文件仅供工程参考，不可替代人工评分。
- **`holdout_v024` 暴露的真实泛化短板（冻结未偷修）**：中文数字未解析（导致 `logic` 漏报 `h24_logic_pos_03` 及 `event_anchor_not_found`）、2–3 字短词知识越界误报、`pronoun_distance_risk` 在长自然章高误报、2,000 字密度卡线（1.02/1.04 > 1.0）。
- **暂缓**：`LICENSE` 未创建；本地忽略文件 `data/obsidian_vault_cache.json` 待手工清理。
