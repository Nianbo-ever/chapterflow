# ChapterFlow v0.1 质量与工程根因诊断报告

- **审计日期**：2027-01-01
- **审计对象**：`<SKILL_DIR>`（v0.1，git commit `3e7afe5`，含本地未提交变更 `data/metrics_52_novels.json`）
- **备份快照**：`<BACKUP_DIR>/chapterflow-20270101-103238`（127 总文件 / 47 业务文件，SHA-256 0 失配）
- **次要候选（仅记录，不修改）**：`<SECONDARY_CANDIDATE>/chapterflow-director`（评分 63）
- **审计方式**：只读静态审计 + 隔离临时目录合成样本复现（未使用真实稿件与真实 Obsidian Vault）

---

## 一、证据等级说明

本报告严格区分三类结论：
1. **[已复现事实]**：通过脚本运行或文件检查直接实测确认，可随时重复验证。
2. **[有代码/文档证据的推断]**：存在明确文件与行号指令/实现证据，合理解释四类缺陷，但尚未通过独立盲评量化因果贡献度。
3. **[待实验验证假设]**：需要旧版 vs 新版对照盲评或受控消融实验才能证明效应大小。

---

## 二、当前目录、路由、脚本与资产盘点

- **总计 47 个业务文件**：
  - 入口：`SKILL.md`（8,829 字符，含路由、6 题材、11 作者大表、资产命令与全部流程说明）、`README.md`（2,035 字符）、`.gitignore`
  - 阶段手册（`stages/`，7 份）：`conceive.md`、`plan.md`、`write.md`、`review.md`、`deslop.md`、`serial-memory.md`、`obsidian-context.md`
  - 题材包（`genres/`，6 份）：`cyberpunk-scifi.md`（3,167 字符）、`apocalypse-survival.md`（4,512 字符）、`general-tomato.md`、`mystery-rules.md`、`romance-emotion.md`、`urban-system.md`
  - 作者包（`authors/`，11 份）：`zhouzi`、`sanjiu`、`maibao`、`wuzei`、`huwei`、`shachong`、`foqian`、`zhangxiaohua`、`sanfeng`、`jiangnan`、`liuanhuayouming`（共约 17,950 字符）
  - 技法库（`craft/`，3 份）：`opening-and-foreshadowing.md`、`hooks-and-pacing.md`、`style-and-dialogue.md`
  - 模板（`templates/`，6 份）：`arc-conception.md`、`chapter-brief.md`、`chapter-report.md`、`memory-setting.md`、`memory-ledger.md`、`memory-summaries.md`
  - 数据（`data/`，3 份）：`metrics_52_novels.json`（**实测 60 条记录 / 179,512,438 汉字 / 71,389 章**）、`author_assets.json`（40 条）、`obsidian_vault_cache.json`（**已泄漏临时测试路径**）
  - 脚本（`scripts/`，8 份）：`build_context.py`（1,751 行）、`lint_prose.py`（742 行）、`query_benchmarks.py`（649 行）、`promote_chapter.py`（469 行）、`sync_obsidian.py`（313 行）、`count_words.py`（201 行）、`check_chapter.py`（151 行）、`init_memory.py`（95 行）

### 数据口径冲突 **[已复现事实]**
| 位置 | 宣称口径 | 实际 `data/metrics_52_novels.json` |
|---|---|---|
| `SKILL.md:3,7`、`README.md:11` | 56 部 / 1.63 亿汉字 / 64,000+ 章 / 11 位作者 | **60 条条目 / 179,512,438 汉字 / 71,389 章** |
| `craft/hooks-and-pacing.md:3`、`craft/style-and-dialogue.md:3`、`check_chapter.py:8,53`、`query_benchmarks.py:2` | 52 部 / 1.59 亿字 / 62,838 章 | 同上（60 条条目，其中含 `龙族1/2/3` 分卷 3 条及 `开局地摊卖大力` 等 4 本未归入 `GROUPS`） |
| `check_chapter.py:8`、`stages/review.md:14`、`templates/memory-setting.md:9` | 9 位作者 / 至多 1 位 | `authors/` 与 `AUTHORS` 实际有 11 位且支持多作者混搭 |

---

## 三、现行 Write-Flow 全链路审计

