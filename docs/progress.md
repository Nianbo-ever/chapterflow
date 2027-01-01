# ChapterFlow v0.2 改造进度追踪

- **主目录**：`<SKILL_DIR>`
- **完整备份**：`<BACKUP_DIR>/chapterflow-20270101-103238`（127 总文件 / 47 业务文件 / SHA-256 0 失配）
- **最终检查点清单**：`<BACKUP_DIR>/checkpoints/cp-06-v02-final-manifest.json`
- **次要候选（只记录不修改）**：`<SECONDARY_CANDIDATE>/chapterflow-director`（评分 63）
- **当前状态**：Milestone 0–6 全部完成，停在“本地 Skill 已完成改造、等待作者审查”状态（未提交、未推送、未上传、未发布）

## 里程碑总览

| 里程碑 | 状态 | 核心交付与测试结果 |
|---|---|---|
| Pre · 定位与备份 | 已完成 | 自动锁定 `chapterflow`（150 分）；创建可加载目录之外的同级备份；保留原有未提交变更 `data/metrics_52_novels.json` |
| M0 · 诊断与复现 | 已完成 | [2027-01-quality-root-cause.md](audits/2027-01-quality-root-cause.md) 覆盖 10 嫌疑证据、12 安全缺陷、60 条目冲突与合成复现 |
| M1 · 安全底座 | 已完成 | `scripts/lib/` 共享模块、统一 CLI `chapterflow.py`（18 子命令）、旧脚本兼容重构；`test_safety.py` **16/16 OK** |
| M2 · 路由/权限/状态 | 已完成 | `SKILL.md` 精简 68%（8,829→2,827 字符）、`config/defaults.json`、`references/`、`modes/`、`stages/` 兼容入口 |
| M3 · 逻辑与实体系统 | 已完成 | 10 份 JSON Schema、`logic_check.py`、`entities.py`、`writer_packet.py`、五轨审稿规范、新版 Brief/Report/Book Contract/Character Card 模板 |
| M4 · 语言与比喻系统 | 已完成 | `language_integrity.py`、`metaphors.py`、冷却降级为重复风险提示、初稿 `+15%` 缓冲且字数门禁后置 |
| M5 · 数据与内容治理 | 已完成 | `DATA.md` 统一复算口径（60 条目 / 179,512,438 汉字 / 71,389 章）、`packs/` 脱敏拆分、治理文档（无 `LICENSE`）与合成示范工程 |
| M6 · 评测与验收 | 已完成 | `chapterflow.py eval --include-perf` **6/6 套件 PASS**（安全 16/16、四类缺陷 29/29、路由 120/120、上下文/Packet 5/5、3×10 模拟 3/3、性能 4/4）；`packs/`+`mechanism_assets.json` 34 文件零污染扫描 `0 hits`；`DATA.md` 线性插值 IQR 与 `benchmark --stats` 完全对齐 |

## 未完成 / 跳过 / 待人工处理项
- **已跳过（合规边界）**：真实语料定向二次蒸馏（本地无原始语料且来源/权利依据待核验）。
- **暂缓（待拍板）**：`LICENSE` 未创建（选项说明见 [license-options.md](license-options.md)）。
- **待人工处理**：双版本（v0.1 vs v0.2）真实小说正文盲评（见 `docs/evals/blind-eval-pack/`）；遗留旧缓存 `data/obsidian_vault_cache.json` 可由作者手工删除。
