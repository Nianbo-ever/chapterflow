# Changelog

## [0.2.1] - 2027-01-01
### Added
- **正文↔因果图对账**（`scripts/lib/reconcile.py`，`1b_reconcile` 阶段）：核对场景参与者、关键事件顺序（仅用非前序共享词做倒置检查，全锚点做存在检查）、知识盲区泄露候选、章节终局资源结算、未登记实体交叉提示以及未声明关键道具/规则候选；不可确定性裁决项输出为 `candidates_for_logic_auditor`（`REVIEW_REQUIRED`），绝不伪装为 `PASS`。
- **系统化污染禁用表 SSOT**（`config/example_pollution_blocklist.json`）：集中维护旧示例人名、机构地点、道具货币、口头禅桥段与标志意象（46 词项）。
- **埋雷 vs 干净对照对抗测试**（`tests/unit/test_adversarial.py`）与 **20 条路由对抗用例**（`tests/routing/routing_cases_adversarial.json`）。
- **可执行黄金任务夹具管线**（`tests/golden/run_golden_pipeline.py`）及全 36 项任务夹具（前情/角色状态/因果图/registry/Prompt/期望行为/评分量表）；人工盲评仍标为 `UNVERIFIED_PENDING_HUMAN_REVIEW`。
- **合成示例 `examples/synthetic-demo/ch01_brief.json`**；并重生成 `ch01_writer_packet.json`/`.md`（`schema_version: 2.1.0`、`packet_hash` 覆盖全部终态字段）。

### Changed
- **统一检查默认 `strict=True`**：缺少因果图、实体注册表或 Brief/Packet 时显式失败并列明缺失门禁；提供显式 `--allow-missing-gates` 诊断模式并输出 `INCOMPLETE_DIAGNOSTIC`。
- **实体治理接通 `--brief`/`--packet`**：强制尊重 `status`（仅 `approved` 与本章预批准可直接使用，`candidate`/`retired` 报警）；修复“顾长夜”被截断为“顾长”及人名黏连介词问题；增强组织/地点/能力/道具/术语候选召回。
- **比喻门禁接通 Writer Packet**：支持按比喻跨度精确白名单豁免（要求非空 `reason`，不豁免整行）、禁用来源域、短章收紧预算（`short_chapter_word_threshold` / `short_chapter_max_explicit`）、隐性比喻/拟人/意象堆叠候选。
- **语言完整性扩充对抗规则与负控制**：覆盖“因为，所以他只能点头。”、“把东西递过去。”、对话残句、缺否定词/量词/连接词、主宾错位与指代不清；放行合法 `？！`/`！？`、系统面板、口语省略与短促定格。修复 `"" in "..."` 空串判断与“时钟嘀嗒”/“看向顾长夜”演员识别问题。
- **路由输出改名与否定约束**：输出字段改为 `suggested_permissions`（附 `authorization_status: NOT_GRANTED_ADVISORY_ONLY`，仅作建议非授权）；修复“先别写正文，给我三个方向”（→ `conceive`）、“只润色不改剧情”（→ `humanizer-zh`）、“不要回写 Obsidian/不要定稿”（禁写权限）；`task_schema_pass_rate` 分母修正为仅统计真正生成 `task` 的样本（`93/93`）。
- **安全闭环**：所有写入口统一外部根边界校验（禁止目录自证合法），`context --out` 默认限制 `drafts/`，`init --force` 需 `--allow-overwrite`；`config/defaults.json` 作为唯一事实源（损坏硬失败）；未来事实隔离按 `conceive` vs `write` 区分并覆盖 Obsidian 文件名/相对路径与伏笔回收窗口等已测路径；章节状态持久化至 `drafts/.state/chXX_state.json` 并由 `promote`/`sync` 校验审批状态与 `draft_hash`；每次 CLI 运行持久化脱敏 Run Manifest 至系统缓存目录（`--dry-run` 不写盘）；`argparse` 与委托脚本统一输出稳定 JSON 错误与退出码，`PARTIAL`（`exit=5`）报告已写/未写/恢复路径。
- **Writer Packet 强化**：递归嵌套污染扫描、完整 JSON + Markdown 双预算、`packet_hash` 覆盖全部终态字段、JSON/MD 双文件纳入 `MultiFileTransaction`。
- **内容与示例隔离**：将旧版 `authors/`、`genres/`、`craft/` 20 份完整示例移出可加载包至作者本地备份，包内仅保留跳转说明；补齐 6 套脱敏 `packs/genres/*/writing.md` 可执行方法；3×10 连载模拟升级为真实有状态推进（非空 `causal_edges`、伏笔埋设/偿还、关系/资源/钩子债务、实体新增与状态持久化）。
- **合成示例微调**：`examples/synthetic-demo/ch01_draft.md` L13 将“他先蹲到”澄清为“宋明远先蹲到”（因 v0.2.1 加强了多主体代词歧义提醒并实际检出了该句）。