```text
用户请求
  → SKILL.md 宽泛触发（含泛化的“写网文/续写/润色/玩梗/作者风格”）
  → Step 1: build_context.py（默认自动探测 Obsidian 并写缓存至 data/obsidian_vault_cache.json）
            + stages/conceive.md + stages/plan.md + genres/*.md + obsidian-context.md
            → 压缩为 ≤500 字 drafts/<章>_brief.md（四拍骨架）
  → Step 2: 同一对话上下文切换视角，读 stages/write.md + genres/*.md(含具体示例) + brief
            → 写 drafts/<章>.md
  → Step 3: check_chapter.py（count_words + lint_prose + query_benchmarks）
            + 同模型按 stages/review.md “假装陌生读者”三轨自审
            + 必要时 stages/deslop.md
  → Step 4: 写 6 行记忆增量 drafts/<章>_report.md
            + --sync-obsidian 自动回写 <Vault>/ChapterFlow自动资产/
```

---

## 四、十项已知嫌疑逐条核验证据

### 1. 目标层级倒置 **[有代码/文档证据的推断]**
- **证据**：
  - `SKILL.md:8-10` 强调“少一点防呆禁令，多一点活人网感”。
  - `stages/write.md:8-10` 强制“均段 22–33 字、近 8 成段落 ≤40 字、10–25 字段评锚点、章末 ≤25 字”。
  - `scripts/check_chapter.py` 串联字数、AI 味词表、文风指纹（`! / ? / …… / ——`），对**逻辑因果、句子完整性、新实体治理、比喻预算**零硬门禁。
- **影响**：确定性反馈信号全部压向节奏/排版/去套话，而逻辑、完整句、比喻、命名全靠模型“自觉”。

### 2. Brief 信息严重不足（≤500 字上限） **[已复现事实 + 推断]**
- **证据**：
  - `stages/plan.md:12`：“单章骨架细纲严格控制在 300–500 字以内”。
  - `templates/chapter-brief.md:1-21` 只有“起手/拉扯/掀牌/余波”四拍字段，缺少显式因果边（`because/enables/prevents/...`）、时间/空间坐标、资源/道具账本、伤势连续性、人物知识边界、允许新增实体预算与比喻预算。
- **影响**：写手只能临场补完“谁为什么知道、道具哪来的、对手为何不反制”，逻辑漏洞在执笔阶段高频产生。

### 3. 上下文污染与假隔离 **[有代码/文档证据的推断]**
- **证据**：
  - `SKILL.md:84-85` 要求同一 Agent 在 Step 1 读 `build_context.py`、Obsidian 笔记、作者切片、题材全包后，在 Step 2 “严格切换作家视角，仅携带……”。
  - 同一上下文窗口内，未选方案、原始笔记片段、示例人名和审稿红线仍客观存在于模型注意力中；缺乏独立的 `writer-packet` JSON/MD 数据合同与隔离子 Agent 约束。

### 4. 新鲜度压力迫使模型不断编造意象与名字 **[有代码/文档证据的推断]**
- **证据**：
  - `templates/memory-ledger.md:19`：“近 3 章内已经用过的高辨识度意象、感官比喻、招牌情绪短语……3 章内禁止重复使用，逼自己换新鲜细节。”
  - `stages/conceive.md:43`、“严格绕开”；`stages/write.md:17`：“同一情绪短语 3 章内不反复复用，换贴合现场的新表达”。
  - `scripts/lint_prose.py:571-583` 将意象冷却复读直接判为 `REVIEW_REQUIRED`，在 `--strict` 下阻断。
- **影响**：本意是防复读，但在缺乏比喻预算时，叠加段评金句要求，反而把模型逼向频繁发明新喻体与新名目。

### 5. 短句、段评与字数压力诱发漏字与残句 **[有代码/文档证据的推断]**
- **证据**：
  - `stages/write.md:8-10`（均段 22–33 字、10–25 字锚点、章末 ≤25 字）；`genres/apocalypse-survival.md:47`（均段 20–26 字、短段 ≥82%）。
  - `scripts/count_words.py:114-122` 目标 `2000 ± 10%`（默认上限 2200，无初稿缓冲策略）；`stages/write.md:40` 缩字指令只说“净删重复解释、无效过渡句”，未禁止删除主语、宾语、连接词与因果桥梁。
  - `scripts/lint_prose.py` 没有任何残句、缺主语/宾语/连接词、代词指代或重复字词检查。

### 6. 命名只有事后漂移锁定，没有事前治理 **[已复现事实]**
- **证据**：
  - `scripts/lint_prose.py:349-363` 仅从 `memory/setting.md` 的禁用别名列检查**已登记词**的别名漂移；对**正文新发明实体**完全失明。
  - `templates/chapter-report.md:18` 仅在写完后列出“新增具名元素”，没有事前实体注册表、每章新增预算、身份称呼优先规则、首次出现解释要求、同音近形碰撞检测或未登记实体阻断。
  - 合成样本 `ch02_flawed.md` 随手引入 `林知夏 / 陈野 / 赵老三 / 王麻子 / 李二狗 / 星穹熔核证` 6 个未登记实体，`lint_prose.py` 报告 **0 条告警**。

