# ChapterFlow v0.2.7

> **版权与分发状态**：**保留所有权利，当前未授权再分发或商用**（详见 [NOTICE.md](NOTICE.md) 与 [docs/license-options.md](docs/license-options.md)）。`data/metrics_52_novels.json` 已降级为**仅本地非商用研究统计参考**（详见 [DATA.md](DATA.md)）。

**这是什么**：面向**番茄小说商业连载节奏**的本地 Agent Skill，采用四层架构（Router → Orchestrator → Knowledge Packs + Logic Drills → Tools），核心工作流为**“三表先行 → 隔离执笔 → 独立五问审稿 → 错题集闭环”**，并附带权限隔离、原子写入与辅助门禁脚本。

**适合谁**：需要强约束章节逻辑、动机、信息边界与情绪起伏，且愿意先填三表再写正文、用独立审稿与错题集迭代的中文连载创作者。

**不适合谁**：普通非番茄中文小说从零创作（优先 `chinese-novelist`）；复杂多线 Canon 跨卷总控（优先 `novel-control-station`）；仅做表层润色不改剧情结构（优先 `humanizer-zh`）；期望全自动批量发书或替代人工审美判断的场景。

---

## 安装路径与兼容性
- 推荐本地安装路径：
  - 通用 / Antigravity / Codex：`~/.agents/skills/chapterflow`（Windows：`%USERPROFILE%\.agents\skills\chapterflow`）
  - 也可放于 `.claude/skills/chapterflow` 或 `.codex/skills/chapterflow`
- 兼容支持读取 `SKILL.md` 并调用本地 Python 3.9+ CLI 的 Agent 宿主；**无外部网络依赖**，缓存仅落盘系统本地缓存目录（如 `%LOCALAPPDATA%/ChapterFlow/cache`），不写回 Skill 目录。

## 3 分钟跑通（零联网、实测校验）
```bash
# 1. 路由解析与结构化任务（含否定句 explicit_denied，exit=0）
python scripts/chapterflow.py route "先别写正文，给我三个番茄末世方向，不要回写 Obsidian" --json

# 2. 三表先行硬校验（完整样本 exit=0；空白模板 exit=1）
python scripts/check_logic_tables.py docs/evals/logic-pilots-v027/03-rule-horror --json

# 3. 合成示例严格门禁检查（实测：1_logic/2_entities/3_language/4_metaphors/5_lint/6_benchmark/7_words 全过；1b_reconcile 诚实报 1 项 REVIEW_REQUIRED，故严格模式返回 exit=1）
python scripts/chapterflow.py check examples/synthetic-demo/ch01_draft.md \
  --causal-graph examples/synthetic-demo/ch01_causal_graph.json \
  --registry examples/synthetic-demo/entity_registry.json \
  --brief examples/synthetic-demo/ch01_brief.json \
  --target 400 --draft-mode --json

# 4. 逻辑训练题库统计与随机抽题（exit=0）
python scripts/draw_logic_drills.py --stats
python scripts/draw_logic_drills.py --count 3 --shuffle-options --hide-answer
```

## 核心工作流：三表先行
1. **反派计划卡**（[templates/antagonist-plan.md](templates/antagonist-plan.md)）：目标、资源、底线、失败条件、每步算计。
2. **信息表**（[templates/information-ledger.md](templates/information-ledger.md)）：谁知/何时知/读者知，硬锁**每章只揭 1 谜、留 2 谜**。
3. **节拍表**（[templates/beat-sheet.md](templates/beat-sheet.md)）：每拍 6 项（目标/动机/知识边界/对方反制/代价/状态变化）+ 四段情绪曲线（压抑→侥幸→恐惧/爆发→钩子）。
4. **脚本硬停校验**：执笔前运行 `python scripts/check_logic_tables.py <章目录>`（或 `chapterflow.py check-tables <章目录>`），缺表/占位符/缺六项直接 `exit=1` 硬停。
5. **隔离执笔 → 独立五问审稿 → AI 标注与原创自检 → 错题集追加**（`logic-drills/mistake-log.md`）。

