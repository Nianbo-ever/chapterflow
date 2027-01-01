# ChapterFlow v0.2.1 最终交付 Walkthrough

- **交付日期**：2027-01-01
- **主目录**：`<SKILL_DIR>`
- **当前状态**：`v0.2.1` — 门禁接通、安全闭环、对抗评测与报告口径纠错完成，**停在本地待作者审查状态**（v0.2.1 未 commit、未 push、未同步、未发布、未创建 `LICENSE`）
- **次要候选（只记录、未修改）**：`<SECONDARY_CANDIDATE>/chapterflow-director`（评分 63）

> **诚实性声明**：本文档严格区分“确定性工程/门禁/合成对抗测试已验证”与“小说主观写作质量尚待人工盲评”。**脚本运行成功 ≠ 小说质量已经证明提升；合成对抗通过 ≠ 真实多章创作误报率/漏报率也为 0。**

---

## 1. v0.2.1 核心改动摘要

### P0 门禁接通
1. **默认严格检查（`strict=True`）**：`scripts/check_chapter.py` / `chapterflow.py check` 缺少因果图、实体注册表或 Brief/Packet 时显式失败并列明缺失门禁；提供 `--allow-missing-gates` 仅作诊断（输出 `INCOMPLETE_DIAGNOSTIC`）。
2. **正文↔因果图对账（`scripts/lib/reconcile.py`）**：串联 `1b_reconcile` 阶段，核对场景参与者、关键事件顺序（全锚点查存在、去前序共有词查倒置）、知识盲区泄露候选、章节终局资源结算、未登记实体交叉引用与未声明道具/规则；无法确定性裁决项输出为 `candidates_for_logic_auditor`（`REVIEW_REQUIRED`），不伪装为 `PASS`。
3. **实体治理接通 Brief/Packet**：尊重 `status`（仅 `approved` 与本章预批准可用，`candidate`/`retired` 报警）；修复“顾长夜”被截断为“顾长”及黏连介词；增强组织/地点/能力/道具/术语召回并加载唯一禁用词表 `config/example_pollution_blocklist.json`。
4. **语言完整性对抗规则与负控制**：覆盖“因为，所以他只能点头。”、“把东西递过去。”、对话残句、缺否定词/量词/连接词、主宾错位与指代不清；放行合法 `？！`/`！？`、系统面板、口语省略与短促定格。修复 `prev_ch` 空串命中 `"上下里外前后"`、“时钟嘀嗒”误判人物及“看向顾长夜”误吞“向”字。
5. **路由否定与复合意图**：输出权限字段更名为 `suggested_permissions`（附 `authorization_status: NOT_GRANTED_ADVISORY_ONLY`，非授权结果）；修复“先别写正文，给我三个方向”（→ `conceive`）、“只润色不改剧情”（→ `humanizer-zh`）、“不要回写 Obsidian/不要定稿”（禁写权限）；Schema 通过率分母仅计真正生成 `task` 的样本（`93/93`）。
6. **比喻门禁接通 Writer Packet**：支持按比喻跨度精确白名单豁免（须提供非空 `reason`，绝不豁免整行）、禁用来源域、短章收紧预算、隐性比喻/拟人/意象堆叠候选。

