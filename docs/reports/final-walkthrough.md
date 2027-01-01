# ChapterFlow v0.2.2 最终交付 Walkthrough

- **交付日期**：2027-01-01
- **主目录**：`<SKILL_DIR>`
- **当前状态**：`v0.2.2` — 输入可信、审批可信、Holdout 泛化与盲评管线完成，**停在本地待作者审查状态**（未 commit、未 push、未上传同步、未发布、未创建 `LICENSE`）

> **诚实性声明**：本文档严格区分“确定性工程/门禁/合成 Holdout 测试”与“真实连载写作质量”。**未完成双版本 LLM 正文生成与人工盲评前，不得宣称真实写作质量或四类错误率已下降。**

---

## 1. v0.2.2 核心改动

### P0 输入可信
1. **统一 `check` Schema 与跨文件对账（`scripts/lib/consistency.py`）**：强制校验 `causal_graph`、`entity_registry`、`brief`、`writer_packet` 四份 JSON Schema 与 `packet_hash`；空对象 `{}`、缺字段、未知 `status`、`schema_version` 漂移、错配章节/`causal_graph_ref`/`registered_entities`/`scene_contracts`/`causal_edges` 全部 `FAIL`。修正 `examples/synthetic-demo/ch01_brief.json` 的 `schema_version` 为 `2.0.0`（对齐 Schema `const: "2.0.0"`），`writer-packet.schema.json` 收紧为 `const: "2.1.0"`。
2. **`--allow-missing-gates` 返回 `PARTIAL=5`**：禁止诊断缺门禁返回 `exit 0`；状态（`INCOMPLETE_DIAGNOSTIC`）、退出码（`5`）、JSON `exit_code` 三者一致。
3. **统一 CLI `--chapter` 透传与单项严格默认**：`chapterflow.py check` 透传 `--chapter` 与 `--metaphor-budget`；`check-entities`/`check-metaphors`/`check-language`/`check-logic`/`lint_prose.py` 默认 `strict=True`（`--no-strict` 标注 `diagnostic_non_strict`）。
4. **Brief 与 Packet 严格交集预算合并 + 比喻白名单收紧**：`max_total`/`max_major`/`max_explicit` 取最小值（CLI `--metaphor-budget` 只能收紧不得放宽），`approved_names` 取交集，`forbidden_domains` 取并集；比喻白名单要求完整喻体（禁止裸“像/仿佛”）、非空 `reason`、可选 `chapter` 与 `max_uses`（默认 `1`），且须完整包裹比喻跨度。

### P0 审批可信与工程收口
1. **状态机强约束（`scripts/lib/state.py`）**：首次状态只能为 `idea`（禁直接初始化 `approved`/`promoted`/`published`）；`approved` 须来自 `in_review` 并绑定非空 `review_evidence`、`draft_hash`、`packet_hash`、`approver` 与 UTC 时间戳；`verify_approved_chapter` 禁空值绕过并对齐 `approvals[-1]`；`promote` 区分 `first`/`repeat`（重复需 `--force`）。
2. **全写入口 `PermissionSet` 与防覆盖**：`packet`、`propose-memory`、`context`、`state`、`init-project`（含首次创建 `memory/` 须 `--allow-init-memory`）、`check --sync-obsidian` 全部强制校验 `PermissionSet`，禁止覆写 `drafts/.state/` 与已有草稿/报告/packet（无 `--force` 拒绝）。
3. **默认 `mode=write` 与增强未来过滤**：`context` 默认 `mode=write` 并隐藏 `latest_detected_chapter` 与 `chapter_files_count`；`chapter_utils.py` 补齐 `ch99`、裸 `99章`、跨目标范围（如目标 5 时 `第3-12章`）、多行未来标题块与结构化章节范围过滤。
4. **配置 Schema 校验与导入解耦**：新增 `schemas/defaults-config.schema.json`，移除 `permissions.py` 导入期配置读取，损坏配置稳定输出 JSON；全部脚本统一共享 `JsonFriendlyParser` 与规范化退出码。

### P1 Holdout 泛化与盲评管线
1. **实体与路由缺陷修复**：未知 `status` 阻断；`major` 预算计入预批准重要实体；支持复姓/四字名与称号型人物；修复 `顾长夜` 截断、`沈砚刚` 副词吞入、`站在` 误判地点及前缀 `{2,7}` 截断；路由阻断番茄食物误触发、“不要读 Obsidian”与分句否定作用域。
2. **36 黄金任务去模板化与盲评管线**：36 题全部升级为双场景、非空 `causal_edges`、完整四 Schema 夹具与验证过的 `packet_hash`，补齐 1/3/5 锚点、硬伤扣分与通过线；`run_golden_pipeline.py` 在双版本样本缺失时硬失败，支持生成随机 A/B 盲评包与人工分汇总（空表保持 `UNVERIFIED_PENDING_HUMAN_REVIEW`）。
3. **命名与资产清理**：3×10 测试明确命名为有状态管道模拟（非真实 LLM 正文抽取）；`data/author_assets.json` 移至本地备份并更新 `NOTICE.md` 与 `data/README.md`。

---

## 2. 精确统计口径（可拉取快照 vs 本地忽略）

