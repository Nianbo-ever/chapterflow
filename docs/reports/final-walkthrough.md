# ChapterFlow v0.2 改造最终交付 Walkthrough

- **交付日期**：2027-01-01
- **主目录**：`<SKILL_DIR>`
- **当前状态**：`v0.2.0-rc1` — 本地改造、确定性测试与基准评测完成，**等待作者审查**（未 push、未同步、未发布、未创建 `LICENSE`）
- **次要候选（只记录、未修改）**：`<SECONDARY_CANDIDATE>/chapterflow-director`（评分 63）

> **诚实性声明**：本文档严格区分“确定性工程与门禁已验证”与“小说主观写作质量尚待人工盲评”。**脚本运行成功 ≠ 小说质量已经证明提升；生成报告 ≠ 真实稿件问题已经修复。**

---

## 1. 改动摘要

1. **四层架构重构**：精简 `SKILL.md`（`8,829 → 2,827` 字符，`-68%`），收窄触发边界并显式分流至 `chinese-novelist` / `novel-control-station` / `humanizer-zh`；下沉为 `config/`、`references/`（10 份）、`modes/`（6 份）、`packs/`（脱敏题材 18 + 机制 11 + 技法 3）、`schemas/`（10 份）、`scripts/lib/`（14 模块）与统一 CLI `scripts/chapterflow.py`。
2. **安全底座全面修复**：严格文件读取（绝不静默返回空串）、同目录临时文件 + `flush` + `fsync` + 备份 + 原子替换、多文件预检事务与失败回滚、`--dry-run` 零副作用、系统外置缓存、Obsidian 读写默认关闭且分权、无效显式 Vault 硬失败、`sync_obsidian` 失败返回非零退出码、`build_context --out` 路径边界与符号链接拒绝、严格章号校验、全源未来事实过滤、SHA-256 防伪 Markdown 同步块、标准化退出码（`0/1/2/3/4/5/10`）。
3. **四类核心问题结构性修复**：因果图 + 15 项逻辑门禁、实体注册表 + 事前预算/漂移/污染/近形碰撞检查、显性比喻预算/相邻/同段/混合来源域检查、语言完整性检查（标点配对/混用/缺失/重复 + 语义候选）与独立 `Language Proofreader`；重排门禁顺序为 `逻辑 → 实体 → 语言完整性 → 比喻 → 纯净度/AI味 → 指纹 → 字数`，初稿允许 `+15%` 缓冲。
4. **数据口径与文档治理**：统一并如实记录 `data/metrics_52_novels.json`（**60 条目 / 179,512,438 汉字 / 71,389 章**）至 `DATA.md`，补齐 `README.md`、`CHANGELOG.md`、`CONTRIBUTING.md`、`SECURITY.md`、`NOTICE.md`、`.github/` 模板、`docs/license-options.md`、`docs/upgrade-and-rollback.md`、`docs/secondary-distillation-plan.md` 与 `examples/synthetic-demo/`。
5. **保留本地原有修改与兼容入口**：`data/metrics_52_novels.json` 未被覆盖/回滚；旧 `data/obsidian_vault_cache.json` 未被删除（v0.2 已停用）；`stages/` 改为兼容跳转入口，`genres/`、`authors/`、`craft/` 顶部追加 `[LEGACY]` 提示。

---

## 2. 四类问题根因与修复对应关系