### P1 安全闭环与内容/评测纠错
1. **统一外部根边界与写权限**：`packet`、`propose-memory`、`context --out`（默认限 `drafts/`，Canon 须 `--allow-canon-write`）、`init --force`（须 `--allow-overwrite`）、`promote --report`、`sync` 均禁止目标目录自证合法。
2. **配置唯一事实源（SSOT）**：移除代码内静默回退默认值；`config/defaults.json` 缺失或损坏时硬失败。
3. **未来事实隔离（按已测路径诚实表述）**：区分 `conceive`（可看未来规划）与 `write`（禁看未来事实）；当前已测试覆盖 `setting`、`ledger`、`outline`、`WebNovel Assistant`、上一章锚点、伏笔回收窗口、Obsidian 文件名/相对路径与正文。**不宣称覆盖未测的任意自由格式文本或未结构化外部输入。**
4. **状态机持久化与 Run Manifest**：审批状态、`packet_hash` 与 `draft_hash` 持久化至 `drafts/.state/chXX_state.json`，`promote`/`sync` 默认验证已批准且 hash 未变；每次 CLI 运行自动持久化脱敏 Run Manifest 至系统缓存目录（`--dry-run` 不写盘）。
5. **统一 JSON 错误协议与 `PARTIAL` 恢复**：`argparse`、委托旧脚本、配置/注册表/Schema 加载错误均输出稳定 JSON 与退出码（`0/1/2/3/4/5/10`）；事务回滚失败时返回 `PARTIAL`（`exit=5`）并列明已写/未写/恢复路径。
6. **Writer Packet 强化与事务双写**：递归嵌套污染检测、完整 JSON + Markdown 双预算、`packet_hash` 覆盖全部终态字段、JSON 与 MD 双文件纳入 `MultiFileTransaction`。
7. **legacy 示例移出与知识包补强**：旧版 `authors/`、`genres/`、`craft/` 共 20 份完整示例移至 `<BACKUP_DIR>/legacy-v01-examples-20270101`（包内仅留跳转说明）；6 套脱敏 `packs/genres/*/writing.md` 补回可执行方法（保持脱敏）。
8. **评测升级**：36 黄金任务补齐固定夹具与可执行管线 `tests/golden/run_golden_pipeline.py`；3×10 连载模拟升级为真实有状态推进（非空 `causal_edges`、伏笔/关系/资源/钩子债务/实体新增与状态持久化）。
9. **合成示例同步更新**：v0.2.1 更严格的多主体代词检查真实检出了 `examples/synthetic-demo/ch01_draft.md` L13 的“他先蹲到”（前邻同时出现值班员与宋明远），已澄清为“宋明远先蹲到”；并按 `v2.1.0` 重建 `ch01_writer_packet.json`/`.md`（`packet_hash: 0fdf2f0b0e3dae59`，`hash_ok: true`）。

---

## 2. 精确项目口径（程序实测统计）

| 指标 | 实测数值 | 口径说明 |
|---|---|---|
| 业务文件总数 | **174** | 不含 `.git/`、`__pycache__/`、`*.pyc` |
| `SKILL.md` 字符数 | **2,965**（正文 `2,700` / 非空白 `2,676`） | 含 YAML frontmatter 与空白符总字符数 |
| `scripts/lib/` 模块数 | **20**（含 `__init__.py` 为 **21**） | 新增 `reconcile.py` |
| `scripts/` 顶层脚本数 | **9** | `chapterflow.py` + 8 兼容入口 |
| `references/` / `modes/` / `schemas/` / `templates/` | **10 / 6 / 10 / 10** | 按文件计 |
| `packs/` Markdown 文件数 | **33** | `genres` 18 + `mechanisms` 12 + `craft` 3 |
| `examples/synthetic-demo/` 文件数 | **9** | 新增 `ch01_brief.json`，重建 `ch01_writer_packet.*` |
| legacy 跳转目录文件数 | `stages` 7 / `genres` 6 / `authors` 11 / `craft` 3 | 完整旧示例已移出至本地备份 |
| `data/obsidian_vault_cache.json` 状态 | **仍存在于磁盘（79 字节，gitignored）** | v0.2+ 不再读取或写入；保留待作者手工清理 |
| `LICENSE` 状态 | **不存在** | 许可证未定前保持不创建，选项见 [license-options.md](../license-options.md) |
| 统计数据集口径 | **60 条目 / 179,512,438 汉字 / 71,389 章** | 见 [DATA.md](../../DATA.md)；无原始语料/逐章数组，章节合并中位数不可复算 |

---

## 3. 测试命令与真实结果

