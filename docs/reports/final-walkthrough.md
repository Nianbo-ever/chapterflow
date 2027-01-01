# ChapterFlow v0.2.4 最终交付 Walkthrough

- **交付日期**：2027-01-01
- **主目录**：`<SKILL_DIR>`
- **当前状态**：`v0.2.4` — 通用误报修复、`regression_v023` 门禁、32 篇隔离外部首次盲测、P1 可信闭环、36 组双版本真实生成与盲评包交付完成，**停在本地待作者审查状态**（未 commit、未 push、未上传同步、未发布、未创建 `LICENSE`）

> **诚实性声明**：
> 1. 原 160 篇语料（v0.2.3 已暴露）在 v0.2.4 修复后已正式改称 **`regression_v023`**，不再称为独立 holdout。
> 2. 全新 32 篇隔离外部语料 `holdout_v024` 在创作前已锁定 4 个规则模块 SHA-256（`docs/audits/v024-frozen-rule-hashes.json`），首次盲测结果如实报告且**未针对 `holdout_v024` 调参**。
> 3. **36 组双版本正文已真实生成并洗牌入包，但人工盲评尚未由人类作者填写（`UNVERIFIED_PENDING_HUMAN_REVIEW`）；在此之前不得宣称主观写作质量已提升。**

---

## 1. 通用误报修复机制（零样本专用停用词）

- **`reconcile.py`（角色签名 + DF 抑制 + 多词共现）**：提取 `entities`/`actions`/`objects`/`exact_phrases` 角色签名，对段落高频背景词（`>= max(3, 25% 段落)`）做 DF 抑制；仅当两个事件的锚点均达 `confidence >= 0.70` 多词共现且非实体锚点互不相交时才触发 `event_order_mismatch`；输出完整 `event_anchors` 证据与置信度；支持无标点长复合短语与数字量词切分。
- **`entities.py`（span 保护 + 语法消歧 + 跨类别碰撞 + 词界污染）**：
  - 增加已登记/已知实体 span 重叠保护（消除 `程知微` 截断与 `站务` 尾字被吞）；
  - 迭代剥离闭合类动词/趋向补语/介词前缀并按运动动词拆出主语人名与机构地点；
  - 对单字后缀 `部`/`站` 实施空间/解剖/动词/岗位语境消歧；移除 `_VERB_OR_ADV_AHEAD` 中易误切人名的单字副词；修复 `"会"` 子串误杀 `"协会/商会/总会"` 的缺陷；补充《百家姓》常见漏收姓氏；
  - 2 字 `edit_distance_1` 仅在同大类实体间报碰撞（消除 `药师`/`药贴`、`门房`/`门牌`、`木匠`/`木料` 跨类别误报）；
  - 2 字及以下污染词要求专名词界语境，并跳过已登记更长实体内部（如 `白沙糖铺` 放行，独立 `白沙` 仍阻断）。

---

## 2. 回归集 `regression_v023`（原 160 篇，已纳入 `eval`）

- **运行器**：[run_regression_v023.py](../../tests/regression_v023/run_regression_v023.py)（默认 `--max-fpr 0.10 --max-fnr 0.05`，超阈值返回 exit 1）
- **报告**：[v024-regression-v023-report.json](../audits/v024-regression-v023-report.json)（原冻结基线报告 `v023-frozen-holdout-report.json` 保留不动）

| 轨道 | 篇数 | TP | FN | TN | FP | FNR | FPR | 定位准确率 | 阴性误报候选 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| logic | 40 | 20 | 0 | 20 | 0 | `0.0%` | `0.0%` | `20/20` | `0` |
| language | 40 | 20 | 0 | 20 | 0 | `0.0%` | `0.0%` | `20/20` | `0` |
| entity | 40 | 20 | 0 | 20 | 0 | `0.0%` | `0.0%` | `20/20` | `0` |
| metaphor | 40 | 20 | 0 | 20 | 0 | `0.0%` | `0.0%` | `20/20` | `0` |

> 注：以上 160 篇属于已暴露的回归集结果，不能当作外部泛化成绩。

---

## 3. 全新外部隔离 32 篇首次盲测（`holdout_v024`，规则冻结未调参）

- **脚本与报告**：[run_holdout_v024.py](../../tests/holdout_v024/run_holdout_v024.py) → [v024-blind-holdout-report.json](../audits/v024-blind-holdout-report.json)
- **冻结哈希**：[v024-frozen-rule-hashes.json](../audits/v024-frozen-rule-hashes.json)（`4/4` 一致）
- **语料来源**：8 个隔离作者子智能体（未读 `scripts/`、`tests/`、`config/`、`docs/`）创作的多题材非模板长章，单篇 `1,606–1,961` 纯汉字，阴性多样化（含日常对话、灾后救援、系统面板、奇幻岩石变身、空间部位词、`沈知微/林静安/陆明冷`、跨类别实体等）。

| 轨道 | 篇数 | TP | FN | TN | FP | FNR | FPR | 定位准确率 | 阴性误报候选总数 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **logic** (`reconcile.py`) | 8 | 3 | 1 | 0 | 4 | `25.0%` | **`100.0%`** | `3/4` | `10` |
| **language** (`language_integrity.py`) | 8 | 4 | 0 | 1 | 3 | `0.0%` | **`75.0%`** | `3/4` | `6` |
| **entity** (`entities.py`) | 8 | 4 | 0 | 3 | 1 | `0.0%` | **`25.0%`** | **`4/4`** | **`1`** |
| **metaphor** (`metaphors.py`) | 8 | 4 | 0 | 2 | 2 | `0.0%` | **`50.0%`** | **`4/4`** | `3` |