### 7. 比喻完全没有功能预算与检测 **[已复现事实]**
- **证据**：
  - 全库检索显示仅 `stages/deslop.md:39` 与 `templates/memory-ledger.md:19` 零星提及“比喻”，无预算、无来源域约束、无五项功能检验、无相邻段落连用限制。
  - 合成样本 `ch02_flawed.md` 在 206 纯字内含 **7 处显性比喻标记（34.0/千字）**，含混合来源域（潮水/利刃/深渊/火山/风暴/溺水浮木/重锤），`lint_prose.py` 报告 **0 条告警**。

### 8. 审稿是同模型自检且脚本盲区巨大 **[已复现事实 + 推断]**
- **证据**：
  - `stages/review.md:3,20,37` 要求“剥离大纲假装陌生读者”，仍由共享同一上下文与假设的同模型执行。
  - 未拆分为独立 Logic / Continuity / Reader / Language / Style 五轨，也未规定修复顺序与最大自动修复轮数。
  - 合成样本含“未卜先知、凭空多出钥匙、币种矛盾、残句断词”，`lint_prose.py` 输出 `status=PASS, blocking=0, review=0`。

### 9. 记忆有损且草稿自动回写污染风险高 **[已复现事实 + 证据推断]**
- **证据**：
  - `templates/chapter-report.md:15-21` 仅 6 行文本增量，无法结构化保存因果边、知识边界、资源数量与承诺状态。
  - `scripts/check_chapter.py:94-105` 与 `scripts/sync_obsidian.py` 可直接将未转正草稿（`drafts/`）的数据写入 `<Vault>/ChapterFlow自动资产/`；下章 `build_context.py` 默认自动读取该目录，形成未确认草稿反哺后续章节的风险。

### 10. 示例与作者资产污染风险 **[已复现事实]**
- **证据**：
  - `genres/cyberpunk-scifi.md:50-85` 含具体示例人名/地点/道具（`周衍`、`林知夏`、`14号排污井`、`离线磁带`）；
  - `genres/apocalypse-survival.md:62-82` 含 `陈野`、`顾舟`、`锈币`、`4092/8817/1103`；
  - `authors/jiangnan.md:20-30` 含 `楚子航/恺撒/芬格尔`、`门德尔松`、`黄金瞳`、“晚安”；
  - `authors/sanfeng.md:17-31` 与 `craft/style-and-dialogue.md:40-43` 含 `陈书`、`尿素袋`、`0-10-0`、`社恐`、`土特产`、`粉笔`、`校长` 等具体桥段原句。
  - `data/author_assets.json` 经正则初检未含上述标志人名/引号（0/40），但仍需人工复核并统一机制化命名。

---

## 五、已复现的代码安全与工程缺陷清单

| # | 缺陷 | 定位 | 实测复现结果 | 严重级 |
|---|---|---|---|---|
| S1 | `safe_read` 读失败静默返回空串 | `scripts/build_context.py:139-145` | 不存在文件返回 `''`，无错误区分，易被上游当作“空文档”覆盖回写 | 高 |
| S2 | 缓存写回 Skill 文件夹且查探即写副作用 | `scripts/build_context.py:610-620,663,669,679` | 真实发现 `data/obsidian_vault_cache.json` 已残存 `<TEMP_DIR>/vault` | 高 |
| S3 | Obsidian 默认开启且无效显式路径返回 `None` | `scripts/build_context.py:659-670` | 传入不存在 `--obsidian-vault` 不报错直接返回 `None` | 高 |
| S4 | `sync_obsidian.py` 失败/跳过返回退出码 0 | `scripts/sync_obsidian.py:293-305`、`check_chapter.py:104` | Vault 不存在返回 `exit_code=0`；`check_chapter.py` 未检查回写子进程返回码 | 高 |
| S5 | `build_context.py --out` 无输出路径边界校验 | `scripts/build_context.py:1738-1743` | 成功写出到 `<PROJECT_DIR>` 之外（`escaped_exists=True, exit_code=0`） | 高 |
| S6 | 非法章号未被拒绝且负号被吞噬 | `scripts/build_context.py:34,113-124,1699` | `extract_chapter_num('ch-3')` 返回 `3`；`target_chapter=-5` 和 `0` 均被接受 | 高 |
| S7 | 未来事实泄漏覆盖多个上下文源 | `scripts/build_context.py:381,465,863,1155` | `target=3` 时仍读出 `setting.md` 第15章、`ledger.md` 第10章状态与冷却词、`web-novel-assistant` 第12章伏笔与第20章时间线 | 高 |
| S8 | `upsert_section` 标记可伪造、可能覆盖用户手写内容 | `scripts/sync_obsidian.py:114-142` | 含 `%% cf-sync:start/end %%` 的手写段落被直接覆盖（`contains_user_text=False`） | 高 |
| S9 | 全线非原子写入、无多文件预检与回滚 | `build_context.py:1742`、`sync_obsidian.py:141`、`promote_chapter.py:424,433,441` | 直接 `write_text` / `shutil.copy2` | 中高 |
| S10 | 未防符号链接路径逃逸 | 全部脚本 | 无 `is_symlink()` 拒绝检查 | 高 |
| S11 | 无独立权限 scope、无结构化任务与 run manifest | 全局 | 读取/写入/Obsidian 未分权，失败不可追溯恢复 | 中高 |
| S12 | `lint_prose.py` 单体过大且缺少四类质量检查；未配对括号测试虽未崩溃但仅报 `REVIEW_REQUIRED` 且无法定位行号 | `scripts/lint_prose.py:467-513` | `unpaired_quote_or_bracket` 缺少具体未闭合行号提示，且 `re` 构造/特殊字符边界需单测锁定 | 中 |

