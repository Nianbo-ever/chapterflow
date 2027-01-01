# ChapterFlow v0.2.2 改造进度追踪

- **主目录**：`<SKILL_DIR>`
- **v0.1 原始备份**：`<BACKUP_DIR>/chapterflow-20270101-103238`（127 总文件 / 47 业务文件 / SHA-256 0 失配）
- **v0.2.0-rc1 备份**：`<BACKUP_DIR>/chapterflow-v020-rc1-20270101-110047`（168 业务文件 / SHA-256 0 失配）
- **v0.2.1 备份**：`<BACKUP_DIR>/chapterflow-v021-20270101-112010`（174 业务文件 / SHA-256 0 失配）
- **legacy v0.1 示例归档**：`<BACKUP_DIR>/legacy-v01-examples-20270101`（20 份 `.md` + `author_assets.json`）
- **v0.2.2 最终检查点清单**：`<BACKUP_DIR>/checkpoints/cp-08-v022-final-manifest.json`
- **当前状态**：`v0.2.2` 输入可信、审批可信、Holdout 泛化与盲评管线完成，**停在本地待作者审查状态**（未 commit、未 push、未上传、未发布、未创建 `LICENSE`）

## 里程碑总览

| 里程碑 | 状态 | 核心交付与测试结果 |
|---|---|---|
| Pre–M6 (v0.2.0-rc1) | 已完成 | 四层架构、10 Schema、脱敏 `packs/`、`DATA.md` 统一复算口径 |
| v0.2.1 · 门禁接通 | 已完成 | 默认严格检查、正文↔因果图对账、实体/比喻/语言对抗规则、持久化审批与 Run Manifest |
| **v0.2.2 · 三可信闭环** | **已完成** | `chapterflow.py eval --include-perf` **9/9 套件 PASS**（安全与闭环 **30/30**、四类缺陷 **29/29**、埋雷对抗 **TP=23/FN=0/TN=7/FP=0**、Holdout 复测 **17 篇 TP=13/FN=0/TN=4/FP=0, 定位 13/13** & 路由 **6/6**、路由总评 **140/140** & Schema **93/93**、上下文/Packet **6/6**、3×10 有状态管道模拟 **3/3**、36 双场景黄金任务四 Schema **36/36**、性能 **4/4**）；可拉取快照文件数 **176**（本地忽略文件单独说明） |

## 未完成 / 未验证 / 人工待办
- **未验证（禁止宣称已提升）**：36 黄金任务双版本真实 LLM 正文尚未生成，人工盲评表未填写（`UNVERIFIED_PENDING_HUMAN_REVIEW`）。
- **已跳过**：真实语料定向二次蒸馏（无合法原始语料）。
- **暂缓**：`LICENSE` 未创建；本地 gitignored 文件 `data/obsidian_vault_cache.json` 待作者手工清理。
