# ChapterFlow v0.2.3 改造进度追踪

- **主目录**：`<SKILL_DIR>`
- **v0.2.2 完整备份**：`<BACKUP_DIR>/chapterflow-v022-20270101-122432`（177 业务文件 / SHA-256 0 失配）
- **规则冻结清单**：`docs/audits/v023-frozen-rule-hashes.json`（4 个规则文件 SHA-256 全程未变）
- **冻结 160 篇首次盲测报告**：`docs/audits/v023-frozen-holdout-report.json`
- **v0.2.3 最终检查点清单**：`<BACKUP_DIR>/checkpoints/cp-09-v023-final-manifest.json`
- **当前状态**：`v0.2.3` 冻结盲测、HMAC 签名审批、最小权限、路由/未来隔离升级与盲评管线完成，**停在本地待作者审查状态**（未 commit、未 push、未上传、未发布、未创建 `LICENSE`）

## 里程碑总览

| 阶段 | 状态 | 核心交付与真实结果 |
|---|---|---|
| v0.2.0-rc1 – v0.2.2 | 已完成 | 四层架构、11 Schema、门禁接通、跨文件对账、历史备份保留 |
| **v0.2.3 · 规则冻结盲测** | **已完成（未调参）** | 160 篇（1,604–1,697 纯字）：logic `TP=20/FN=0/TN=0/FP=20 (loc 20/20)`；language `TP=20/FN=0/TN=20/FP=0 (loc 20/20)`；entity `TP=20/FN=0/TN=0/FP=20 (loc 18/20)`；metaphor `TP=20/FN=0/TN=20/FP=0 (loc 20/20)` |
| **v0.2.3 · 可信审批/输入/隔离** | **已完成** | `chapterflow.py eval --include-perf` **9/9 套件 PASS**（安全与绕过回归 **37/37 OK**、四类缺陷 **29/29**、对抗 **3/3**、旧 regression **4/4**、路由 **140/140** & Schema **93/93**、上下文/Packet **6/6**、3×10 管道模拟 **3/3**、去同构 36 黄金任务四 Schema **36/36**、性能 **4/4**）；Demo 五件套严格门禁 **PASS**（549.5ms） |

## 未完成 / 未验证 / 人工待办
- **未验证（禁止宣称质量提升）**：36 黄金任务双版本真实 LLM 正文尚未生成、人工盲评尚未执行（`UNVERIFIED_PENDING_HUMAN_REVIEW`）。
- **故意未修复（遵循冻结原则）**：160 篇盲测暴露的 `reconcile.py`（`event_order_mismatch` 20/20 FP）与 `entities.py`（`底部`/`站务`/`程知微` 截断/人名机构黏连 20/20 FP）等待作者审阅盲测证据后再进入下一版规则修复。
- **暂缓**：`LICENSE` 未创建；本地忽略文件 `data/obsidian_vault_cache.json` 待作者手工清理。