| 问题 | v0.1 根因（见 [根因诊断](../audits/2027-01-quality-root-cause.md)） | v0.2 结构性修复 | 对应验证 |
|---|---|---|---|
| **A. 逻辑问题** | Brief ≤500字缺因果边/知识边界/资源账本；同模型自审；未来信息多处泄漏；无结构化校验 | `scene-causal-graph.schema.json` + `scripts/lib/logic_check.py` + `filter_future_lines` 全源隔离 + `Logic Auditor` 独立轨道 + 固定修复顺序与 3 轮上限 | `test_four_defects.py` 8/8 逻辑缺陷拦截；`test_context_and_packet.py` 未来泄漏拦截；3×10 长程模拟 30 章通过 |
| **B. 漏字/句子不完整** | 强制 22–33 字极短段、10–25 字锚点与无缓冲缩字；无语言完整性检查 | `scripts/lib/language_integrity.py`（确定性标点/重复与语义残句/缺主宾/连接词/指代/说话人候选）+ 独立 `Language Proofreader` + 初稿 `+15%` 缓冲且字数门禁最后运行 | `test_four_defects.py` 8/8 语言完整性用例拦截；`test_safety.py` 未配对括号不崩且定位行号 |
| **C. 乱用比喻/意象堆叠** | 无预算无来源域限制；“3 章意象冷却”迫使生造新意象；脚本零检测 | `scripts/lib/metaphors.py`（2000字≤2处、禁相邻、禁同段多处、混合来源域检测、白名单）+ 冷却降级为非阻塞“重复风险提示” + `Style Editor` 五项检查 | `test_four_defects.py` 6/6 比喻用例通过；旧冷却项现输出 `INFO_RISK_HINT` 不再逼迫创新 |
| **D. 乱起名/漂移** | 仅事后锁定已知别名，无事前注册与预算；示例人名高显著度污染 | `entity-registry.schema.json` + `scripts/lib/entities.py`（白名单、漂移/污染阻断、新增预算≤2、候选置信度、同音近形/编辑距离碰撞）+ `packs/` 全面脱敏 | `test_four_defects.py` 7/7 实体用例通过；合成示范 `ch01_draft.md` 精度验证 0 误报 |

---

## 3. 文件清单摘要（共 168 个业务文件，不含 `.git` 与 `__pycache__`）

- **入口与配置**：`SKILL.md`、`config/defaults.json`
- **参考规范（`references/`，10 份）**：`routing.md`、`permissions.md`、`state-machine.md`、`context-budget.md`、`writer-packet.md`、`logic-gates.md`、`entity-governance.md`、`metaphor-policy.md`、`language-integrity.md`、`evaluation.md`
- **执行模式（`modes/`，6 份）**：`plan.md`、`conceive.md`、`write.md`、`review.md`、`deslop.md`、`craft.md`
- **脱敏知识包（`packs/`，33 份）**：`genres/`（6×3=18）、`mechanisms/`（11+`INDEX.md`=12）、`craft/`（3）
- **Schema（`schemas/`，10 份）**：`scene-causal-graph`、`chapter-brief`、`writer-packet`、`entity-registry`、`state-delta`、`review-report`、`book-contract`、`character-card`、`task-request`、`run-manifest`
- **脚本（`scripts/`）**：统一入口 `chapterflow.py`；共享库 `scripts/lib/`（`exit_codes`、`encoding`、`config`、`atomic_io`、`permissions`、`md_blocks`、`chapter_utils`、`state`、`metrics`、`reporting`、`schema_validator`、`router`、`entities`、`metaphors`、`language_integrity`、`logic_check`、`writer_packet`、`obsidian`、`context_builder`）；升级保留兼容入口 8 份（`build_context`、`check_chapter`、`count_words`、`init_memory`、`lint_prose`、`promote_chapter`、`query_benchmarks`、`sync_obsidian`）
- **模板（`templates/`，10 份）**：新增 `book-contract.md`、`character-card.md`、`naming-style-card.md`、`entity-registry.json`，升级 `chapter-brief.md`、`chapter-report.md`、`memory-setting.md`、`memory-ledger.md`，保留 `arc-conception.md`、`memory-summaries.md`
- **数据（`data/`）**：保留 `metrics_52_novels.json`、`author_assets.json` 与旧 `obsidian_vault_cache.json`；新增脱敏 `mechanism_assets.json`
- **治理与文档**：`README.md`、`DATA.md`、`CHANGELOG.md`、`CONTRIBUTING.md`、`SECURITY.md`、`NOTICE.md`、`.github/`（3 模板）、`docs/`（`progress.md`、`decisions.md`、`license-options.md`、`upgrade-and-rollback.md`、`secondary-distillation-plan.md`、`audits/2027-01-quality-root-cause.md`、`evals/blind-eval-pack/*`、`reports/final-walkthrough.md`）
- **示例与测试**：`examples/synthetic-demo/`（9 文件）、`tests/unit/`、`tests/integration/`、`tests/routing/`、`tests/golden/golden_tasks_36.json`
- **兼容保留（legacy）**：`stages/`（7 份跳转说明）、`genres/`（6 份加 legacy 横幅）、`authors/`（11 份加 legacy 横幅）、`craft/`（3 份加 legacy 横幅）

