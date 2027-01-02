# 状态层与投影台账（State & Ledger）

> **单一事实源**：`<PROJECT_DIR>/state/story_state.json`（四层：世界事实、人物状态、人物信念、开放承诺 + 关键资源，Schema 见 [../templates/story-state-schema.md](../templates/story-state-schema.md)）。  
> **人类可读视图**：`ledger/*.md` 由 `scripts/merge_memory.py` 确定性投影生成，杜绝多处手改导致的设定漂移。  
> 遗忘提醒阈值（角色久未出场、伏笔逾期）**只提醒不阻断**，是否收束或延后由作者拍板。

## 四张投影视图模板
1. [foreshadowing.md](foreshadowing.md) — 开放承诺与伏笔/兑现台账
2. [characters.md](characters.md) — 人物状态与出场追踪台账
3. [beliefs.md](beliefs.md) — 人物信念台账（谁知道什么 / 不知道什么 / 误判什么）
4. [resources.md](resources.md) — 关键资源、伤势与消耗品账

## 标准入账与查询命令
```bash
# 1. 审稿 PASS 后生成 memory-delta.md，先预览（零写入）
python scripts/merge_memory.py apply <PROJECT_DIR> drafts/ch05_delta.md
# 2. 作者确认后入账到 state/story_state.json 并自动投影 ledger/*.md
python scripts/merge_memory.py apply <PROJECT_DIR> drafts/ch05_delta.md --confirm
# 3. 查询某角色此刻知道什么 / 不知道什么（守住信息边界）
python scripts/merge_memory.py query-belief <PROJECT_DIR> --character "陆远"
# 4. 检查遗忘提醒（只提醒不阻断，exit 0）
python scripts/merge_memory.py check-stale <PROJECT_DIR> --chapter 5
```
