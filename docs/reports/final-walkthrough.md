# ChapterFlow v0.2.3 最终交付 Walkthrough

- **交付日期**：2027-01-01
- **主目录**：`<SKILL_DIR>`
- **当前状态**：`v0.2.3` — 冻结规则长篇盲测基线、可信 HMAC 审批、最小权限与盲评隔离管线完成，**停在本地待作者审查状态**（未 commit、未 push、未上传同步、未发布、未创建 `LICENSE`）

> **诚实性声明**：
> 1. 4 个规则模块（`entities.py`、`language_integrity.py`、`metaphors.py`、`reconcile.py`）在本轮盲测与工程收口全程保持 **SHA-256 冻结未修改**，未针对已暴露样本调参。
> 2. **未完成 36 黄金任务真实双版本 LLM 正文生成与人工盲评前，不得宣称真实写作质量或四类错误率已下降。**
> 3. 旧 `tests/unit/test_holdout.py`（17 篇）因曾在 v0.2.2 依据结果修过规则，现明确降级为 **regression** 回归集，不再称独立 holdout。

---

## 1. 冻结规则 160 篇长篇首次盲测结果（原始真实报告）

- **脚本与数据**：[run_frozen_holdout_v023.py](../../tests/holdout_v023/run_frozen_holdout_v023.py) → [v023-frozen-holdout-report.json](../audits/v023-frozen-holdout-report.json)
- **冻结哈希校验**：[v023-frozen-rule-hashes.json](../audits/v023-frozen-rule-hashes.json) → `frozen_ok: true`
- **样本规模**：4 条线 ×（20 阳性多缺陷共现 + 20 阴性硬负控制）= **160 篇**（单篇 `1,604–1,697` 纯字；固定语料种子 `20270101`；样本性质为**合成填充长章 + 注入缺陷**，仍非人类作家真实连载抽样）

| 轨道 | 篇数 | TP | FN | TN | FP | FNR (漏报率) | FPR (误报率) | 定位准确率 | 阴性样本误报候选总数 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **logic** (`reconcile.py`) | 40 | 20 | 0 | 0 | **20** | `0.0%` | **`100.0%`** | `20/20` | `20` |
| **language** (`language_integrity.py`) | 40 | 20 | 0 | 20 | 0 | `0.0%` | `0.0%` | `20/20` | `0` |
| **entity** (`entities.py`) | 40 | 20 | 0 | 0 | **20** | `0.0%` | **`100.0%`** | **`18/20`** | `24` |
| **metaphor** (`metaphors.py`) | 40 | 20 | 0 | 20 | 0 | `0.0%` | `0.0%` | `20/20` | `0` |

### 首次盲测暴露的真实系统性缺陷（冻结保留、未偷修）
1. **`reconcile.py`（logic 20/20 阴性误报）**：全部 20 个阴性误报均触发 `event_order_mismatch`。原因是在 1,600 字长章中，填充段偶然命中了后续事件描述里的通用词锚点，导致事件倒置启发式误报。
2. **`entities.py`（entity 20/20 阴性误报 + 2 处定位漏报）**：
   - 阴性误报唯一候选：`蹲下来查看门框底部`（命中尾字 `部`，出现于全部 20 篇阴性章）、`准备等待站`/`当着站`（角色 `站务` 被误切尾字 `站`）、`程知`（`程知微` 的 `微` 被当成副词提前截断）；另 `entity_neg_03` 地点名 `白沙糖铺` 触发了旧示例污染词 `白沙`（`blocking: 1`）。
   - 阳性定位漏报 2 篇：`entity_pos_08`（`裴长青走进南风书局` 将人名/动词/机构黏连成一串导致精确名匹配失败）、`entity_pos_09`（未命中 `顾长庚`/`灰墙协会`）。
3. **language / metaphor 0%/0% 的诚实边界**：该结果仅说明当前规则在**合成模板填充长章 + 注入缺陷**上未误报/漏报，不代表在真实人类自然长篇上同样为 0%。

---

## 2. v0.2.3 P0/P1 可信审批、输入、权限与隔离升级

1. **Packet & Brief 完整 Schema 与反自批准**：
   - `schemas/writer-packet.schema.json`（`const: "2.2.0"`）补齐 `scene_contracts`、`causal_edges`、`characters`、`world_state`、`new_entity_budget`、`metaphor_budget`、`whitelist`、`source_refs` 完整嵌套 Schema，并强制 `packet_hash` 为完整 **64 位 SHA-256 hex**。
   - `schemas/chapter-brief.schema.json`（`const: "2.2.0"`）强制 `causal_graph_sha256`（64 位 hex）。
   - `scripts/lib/writer_packet.py` 拒绝空预算对象，并**移除 `registered_entities` 对污染词表的自豁免**。
   - `scripts/lib/consistency.py` 校对 `causal_graph_sha256`、场景全字段（`time/location/goal/obstacle/choice/cost`）、因果边 `reason` 以及禁止 Packet 自我批准 `candidate`/`retired`/污染词。
2. **HMAC 签名状态机与统一事务**：
   - `scripts/lib/state.py`（`schema_version: "2.3.0"`）：`approved`/`promoted`/`published` 强制宿主审批密钥（`CHAPTERFLOW_APPROVAL_SECRET` 或 `approval_key` 参数，**绝不硬编码入仓**）生成并校验 **HMAC-SHA256 `state_signature`**；`verify_approved_chapter` 核验签名、`schema_version`、`chapter_number`、完整 `history` 链（必自 `null -> idea`）、`promote_count`、真实 Packet 64 位 SHA-256 与 `evidence_path` SHA-256。
   - `sync_obsidian.py` 双写与 `promote_chapter.py` 状态更新均纳入单个 `MultiFileTransaction`，回滚失败返回 `PARTIAL=5`。