| 测试项 | 命令 | 真实结果 |
|---|---|---|
| 安全与工程门禁 | `python -m unittest tests/unit/test_safety.py -v` | **24/24 OK**（3.521s，exit 0） |
| 四类缺陷专项回归 | `python -m unittest tests/unit/test_four_defects.py -v` | **29/29 OK**（0.006s，exit 0） |
| 埋雷 vs 干净对抗测试 | `python -m unittest tests/unit/test_adversarial.py -v` | **3/3 OK**（0.006s，exit 0；矩阵见下节） |
| 路由评测（120+20） | `python tests/routing/run_routing_eval.py` | **Skill 140/140 (100.0%) / Mode 140/140 (100.0%) / Schema 93/93 (100.0%) / 权限否定 11/11**（0 失配，exit 0） |
| 上下文/Packet/Manifest | `python -m unittest tests/integration/test_context_and_packet.py -v` | **6/6 OK**（0.026s，exit 0） |
| 3×10 有状态连载模拟 | `python -m unittest tests/integration/test_serial_simulation.py -v` | **3/3 OK**（1.674s，exit 0） |
| 性能基准 | `python -m unittest tests/integration/test_performance.py -v` | **4/4 OK**（6.666s，exit 0；明细见下节） |
| 36 黄金任务夹具管线 | `python tests/golden/run_golden_pipeline.py` | **36/36 夹具合法**（exit 0；LLM 双版本输出未执行，人工盲评 `UNVERIFIED_PENDING_HUMAN_REVIEW`） |
| 合成示范全链路严格门禁 | `python scripts/chapterflow.py check examples/synthetic-demo/ch01_draft.md --causal-graph examples/synthetic-demo/ch01_causal_graph.json --registry examples/synthetic-demo/entity_registry.json --brief examples/synthetic-demo/ch01_brief.json --target 400 --draft-mode --json` | **PASS**（442.49ms，exit 0；8/8 阶段无阻断无复核；`pure_words=410`） |
| 统一评测入口 | `python scripts/chapterflow.py eval --include-perf --json` | **7/7 套件 PASS**（exit 0） |
| 脱敏零污染扫描 | 扫描 `packs/` + `data/mechanism_assets.json`（34 文件 × 46 禁用词） | **0 hits** |
| Writer Packet 终态校验 | `verify_packet_hash` + `validate_instance` | `schema_version=2.1.0`，`packet_hash=0fdf2f0b0e3dae59`，`hash_ok=True`，`rendered_markdown_chars=959` |

### 对抗样本矩阵（合成埋雷 vs 干净对照）
- **样本性质**：`tests/unit/test_adversarial.py` 中 1 篇埋雷合成短章（23 个预期检出埋雷点）与 1 篇干净对照短章（7 项预期零误报负控制），**非真实小说抽样**。
- **检出（TP）**：`23 / 23`
- **漏检（FN）与漏报率（FNR）**：`0 / 23`（`0.0%`；`missed_mines: []`）
- **正确放行（TN）**：`7 / 7`
- **误报（FP）与误报率（FPR）**：`0 / 7`（`0.0%`；`false_positives: []`）

> 警告：在仅含 23 埋雷点 / 7 负控制的合成对抗样章上取得 0%/0%，**仅证明当前实现拦截了已编码的对抗模式**，不代表在未知真实章节上的泛化误差为 0。

### 路由评测指标与分母说明
- **Skill 选择准确率**：`140 / 140 = 100.0%`（120 基础 + 20 对抗合成请求）
- **模式准确率**：`140 / 140 = 100.0%`（120 基础 + 20 对抗合成请求）
- **Task Schema 通过率**：`93 / 93 = 100.0%`（分母**仅**为真正生成结构化 `task` 对象的 93 条触发样本；其余 47 条为正确拒触发或交接样本）
- **权限否定检查**：`11 / 11`（验证 `suggested_permissions` 不含被否定的写权限）

