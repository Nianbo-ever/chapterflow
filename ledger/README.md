# 状态台账层（Ledger）

> 台账用于守住长篇连载的**事实账**与**承诺兑现账**。  
> 遗忘提醒阈值（角色久未出场、情节线停滞、伏笔逾期）**只提醒不阻断**，是否收束或延后由作者拍板。

## 三个标准台账文件（复制到 `<PROJECT_DIR>/ledger/` 使用）
1. [foreshadowing.md](foreshadowing.md) — 伏笔与承诺/兑现台账
2. [characters.md](characters.md) — 人物状态与出场追踪台账
3. [resources.md](resources.md) — 关键资源、伤势与消耗品账

## 遗忘提醒检查（只提醒不阻断）
在构思新章或做跨章一致性审计前运行：
```bash
python scripts/merge_memory.py check-stale <PROJECT_DIR> --chapter <N>
```
- **角色久未出场提醒**：默认 ≥ 5 章（可用 `--char-gap` 调整）
- **伏笔逾期/停滞提醒**：超过预期兑现窗口，或无窗口悬置 ≥ 8 章（可用 `--foreshadow-gap` 调整）
- 所有提醒均带 `"blocking": false`，脚本始终返回 `exit 0`。

## 记忆增量一键合并
每章过审后生成 [../templates/memory-delta.md](../templates/memory-delta.md) 草案，**经作者确认后**执行：
```bash
# 先预览合并内容（零写入）
python scripts/merge_memory.py apply <PROJECT_DIR> <PROJECT_DIR>/drafts/ch05_delta.md
# 作者确认后一键入档
python scripts/merge_memory.py apply <PROJECT_DIR> <PROJECT_DIR>/drafts/ch05_delta.md --confirm
```