3. **deny-wins 与最小默认权限**：
   - `config/defaults.json` 最小化默认允许为 `context:chat`、`context:project:read`、`project:memory:propose`（`draft:write` 移出默认允许！CLI 写入草稿/packet/state/context `--out` 需显式 `--allow-draft-write`）。
   - `PermissionSet` 实现显式 `denied` 覆盖 `granted`（deny-wins）。
   - 所有库级入口（`build_context`、`write_context_output`、`write_packet_pair`、`build_next_chapter_state`、`save_chapter_state`、`resolve_vault_for_operation`、`prepare_auto_asset_upsert`）在 `permissions=None` 时硬拒（`ScopeDeniedError`）。
4. **路由与未来隔离升级**：
   - `router.py`：即使显式提及 `ChapterFlow`，“只润色不改剧情”仍交接 `humanizer-zh`；支持双重否定归一、肯定子句覆盖、`pipeline_stages` 多阶段列表。
   - `chapter_utils.py` / `context_builder.py`：支持无标签范围（`3-12`）、`endChapter`、非标题缩进多行未来块过滤；`write` 模式新增 `unstructured_future_risk_hints`（`REVIEW_REQUIRED`）提示未结构化剧透风险线索，不再静默放行。
5. **去同构 36 黄金任务与盲评管线**：
   - `golden_tasks_36.json` 去同构为 1/2/3/4 场景分布（`{1: 6, 2: 12, 3: 12, 4: 6}`）与 6 类冲突/知识差/资源机制，全部通过四 Schema 与 64 位 hash 校验。
   - `run_golden_pipeline.py` 改用 `secrets.SystemRandom()` 不可预测随机、强制 `--mapping-out` 独立于 `--blind-out-dir` 之外、预检全量 36 对样本防半成品、校验评分完整性与范围、支持多评审一致性与 `NEEDS_ARBITRATION`；空评分表维持 `UNVERIFIED_PENDING_HUMAN_REVIEW`。

---

## 3. 自动化测试命令与真实结果

| 检查项 | 命令 | 结果 |
|---|---|---|
| 规则冻结 SHA-256 校验 | `verify_frozen_hashes()`（4 规则文件） | **OK（4/4 完全一致）** |
| 安全与绕过回归 | `python tests/unit/test_safety.py -v` | **37/37 OK**（7.349s，exit 0） |
| 统一 9 套件评测 | `python scripts/chapterflow.py eval --include-perf --json` | **9/9 PASS**（exit 0） |
| 四类缺陷专项 | `tests/unit/test_four_defects.py` | **29/29 OK**（0.007s） |
| 埋雷对抗 | `tests/unit/test_adversarial.py` | **3/3 OK**（`TP=23/FN=0/TN=7/FP=0`） |
| 旧版 regression（降级） | `tests/unit/test_holdout.py` | **4/4 OK**（regression，**非独立 holdout**） |
| 路由总评 | `tests/routing/run_routing_eval.py` | Skill **140/140** / Mode **140/140** / Schema **93/93** / 权限否定 **11/11** |
| 上下文/Packet/Manifest | `tests/integration/test_context_and_packet.py` | **6/6 OK**（0.059s） |
| 3×10 有状态管道模拟 | `tests/integration/test_serial_simulation.py` | **3/3 OK**（4.455s） |
| 去同构 36 黄金任务四 Schema | `tests/golden/run_golden_pipeline.py` | **36/36 合法**（`distinct_scene_counts=[1,2,3,4]`，`UNVERIFIED_PENDING_HUMAN_REVIEW`） |
| 性能基准 | `tests/integration/test_performance.py` | **4/4 OK**（100章 `110.75ms` / 1000章增量 `1546.57ms` / 单章门禁 `734.8ms` / 10,000笔记 `1326.53ms` 仅读 5 篇/2,700B） |
| Demo 五件套严格门禁 | `chapterflow.py check examples/synthetic-demo/ch01_draft.md ... --brief ... --packet ... --chapter 1 --target 400 --draft-mode --json` | **PASS**（549.5ms，exit 0） |
| 160 篇冻结长篇盲测 | `python tests/holdout_v023/run_frozen_holdout_v023.py` | **执行完成并如实记录**（见第 1 节） |

---

## 4. 未完成项、未验证项与备份/回滚
- **未完成 / 未验证**：
  - 36 黄金任务真实双版本 LLM 正文未生成，人工盲评表未填写（`UNVERIFIED_PENDING_HUMAN_REVIEW`），**不得宣称写作质量已提升**。
  - 160 篇盲测暴露的 `reconcile.py` 与 `entities.py` 系统性误报按冻结原则留待作者审阅后修规则（修后原 160 篇须改称 `regression_v023`）。
  - `LICENSE` 未创建；本地忽略文件 `data/obsidian_vault_cache.json`（79B，gitignored，不在可拉取快照内）待作者手工清理。
  - 跨平台（macOS/Linux）、真实 Obsidian 大库、自由格式语义级剧透仍未实测。
- **备份与检查点**：
  - v0.2.2 完整备份：`<BACKUP_DIR>/chapterflow-v022-20270101-122432`（177 业务文件，SHA-256 0 失配）
  - v0.2.3 最终检查点清单：`<BACKUP_DIR>/checkpoints/cp-09-v023-final-manifest.json`
- **回滚至 v0.2.2**：
```powershell
Rename-Item '<SKILL_DIR>' '<BACKUP_DIR>/chapterflow-v023-rolledback'
Copy-Item '<BACKUP_DIR>/chapterflow-v022-20270101-122432' '<SKILL_DIR>' -Recurse
```