---

## 六、四类质量问题归因矩阵（模型 vs Skill 设计 vs 确定性校验）

| 缺陷类别 | 模型能力因素 | Skill 设计因素 | 缺失的确定性校验 |
|---|---|---|---|
| **A. 逻辑问题** | 长程一致性与对手最优决策推理不稳定 | Brief ≤500字缺因果图、知识边界与状态账本；同模型自审；草稿反哺记忆 | 无 Schema 校验、无孤儿结果/孤儿行动/知识越界/时间空间资源/未来泄漏检查 |
| **B. 漏字与句子不完整** | 中文生成在强压缩约束下易省略主语/连接词 | 强制 22–33 字极短段、10–25 字锚点、章末 ≤25 字、无缓冲扩缩字规则 | 无残句/缺主宾/缺连接词候选、无重复字词、无缺/重标点、无指代距离与说话人歧义检测 |
| **C. 乱用比喻/意象堆叠** | LLM 倾向用高显著度文学比喻“装文采” | 意象冷却迫使强行换新；无功能预算与五项审查；示例含高密度比喻 | 无显性比喻密度统计、相邻段落比喻连用、同段多比喻与混合来源域标记 |
| **D. 乱起名字/漂移** | LLM 习惯给路人/道具起“显得真实”的专名 | 仅事后漂移表、无事前实体注册与预算；示例/作者资产高显著度污染 | 无未登记实体阻断、无新增预算统计、无同音近形/编辑距离碰撞、无示例污染表校验 |

---

## 七、隔离合成样本复现汇总 **[已复现事实]**

- 样本位置：临时目录隔离构造 `ch02_flawed.md`（206 纯字），故意植入：
  - 逻辑：凭空出现铜钥匙、角色未卜先知、币种 `三百灵晶` vs `两块铜钱` 矛盾；
  - 漏字/残句：`因为，所以。去了地下室。拿了。没说话。`；
  - 比喻：7 处显性比喻标记（34.0/千字），含混合来源域；
  - 命名：6 个新具名实体（`林知夏/陈野/赵老三/王麻子/李二狗/星穹熔核证`）。
- 运行结果（v0.1）：`lint_prose.py` → `status=PASS, blocking=0, review=0`。

---

## 八、风险清单与 v0.2 改造优先级

1. **P0（Milestone 1）**：先修 S1–S12 安全底座（严格读取、原子写入、dry-run 零副作用、Obsidian 默认关与分权、正确退出码、路径与符号链接边界、章号校验、防伪标记、本地缓存外置）。
2. **P0（Milestone 2）**：收窄触发范围、重构四层架构、引入结构化任务/权限/状态机/`run manifest`/上下文预算。
3. **P0（Milestone 3）**：因果图与 6+ 核心 Schema、book contract、章节功能、实体注册表与命名风格卡、同源 JSON+MD `writer packet`、五轨独立审稿。
4. **P0（Milestone 4）**：Language Proofreader、语言完整性检测、比喻预算与检测、意象冷却降级为风险提示、先完整后字数的缓冲策略。
5. **P1（Milestone 5）**：统一数据口径（60 条目 / 1.80 亿字 / 71,389 章，并保留“数据来源待确认”透明标注）、`DATA.md`、作者包机制化、示例脱敏、许可证选项与发布文档。
6. **P1（Milestone 6）**：120 条路由评测、安全门禁全覆盖、上下文评测、36 个黄金任务规范、3×10 章长程模拟、四类缺陷专项、性能测试与盲评包（**未跑人工盲评前绝不宣称小说主观质量已证明提升**）。
