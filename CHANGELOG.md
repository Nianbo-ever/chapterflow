# Changelog

## [0.5.0] - 2027-01-02 — 完整蒸馏管线、结构化单一事实源、自动组装包、硬门控与 A/B/C 盲测

### 十三项核心升级
- **任务一·数据链路与分布指纹修复**：统一 `templates/memory-delta.md` 与 `scripts/merge_memory.py` 表格解析与主键幂等更新（重复合并无重复行）；`ledger/` 模板示例行移入 HTML 注释杜绝假遗忘提醒；`scripts/style_fingerprint.py` 移除高频词，改用 P10–P90 分布区间与句法节奏指标（落出区间外才提醒）；`SKILL.md` 恢复负面触发词。
- **任务二·市场层 `market/`**：新增榜单快照、题材趋势卡、选题决策表三件套，接入 `modes/conceive.md`「开书前扫榜」路径。
- **任务三·冷启动与作者画像**：新增跨项目 `templates/author-profile.md`；`modes/conceive.md` 新增三层递进冷启动问答，自动继承已存偏好并直接落盘 `book-card.md` 与 `character-card.md`。
- **任务四·去 AI 味结构招式扩充**：`scripts/lint_prose.py` 新增 `SYNONYM_TRIAD`（同义三层复述）、`OFFICIALESE_DIALECTIC`（公文辩证腔）、`EMOTION_TELLING`（情绪总结贴标签）三类软警告，保持与硬失败及删除比例保护分级。
- **任务五·结构化状态与单一事实源**：新增 `state/story_state.json`（四层：世界事实、人物状态、人物信念 `knows/unknowns/misbeliefs`、开放承诺 + 资源）与 `templates/story-state-schema.md`、`ledger/beliefs.md`；经 `--confirm` 入账并确定性投影生成 `ledger/*.md`，新增 `query-belief` 查询接口。
- **任务六·完整蒸馏管线（6.1–6.6）**：新增 `distill/EXTRACT_PROTOCOL.md`、`scripts/distill_extract.py`、`scripts/distill_aggregate.py`（含成卡硬门槛：≥3 章或 ≥2 本书、禁纯形容词卡）、零依赖 BM25 `scripts/pattern_index.py`、留出验证 `scripts/distill_validate.py`（命中率 vs 随机基线，不达标自动降级为 `observe`）。
- **任务七·组装层 `scripts/assemble_pack.py`**：自动组装 ≤6000 字正向执笔包（上章结尾 800–1200 + 台账投影 + BM25 模式卡 + MMR 锚段 + 题材卡 + 场景卡 + 正向清单），超限按优先级裁剪并在包头标注来源与裁剪详情，硬隔离 `review.md`/`mistake-log.md`；完成四个决策点接线。
- **任务八·改稿回流闭环**：新增 `scripts/feedback_loop.py`，累计改稿 ≥3 章或单章改动率 ≥15% 自动生成回流草案，仅经 `--confirm` 增量修订 `distill/author/style-card.md` 并递增版本号保留历史记录。
- **任务九·三处硬门控**：新增 `scripts/gate_check.py` 与 `.chapterflow/state.json`，强制拦截未确认场景卡进执笔、未 PASS 生成 delta、未确认 delta 合并三处跳步（`exit 4`）。
- **任务十·能力卡升级**：升级 `cards/concept-budget.md` 与 `cards/reader-test.md`（独立冷读代理三维度带定位操作规程），保持统一四段式。
- **任务十一·平台包扩充**：新增 `packs/platform-tomato.md`（1033 字）、`packs/platform-qidian.md`（1099 字）、`packs/platform-jjwxc.md`（1102 字），统一五段结构各含 2 个原创微例句。
- **任务十二·评测一键化**：新增 `scripts/eval_run.py`，一键组装 A（裸场景卡）/ B（+模式卡）/ C（完整包）三组盲化执笔包与客观指标表（主观分强制留空 `TBD`），升级 `eval/README.md` 纳入三组归因与留出验证栏。
- **任务十三·溯源与实测口径对齐**：新增 `docs/REFERENCES.md` 登记全部 8 个开源参考来源与独立实现差异；全量测试升级至 **19/19 通过**，文档口径与磁盘实测（69 文件、`SKILL.md` 26 行 / 1,901 字符）自动校验一致。

## [0.4.0] - 2027-01-02 — 商业闭环、正向执笔包、样本蒸馏与全量脚本修复
- 确立点开率 × 完读率 × 追读率商业责任制，升级正向执笔包、9 张能力卡、6 份五段深度题材卡、台账与 5 个核心脚本全量修复（13/13 测试通过）。

## [0.3.1] - 2027-01-02 — 证据闭环、未来泄漏修复与三问精简版
- 行级未来泄漏全覆盖、边界写死、轻量追读判据与三问精简去重。
