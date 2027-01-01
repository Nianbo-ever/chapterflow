# ChapterFlow v0.2.1 改造进度追踪

- **主目录**：`<SKILL_DIR>`
- **v0.1 完整原始备份**：`<BACKUP_DIR>/chapterflow-20270101-103238`（127 总文件 / 47 业务文件 / SHA-256 0 失配）
- **v0.2.0-rc1 备份**：`<BACKUP_DIR>/chapterflow-v020-rc1-20270101-110047`（168 业务文件 / SHA-256 0 失配）
- **legacy v0.1 示例归档（20 份 `.md`）**：`<BACKUP_DIR>/legacy-v01-examples-20270101`（包内 `authors/`、`genres/`、`craft/` 仅留跳转说明）
- **v0.2.1 最终检查点清单**：`<BACKUP_DIR>/checkpoints/cp-07-v021-final-manifest.json`
- **次要候选（只记录不修改）**：`<SECONDARY_CANDIDATE>/chapterflow-director`（评分 63）
- **当前状态**：`v0.2.1` 门禁接通、安全闭环与对抗评测全部完成，**停在本地待作者审查状态**（v0.2.1 未 commit、未 push、未上传、未发布、未创建 `LICENSE`）

## 里程碑总览

| 里程碑 | 状态 | 核心交付与测试结果 |
|---|---|---|
| Pre · 定位与备份 | 已完成 | 自动锁定 `chapterflow`（150 分）；创建可加载目录之外的同级备份；保留原有修改 `data/metrics_52_novels.json` |
| M0 · 诊断与复现 | 已完成 | [2027-01-quality-root-cause.md](audits/2027-01-quality-root-cause.md) 覆盖 10 嫌疑证据、12 安全缺陷、60 条目冲突与合成复现 |
| M1–M6 · v0.2.0-rc1 | 已完成 | 四层架构、10 Schema、五轨规范、`DATA.md` 统一复算口径、脱敏 `packs/`、基础评测套件（历史备份见 `chapterflow-v020-rc1-20270101-110047`） |
| **v0.2.1 · 门禁接通与对抗评测** | **已完成** | `chapterflow.py eval --include-perf` **7/7 套件 PASS**（安全 **24/24**、四类缺陷 **29/29**、埋雷对抗 **TP=23/FN=0/TN=7/FP=0**、路由 **140/140** & Schema **93/93** & 权限否定 **11/11**、上下文/Packet **6/6**、3×10 有状态模拟 **3/3**、性能 **4/4**）；36 黄金任务夹具 **36/36 有效**；合成示范严格门禁 **PASS**（442.49ms）；`packs/`+`mechanism_assets.json` 34 文件 × 46 禁用词 **0 hits** |

## 未完成 / 跳过 / 待人工处理项
- **未验证（待人工盲评）**：双版本真实 LLM 正文样本生成与人工盲评（`human_blind_eval_status: UNVERIFIED_PENDING_HUMAN_REVIEW`）；**不得宣称真实写作质量已提升**。
- **已跳过（合规边界）**：真实语料定向二次蒸馏（本地无原始语料且来源/权利依据待核验）。
- **暂缓（待拍板）**：`LICENSE` 未创建（选项说明见 [license-options.md](license-options.md)）。
- **待作者清理**：遗留旧缓存 `data/obsidian_vault_cache.json`（79 字节，gitignored，v0.2+ 不读写）可由作者手工删除；次要候选 `<SECONDARY_CANDIDATE>/chapterflow-director` 待核查。
