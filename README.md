# ChapterFlow v0.2.3

**这是什么**：面向**番茄小说商业连载**的本地 Agent Skill，提供四层架构（Router → Orchestrator → Knowledge Packs → Tools）与可验证门禁（因果图逻辑、实体命名治理、语言完整性、比喻预算、纯净度与文风指纹、字数缓冲）。

**适合谁**：需要控制长篇连载逻辑连续性、克制乱起名与比喻堆叠、防止句子写残漏字、并按番茄节奏管理章节生产的作者。

**不适合谁**：普通非番茄中文小说从零创作（优先 `chinese-novelist`）；复杂多线 Canon 跨卷总控（优先 `novel-control-station`）；仅做表层润色不改剧情结构（优先 `humanizer-zh`）；期望全自动批量发书或替代人工审美判断的场景。

**3 分钟跑通**：
```bash
# 1. 路由解析与结构化任务
python scripts/chapterflow.py route "帮我按番茄节奏审第3章并做门禁检查" --json

# 2. 用内置合成示例跑全链路严格门禁
python scripts/chapterflow.py check examples/synthetic-demo/ch01_draft.md \
  --causal-graph examples/synthetic-demo/ch01_causal_graph.json \
  --registry examples/synthetic-demo/entity_registry.json \
  --brief examples/synthetic-demo/ch01_brief.json \
  --target 400 --draft-mode --json

# 3. 跑安全与质量回归单测
python tests/unit/test_safety.py -v
```

**会读写哪些文件**：
- 默认只读 `<PROJECT_DIR>`，仅原子写入 `<PROJECT_DIR>/drafts/`（生成草稿与提案）；
- 缓存仅写入系统本地缓存目录（如 `%LOCALAPPDATA%/ChapterFlow/cache`），**不写回 Skill 目录**；
- Obsidian 读写、`chapters/` 转正与 `memory/` 正式写入**默认全部关闭**，需显式授权 scope；`external:publish` 永不自动允许。

- **当前成熟度与限制**：`v0.2.3`（规则冻结 160 篇长篇盲测基线、HMAC 签名审批、最小权限与盲评隔离管线完成，待作者审查）。`reconcile.py` 与 `entities.py` 在首次长篇盲测中暴露系统性高误报（见 `docs/audits/v023-frozen-holdout-report.json`，按冻结原则尚未调参）；**36 黄金任务真实双版本 LLM 正文与人工盲评尚未执行（`UNVERIFIED_PENDING_HUMAN_REVIEW`）**。

---

## 目录结构
- `SKILL.md`：精简入口（路由、预算、硬边界）
- `config/`：默认预算、门禁参数与权限策略
- `references/`：10 份核心工程与质量规范
- `modes/`：6 个按需执行模式（`plan / conceive / write / review / deslop / craft`）
- `packs/`：脱敏拆分后的 `genres/`（`planning / writing / review`）、`mechanisms/`、`craft/`
- `schemas/`：10 份 JSON Schema（Draft 2020-12 子集）
- `scripts/`：统一 CLI `chapterflow.py`、`scripts/lib/` 模块及兼容旧入口脚本
- `templates/`：Book Contract、人物卡、章节 Brief、五轨报告等模板
- `examples/synthetic-demo/`：全合成端到端示例
- `tests/`：安全与绕过回归（37）、四类缺陷（29）、埋雷对抗（3）、旧版回归 `test_holdout.py`（4 组 / 17 篇）、**冻结长篇盲测 `holdout_v023/`（160 篇）**、路由评测（140）、上下文/Packet（6）、去同构 36 黄金任务四 Schema 与不可预测盲评管线、3×10 有状态管道模拟（3）、性能测试（4）

## 更多文档
- [DATA.md](DATA.md) · [CHANGELOG.md](CHANGELOG.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) · [NOTICE.md](NOTICE.md)
- [docs/upgrade-and-rollback.md](docs/upgrade-and-rollback.md) · [docs/license-options.md](docs/license-options.md)