> 完整逐文件 SHA-256 清单见 `<BACKUP_DIR>/checkpoints/cp-06-v02-final-manifest.json`。

---

## 4. 测试命令与真实结果

| 测试项 | 命令 | 真实结果 |
|---|---|---|
| 安全与工程门禁 | `python tests/unit/test_safety.py` | **16/16 OK**（1.539s，exit 0；含读权限不可写、多文件中途回滚、`check_chapter --sync-obsidian` 透传拒权、v0.1 同款缺陷样章拦截） |
| 统一全套件评测 | `python scripts/chapterflow.py eval --include-perf --json` | **6/6 套件 PASS**（exit 0） |
| 脱敏零污染扫描 | 扫描 `packs/` + `data/mechanism_assets.json`（34 文件） | **0 hits**（无示例人名/标志道具/原句残留） |
| `DATA.md` IQR 口径核对 | `python scripts/chapterflow.py benchmark --stats` | 已全部对齐 `quantile_linear` 线性插值口径 |
| 新增 CLI 子命令冒烟 | `assets` / `benchmark --stats` / `propose-memory` / `packet --dry-run` | **全部 exit 0**（`assets` 默认读 `mechanism_assets.json`；`packet --dry-run` 零副作用） |
| 四类缺陷专项回归 | `python tests/unit/test_four_defects.py` | **29/29 OK**（0.004s，exit 0） |
| 路由评测（120 条） | `python tests/routing/run_routing_eval.py` | **Skill 100.0% / Mode 100.0% / Schema 100.0% / 0 失配**（exit 0） |
| 上下文/Packet/Manifest | `python tests/integration/test_context_and_packet.py` | **5/5 OK**（0.019s，exit 0） |
| 长程连载模拟（3×10 章） | `python tests/integration/test_serial_simulation.py` | **3/3 OK**（0.077s，exit 0） |
| 性能基准 | `python tests/integration/test_performance.py` | **4/4 OK**（6.644s，exit 0） |
| 合成示范全链路门禁 | `python scripts/chapterflow.py check examples/synthetic-demo/ch01_draft.md --causal-graph ... --registry ... --target 400 --draft-mode --strict` | **PASS**（420.64ms，exit 0；6/6 Schema `errors=0`） |

### 实测性能指标 vs 目标
| 场景 | 目标 | 实测结果 | 扫描/读取明细 |
|---|---|---|---|
| 100 章上下文构建 | `< 2,000ms` | **`66.2ms`** | 扫描 101 文件 / 读取 140 字节 |
| 1,000 章增量构建 | `< 5,000ms` | **`726.9ms`** | 扫描 1,002 文件 / 读取 37 字节 |
| 单章综合门禁 | `< 1,000ms` | **`608.9ms`**（demo 独立复测 `420.64ms`） | 全 7 阶串联 |
| 10,000 篇 Obsidian 笔记 | 不全量读取正文 | **`451.22ms`** | 扫描 10,000 文件 / **仅读 5 篇正文 / 2,700 字节** |

---