| 指标 | 实测数值 | 口径说明 |
|---|---|---|
| 可拉取快照文件数 | **176** | 现存 `git ls-files`（172，已剔除移出的 `data/author_assets.json`）+ 未跟踪非忽略文件（4） |
| 本地 `.gitignore` 忽略文件 | `data/obsidian_vault_cache.json`（1 项，79B） | **不在可拉取快照内**；`v0.2+` 停用（不含 `__pycache__`） |
| `scripts/lib/` 模块数 | **21**（不含 `__init__.py`） | 新增 `consistency.py` |
| `schemas/` 数量 | **11** | 新增 `defaults-config.schema.json` |
| `SKILL.md` 字符数 | **2,965** | 含 frontmatter 与空白符 |
| `data/author_assets.json` | **已移出包内** | 归档至 `<BACKUP_DIR>/legacy-v01-examples-20270101/author_assets.json` |
| `LICENSE` | **不存在** | 未定前保持不创建 |

---

## 3. 测试命令与真实结果

| 测试项 | 命令 | 实际结果 |
|---|---|---|
| 安全与闭环（含 v0.2.2 新回归） | `python -m unittest tests/unit/test_safety.py -v` | **30/30 OK**（5.985s，exit 0） |
| 四类缺陷专项 | `python -m unittest tests/unit/test_four_defects.py -v` | **29/29 OK**（0.009s，exit 0） |
| 埋雷 vs 干净对抗 | `python -m unittest tests/unit/test_adversarial.py -v` | **3/3 OK**（0.006s；TP=23/FN=0/TN=7/FP=0） |
| 独立 Holdout 泛化 | `python -m unittest tests/unit/test_holdout.py -v` | **4/4 OK**（0.010s；明细见下节） |
| 路由总评 | `python tests/routing/run_routing_eval.py` | **140/140 (100.0%)** / Schema **93/93 (100.0%)** / 权限否定 **11/11**（exit 0） |
| 上下文/Packet/Manifest | `python -m unittest tests/integration/test_context_and_packet.py -v` | **6/6 OK**（0.033s，exit 0） |
| 3×10 有状态管道模拟 | `python -m unittest tests/integration/test_serial_simulation.py -v` | **3/3 OK**（3.193s，exit 0） |
| 36 黄金任务四 Schema 管线 | `python tests/golden/run_golden_pipeline.py` | **36/36 夹具合法**（exit 0；`UNVERIFIED_PENDING_HUMAN_REVIEW`） |
| 性能基准 | `python -m unittest tests/integration/test_performance.py -v` | **4/4 OK**（6.823s；100章 `70.44ms` / 1000章增量 `630.5ms` / 单章严格门禁 `670.6ms` / 10,000笔记 `485.88ms` 读 5 篇/2,700B） |
| 合成示范五件套严格门禁 | `python scripts/chapterflow.py check ... --brief ... --packet ... --chapter 1 --target 400 --draft-mode --json` | **PASS**（425.32ms，exit 0） |
| 统一评测入口 | `python scripts/chapterflow.py eval --include-perf --json` | **9/9 套件 PASS**（exit 0） |

### Holdout 逐篇泛化报告（如实保留首次盲测与修复后复测）
- **首次盲测（修复前，发现 4 处真实缺陷）**：`17` 篇 → `TP=13, FN=0, TN=2, FP=2, FNR=0.0%, FPR=50.0%, localization=12/13`（暴露 `站` 误匹配动词“站在”、`ORG_OR_PLACE_RE` `{2,7}` 截断“沈砚”、前缀清洗漏掉副词/量词、`reconcile.py` 把地点子串“石渡口”当作事件顺序锚点，以及路由 4 条“番茄+书名/题材”误拦）。
- **修复后复测**：`17` 篇 → `TP=13, FN=0, TN=4, FP=0, FNR=0.0%, FPR=0.0%, localization=13/13`；独立路由 `6/6`；`major` 预批准预算与未知 `status` 测试通过；裸 `像` 白名单拒绝与章节/次数限制通过。

> **重要局限**：因为上述 4 处修复是在首次盲测暴露缺陷后完成的，所以复测的 `0% / 0%` **不再代表严格未见样本的真实泛化误差**；未来须用新一批完全未参与调试的长篇真实章节重新盲测。

---

## 4. 未完成项、未验证项与剩余风险
- **未验证（禁止宣称已提升）**：36 黄金任务双版本真实 LLM 正文未生成，人工盲评未执行（`UNVERIFIED_PENDING_HUMAN_REVIEW`）。
- **已跳过**：真实语料定向二次蒸馏（无合法授权语料）。
- **暂缓**：`LICENSE` 未创建；本地忽略文件 `data/obsidian_vault_cache.json` 待作者手工清理。
- **剩余风险**：启发式正则仍难覆盖高度隐蔽的语义矛盾、跨段复杂指代与无明显词缀新实体；未来事实过滤不覆盖任意未结构化外部自由文本；跨平台（macOS/Linux）与真实 Obsidian 大库未实测。

---

## 5. 备份、检查点与回滚位置
- **v0.1 完整备份**：`<BACKUP_DIR>/chapterflow-20270101-103238`
- **v0.2.0-rc1 备份**：`<BACKUP_DIR>/chapterflow-v020-rc1-20270101-110047`
- **v0.2.1 备份**：`<BACKUP_DIR>/chapterflow-v021-20270101-112010`（174 业务文件 / SHA-256 0 失配）
- **legacy 示例归档**：`<BACKUP_DIR>/legacy-v01-examples-20270101`（20 份 `.md` + `author_assets.json`）
- **v0.2.2 最终检查点清单**：`<BACKUP_DIR>/checkpoints/cp-08-v022-final-manifest.json`
- **回滚至 v0.2.1**：
```powershell
Rename-Item '<SKILL_DIR>' '<BACKUP_DIR>/chapterflow-v022-rolledback'
Copy-Item '<BACKUP_DIR>/chapterflow-v021-20270101-112010' '<SKILL_DIR>' -Recurse
```