### 如实记录的透明说明与未调参短板
- `entity_neg` 前 3 篇高难阴性均为 **0 误报**（`顶部/底部/中部/内部/外部/站岗/站台/沈知微/陆明冷/顾怀安/铁匠+铁皮/书生+书签` 全放行），仅 `h24_entity_neg_04` 误报 `大医院`（1 个候选）。首次运行时 `h24_entity_neg_01..04.meta.json` 采用 `{characters, locations, currencies}` 字段，仅修正了测试驱动 `run_holdout_v024.py` 的元数据适配器，4 个规则文件未改动。
- **`logic`**：暴露中文数字盲区（`十四/九/十五/十二` 未解析为阿拉伯数字，导致 `h24_logic_pos_03` 漏报及 2 处 `event_anchor_not_found`）、短词知识越界误报（`市场部/份单据/那两枚/编号`）、改写版事件误判倒置。
- **`language`**：`pronoun_distance_risk` / `ambiguous_pronoun_multi_actor` 在自然长章偏敏感；1 行系统提示触发 `missing_terminal_punctuation`；`h24_lang_pos_02` 漏定位光杆“把”与缺量词“三旧船桨”。
- **`metaphor`**：1 处合理比喻与奇幻真实变身均为 `TN=0`；2 篇长章因恰好 `2/1929=1.04` 与 `2/1961=1.02` 略超 `1.0/千字` 阈值触发误报。

---

## 4. P1 可信闭环升级

1. **宿主审批密钥隔离**：`state.py` 新增 `CHAPTERFLOW_APPROVAL_KEY_FILE`（强制位于 `project_root` 与 `SKILL_DIR` 之外）、拒绝常见弱占位密钥与低熵密钥，并在签名记录写入非敏 `host_approval_binding`（`mode` + 12 位 `key_id` 指纹）。
2. **配置强制 deny 与枚举**：`defaults-config.schema.json` 与 `config.py` 对 `permissions_default_allow`/`deny` 实施 9 scope 枚举、强制默认 deny 集（含 `draft:write`/`obsidian:*`/`chapter:promote`/`project:memory:write`/`external:publish`）与零重叠校验。
3. **Brief 反自我批准**：`consistency.py` 禁止 `brief.allowed_new_entities.approved_names` 批准污染词、`candidate`/`retired` 实体，禁止 `max_major > max_total`，并拦截白名单污染词。
4. **`promote`/`sync` 强制真实 Packet + evidence**：移除可选绕过，均须传入项目内真实 `--packet` 与 `--evidence` 并通过 SHA-256 核验（`sync` 仅在显式 `--allow-unconfirmed-proposal` 时允许未确认提案标记）。
5. **路由对象级作用域与复合阶段**：`router.py` 新增 `scoped_constraints` 与分阶段 `stage_plan`（如“第3章不要写正文只出细纲，但第4章可以写草稿”精确隔离每章权限）。
6. **未来风险原文隔离**：`chapter_utils.py` 新增 `quarantine_unstructured_future_risks`，`write` 模式将未结构化剧透行及缩进续行替换为 `[已隔离未来风险原文，待人工核查]`，风险数组仅记录线索词与 SHA-256 前缀，不再回显原文。

---

## 5. 36 组双版本真实生成与盲评校验

- **双版本生成**：12 个隔离写手子智能体完成全部 `G01`–`G36` × `{v01 baseline, v02 Writer Packet}` = **72 章真实正文**，存放于 `<BACKUP_DIR>/blind-eval-v024/{v01,v02}/`。
- **随机盲评包**：`run_golden_pipeline.py` 使用 `secrets.SystemRandom()` 洗牌生成 `<BACKUP_DIR>/blind-eval-v024/blind_pack/`（`A/`、`B/` 与 72 行空 `scoring_sheet.csv`），映射独立封存于 `<BACKUP_DIR>/blind-eval-v024/sealed_mapping/mapping_hidden.json`。
- **盲评校验升级**：`--summarize-scores` 在缺失/损坏/缺项 `--mapping` 时硬失败（`INVALID_MAPPING`），核验全表 `36×2=72` 完整度与防重复评分，并严格校验所有计数字段为非负整数且 `excess_metaphor_count <= metaphor_count`。
- **自动化门禁对比诊断（非人工盲评，不可替代人工打分）**：

| 指标（36 章汇总） | `v01` (baseline) | `v02` (Writer Packet) |
|---|---:|---:|
| 初稿字数达标 `[0.9×, 1.15×]` | `18/36` | `36/36` |
| `reconcile` 阻断 / 待复核候选 | `1` / `393` | `0` / `225` |
| `entity` 阻断 / 未登记候选 | `0` / `252` | `0` / `134` |
| `language` 确定性 / 语义候选 | `44` / `129` | `0` / `25` |
| `metaphor` 显性总数 / 警告总数 | `122` / `46` | `14` / `2` |

> **状态**：`human_blind_eval_status = UNVERIFIED_PENDING_HUMAN_REVIEW`（72 行评分表为空）。

---

## 6. 备份与回滚

- **v0.2.3 修改前完整备份**（180 业务文件，SHA-256 0 失配）：`<BACKUP_DIR>/chapterflow-v023-20270101-123926`
- **v0.2.4 最终检查点清单**：`<BACKUP_DIR>/checkpoints/cp-10-v024-final-manifest.json`
- **回滚至 v0.2.3（PowerShell）**：
```powershell
Rename-Item '<SKILL_DIR>' '<BACKUP_DIR>/chapterflow-v024-rolledback'
Copy-Item '<BACKUP_DIR>/chapterflow-v023-20270101-123926' '<SKILL_DIR>' -Recurse
```