## 5. 评测结果汇总
- **Skill 选择准确率**：100.0%（120/120）
- **模式准确率**：100.0%（120/120）
- **Task Schema 通过率**：100.0%（120/120）
- **越权写入率**：0%（默认拒权测试通过，Obsidian/promote/publish 均拦截）
- **文件安全测试通过率**：100%（16/16）
- **上下文/Packet 禁读泄漏率**：0%（测试集内全源未来事实、未选方案、审稿单、双链、示例原句均被拦截）
- **四类缺陷合成检测率**：逻辑 8/8、语言完整性 8/8、比喻 6/6、实体命名 7/7
- **主观人工接受率 / 平均修复轮数 / 真实新章比喻密度改善**：**未测量（待真实双版本盲评）**

---

## 6. 未完成项
- 未执行真实语料定向二次蒸馏（合规跳过，框架见 [secondary-distillation-plan.md](../secondary-distillation-plan.md)）。
- 未创建 `LICENSE`（选项见 [license-options.md](../license-options.md)）。
- 未对 `tests/golden/golden_tasks_36.json` 生成双版本（v0.1 vs v0.2）真实 LLM 正文样本及完成人工盲评。
- 未删除旧版 `authors/`、`genres/`、`craft/` 与遗留 `data/obsidian_vault_cache.json`（保留兼容与安全红线）。
- 未执行 git commit 或远端推送（保持审查前干净本地状态）。

---

## 7. 未验证项
1. **真实 LLM 生成质量提升幅度**：当前仅证明了结构化契约、确定性门禁、隔离机制与合成缺陷拦截有效，尚未证明在真实多章小说创作中四类缺陷率实际下降多少。
2. **跨平台行为**：仅在 Windows 10/11 + Python 3.10.10 验证，macOS / Linux 文件系统与路径行为未实测。
3. **真实 Obsidian 客户端联动与大库 `.canvas`/`.base`**：仅验证隔离合成 Vault；未访问用户真实 Vault。
4. **Windows 无管理员权限符号链接创建**：当前环境无法创建符号链接，该单测自动降级为路径边界逃逸检验（`ensure_within_base`）。
5. **`data/metrics_52_novels.json` 原始切分可复现性与章节合并中位数**：仓库缺失原始语料与逐章数组，无法复算。
6. **真隔离子 Agent 效果**：取决于宿主 Agent 平台能力；单上下文宿主下仅为软隔离。

---

## 8. 需要作者人工接管的事项
1. **审阅 v0.2 改造并决定是否提交 git / 清理 legacy 旧目录与遗留 `data/obsidian_vault_cache.json`**；
2. **选择开源许可证**（MIT vs Apache-2.0，参考 [license-options.md](../license-options.md)）；
3. **补充 `DATA.md` 中统计数据的取得日期与权利依据**（或决定公开前移除汇总数据）；
4. **完成人工盲评**（用同一批黄金任务对比 v0.1 备份与 v0.2 生成的样本，填入 `docs/evals/blind-eval-pack/scoring_sheet.csv`）；
5. **如未来确认需要定向二次蒸馏**，请在私有环境提供合法授权语料并按方案小规模试点；
6. **核查次要候选 `<SECONDARY_CANDIDATE>/chapterflow-director`** 是否后续合并、归档或保留。

---

## 9. 本地备份、检查点与变更文件位置
- **v0.1 完整原始备份**：`<BACKUP_DIR>/chapterflow-20270101-103238`（127 总文件 / 47 业务文件 / SHA-256 0 失配）
- **v0.2 最终检查点清单**：`<BACKUP_DIR>/checkpoints/cp-06-v02-final-manifest.json`
- **Git 状态**：`git -C "<SKILL_DIR>" status --short`（未 commit、未 push）

---

## 10. 回滚方法
详见 [upgrade-and-rollback.md](../upgrade-and-rollback.md)：
```powershell
Rename-Item '<SKILL_DIR>' '<BACKUP_DIR>/chapterflow-v02-rolledback'
Copy-Item '<BACKUP_DIR>/chapterflow-20270101-103238' '<SKILL_DIR>' -Recurse
```