### Fixed
- 修复 `language_integrity.py` 编辑导致的缩进错误、`prev_ch` 空串命中 `"上下里外前后"` 的 bug、“时钟嘀嗒”误判人物及“看向顾长夜”误吞“向”字的问题。
- 修复 `reconcile.py` 在存在检查阶段过滤前序共有词导致 `direct_consequence` 误报 `event_anchor_not_found` 的问题。
- 修正报告口径：明确区分 `SKILL.md` 总字符数与正文字符数、`scripts/lib/` 模块数（20，含 `__init__.py` 为 21）、总业务文件数（174）、路由 Schema 分母（93）、性能测试负载与 `data/obsidian_vault_cache.json` 遗留状态（79 字节，v0.2+ 停用）。

## [0.2.0-rc1] - 2027-01-01
### Added
- 四层架构：`config/`、`references/`（10 份规范）、`modes/`（6 份模式）、`packs/`（脱敏题材/机制/技法包）、`schemas/`（10 份 JSON Schema）、`scripts/lib/` 模块库与统一 CLI `scripts/chapterflow.py`。
- **安全底座**：严格读错误处理、同目录临时文件+fsync+备份原子写入、多文件预检事务与回滚、符号链接拒绝、`--out` 路径边界校验、Obsidian 读写默认关闭且分权、SHA-256 防伪 Markdown 同步块、系统外置本地缓存、零副作用 `--dry-run`、标准化退出码（`0/1/2/3/4/5/10`）。
- **四类核心质量修复基础设施**：因果图与 15 项逻辑门禁、实体注册表与命名风格治理（漂移/示例污染/候选置信度/同音近形碰撞/新增预算）、显性比喻预算与混合来源域检查、语言完整性检查（标点配对/混用/缺失/重复与残句/缺主宾/指代/说话人候选）。
- **治理与文档**：`DATA.md` 实时复算口径（60 条目 / 179,512,438 汉字 / 71,389 章）、`NOTICE.md`、`SECURITY.md`、`CONTRIBUTING.md`、许可证对比说明、升级与回滚指南、二次蒸馏试点方案（真实语料因缺权利依据已跳过）、Issue/PR 模板、合成示例项目与盲评包。
- **评测套件**：安全单测、120 条路由评测、上下文/Packet 隔离评测、36 黄金任务规范、3×10 长程连载模拟、四类缺陷专项回归与性能测试。

### Changed
- 收窄 `SKILL.md` 触发描述与入口篇幅（优先分流至 `chinese-novelist` / `novel-control-station` / `humanizer-zh`）。
- “近 3 章意象冷却”降级为“高辨识度意象重复风险提示”，不再强迫生造新意象。
- 字数策略调整为初稿允许 `+15%` 缓冲，且字数门禁排在逻辑与语言完整性之后。
- 题材包拆分为 `planning.md / writing.md / review.md`；作者包机制化并脱敏。

### Fixed
- 修复 `safe_read` 静默返回空串、`ch-3` 负号吞噬、`target_chapter<=0` 放行、多处未来事实泄漏、`upsert_section` 可伪造覆盖、`sync_obsidian` 跳过返回 0、`build_context --out` 路径逃逸与临时测试路径泄漏进 Skill 缓存目录等 12 项缺陷。

### Deprecated
- 旧 `stages/`、`genres/`、`authors/`、`craft/` 路径保留为兼容入口一版。
- `data/obsidian_vault_cache.json` 不再读写（旧泄漏缓存文件保留待作者手工清理）。