## 会读写哪些文件与权限边界
- **默认允许**（仅 3 项）：`context:chat`、`context:project:read`、`project:memory:propose`。
- **默认关闭**（6 项）：`draft:write`、`context:obsidian:read`、`project:memory:write`、`chapter:promote`、`obsidian:write`、`external:publish`（永不自动允许）。
- **审批锁**：`CHAPTERFLOW_REQUIRE_KEY_FILE` 默认开启，要求独立于项目与 Skill 目录外的密钥文件（`>=24` 字符）；`sync --allow-unconfirmed-proposal` 要求精确匹配宿主 `CHAPTERFLOW_EXPECTED_SYNC_TOKEN`。
- 详见 [references/permissions.md](references/permissions.md) 与 [SECURITY.md](SECURITY.md)。

## 当前成熟度与诚实限制（v0.2.7）
- **OOD 规则门禁状态**：`holdout_v025`（32 篇冻结盲测）未放宽阈值（`max_fpr=0.50` / `max_fnr=0.25`），其 `logic` 与 `entity` 规则轨因 `FPR=0.75` 已**正式降级标注为 `advisory` 辅助参考**，不得冒充真逻辑裁判。
- **人类盲读未完成**：双版本盲评包（`v0.2.4` 72 章包及 `v0.2.7` 三题材 A/B 包）均保持 `UNVERIFIED_PENDING_HUMAN_REVIEW`，**严禁 AI 代填人工分数**。
- **真实用户验证未执行**：10 人 × 7 天验证方案已就绪（[docs/plans/user-validation-90d.md](docs/plans/user-validation-90d.md)），尚未取得真实外部用户数据，不虚构达标。
- **版权限制**：当前未签入 `LICENSE`，**不可分发/不可商用**；`logic-drills/` 为借用公开数据集结构的原创题库（无原文/译文）。

## 目录结构
- `SKILL.md`：精简入口（路由、预算、硬边界）
- `config/`：默认预算、权限与策略配置（单一事实源）
- `references/`：10 份工程与质量规范（含 `permissions.md`、`state-machine.md` 等）
- `modes/`：6 个按需执行模式（`plan / conceive / write / review / deslop / craft`）
- `logic-drills/`：逻辑训练库（`beat-template.md`、`motivation-questions.json` 60 题均衡版、`contrast-samples.md` 80 组去模板化对照、`mistake-log.md` 错题闭环）
- `packs/`：脱敏后的 `genres/`、`mechanisms/`、`craft/`
- `schemas/`：10 份 JSON Schema
- `scripts/`：`chapterflow.py`（统一 CLI）、`check_logic_tables.py`（三表硬校验）、`draw_logic_drills.py`（随机抽题与选项洗牌）、`lib/` 模块库
- `templates/`：Book Contract、人物卡、章节 Brief、写前三表与独立五问审稿清单
- `examples/synthetic-demo/`：全合成端到端示例
- `docs/evals/`：三题材重写 Pilot、审稿召回自测、3×10 长程连载、反馈闭环与双版本盲测包
- `tests/`：安全、四缺陷、对抗、回归、OOD（advisory）、路由、上下文/Packet、性能测试
- 遗留目录 `authors/`、`genres/`、`craft/`、`stages/`：保留状态与删除计划见 [docs/legacy-deprecation.md](docs/legacy-deprecation.md)

## 更多文档
- [DATA.md](DATA.md) · [NOTICE.md](NOTICE.md) · [CHANGELOG.md](CHANGELOG.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md)
- [docs/upgrade-and-rollback.md](docs/upgrade-and-rollback.md) · [docs/license-options.md](docs/license-options.md) · [docs/plans/user-validation-90d.md](docs/plans/user-validation-90d.md)