### 实测性能与负载说明
| 场景 | 目标 | 实测耗时 | 合成负载与 I/O 明细 |
|---|---|---|---|
| 100 章上下文构建 | `< 2,000ms` | **`68.9ms`** | ~25B/文件，`warm cache=no`，扫描 101 文件 / 读取 140B |
| 1,000 章增量构建 | `< 5,000ms` | **`638.08ms`** | ~25B/文件，`warm cache=yes`，新增 1 文件，扫描 1,002 文件 / 读取 37B |
| 单章严格门禁 | `< 1,000ms` | **`607.8ms`**（独立 CLI 复测 `442.49ms`） | `examples/synthetic-demo/ch01_draft.md`（410 纯字）串联 8 阶 |
| 10,000 篇 Obsidian 笔记 | 不全量读正文 | **`460.16ms`** | 扫描 10,000 元数据文件 / 仅读 **5 篇正文 / 2,700B** |

---

## 4. 未完成项、未验证项与剩余风险

### 未完成 / 暂缓
1. **双版本 LLM 正文生成与人工盲评**：36 黄金任务夹具已就绪，但未调用真实 LLM 生成双版本正文，未填写 `docs/evals/blind-eval-pack/scoring_sheet.csv`（`UNVERIFIED_PENDING_HUMAN_REVIEW`）。
2. **真实语料定向二次蒸馏**：因缺少原始语料及权利依据而合规跳过。
3. **`LICENSE` 创建**：待作者在 MIT / Apache-2.0 间决策（见 [license-options.md](../license-options.md)）。
4. **旧缓存清理与版本提交**：遗留 `data/obsidian_vault_cache.json` 未删除；`v0.2.1` 变更尚未 commit/push。

### 未验证与剩余风险
1. **真实小说写作质量提升幅度未验证**：缺乏人工盲评前，不得宣称逻辑、漏字、比喻或命名错误率在真实连载中已下降。
2. **正则/启发式检出边界**：中文专名提取（尤其 2–3 字新名与罕见姓氏）、隐性比喻/拟人、语法残句、正文↔因果图语义改写对账均可能出现漏报或误报；实际大库（数千字长章）的 FPR/FNR 仍高于合成对照样章。
3. **未来事实过滤未测自由文本路径**：虽已覆盖上述 7 类结构化/命名路径，但任意未结构化日记、自由格式设定段落仍存在语义泄漏可能。
4. **跨平台未验证**：仅在 Windows + Python 3.10 实测，macOS/Linux 未测；真实大库 Obsidian 客户端（`.canvas`/`.base`）未测；无管理员权限下 Windows 符号链接创建测试自动降级为路径逃逸校验。
5. **宿主隔离等级**：单上下文宿主下仅为软隔离，只有宿主提供独立子 Agent 才能实现真隔离。
6. **统计数据源限制**：`data/metrics_52_novels.json` 无原始切分文本与逐章数组，无法复算章节合并中位数或原始权利依据。

---

## 5. 本地备份、检查点与回滚位置
- **v0.1 完整原始备份**：`<BACKUP_DIR>/chapterflow-20270101-103238`（127 总文件 / 47 业务文件 / SHA-256 0 失配）
- **v0.2.0-rc1 完整备份**：`<BACKUP_DIR>/chapterflow-v020-rc1-20270101-110047`（168 业务文件 / SHA-256 0 失配）
- **legacy v0.1 示例归档**：`<BACKUP_DIR>/legacy-v01-examples-20270101`（20 份 `.md`）
- **v0.2.1 最终检查点清单**：`<BACKUP_DIR>/checkpoints/cp-07-v021-final-manifest.json`

### 回滚方法
- **回滚至 v0.2.0-rc1**：
```powershell
Rename-Item '<SKILL_DIR>' '<BACKUP_DIR>/chapterflow-v021-rolledback'
Copy-Item '<BACKUP_DIR>/chapterflow-v020-rc1-20270101-110047' '<SKILL_DIR>' -Recurse
```
- **回滚至 v0.1 原始状态**：改用 `<BACKUP_DIR>/chapterflow-20270101-103238` 覆盖（注意先移开当前目录，勿直接覆盖备份）。
