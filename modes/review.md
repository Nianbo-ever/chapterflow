# 模式：五轨独立审稿（Review）

> 预算：≤ 10,000 中文字符。**只出带原文定位的报告，不擅自改稿。**

## 1. 先运行有序确定性门禁
```bash
python <SKILL_DIR>/scripts/chapterflow.py check <draft.md> \
  --causal-graph <graph.json> --registry <entity_registry.json> \
  --platform tomato --draft-mode --json
```
门禁顺序固定：**逻辑 → 实体 → 语言完整性 → 比喻 → 纯净度/AI味 → 文风指纹 → 字数**。

## 2. 五条独立审稿轨道（尽力独立上下文）

| 轨道 | 职责边界 | 禁止越界 |
|---|---|---|
| **Logic Auditor** | 只查 15 项逻辑门禁（因果、知识、时间、空间、资源、规则、降智、巧合、证据、情绪、承诺、未来泄漏、反事实） | 不评文风 |
| **Continuity Auditor** | 只查 Canon、实体注册表、新增预算、漂移、近形碰撞与跨章状态 | 不评文采 |
| **Reader Auditor** | 假装陌生付费读者，只查理解顺序、前 300 字钩子偿还与追读力 | 不看细纲脑补 |
| **Language Proofreader** | 只查语法完整性、漏字、错字、缺主宾/连接词、指代、说话人与标点 | 不追求华丽 |
| **Style Editor** | 最后才查节奏、声纹、比喻五项检验、重复风险提示与 AI 味 | 不得改坏前四轨结论 |

## 3. 输出要求与修复顺序
- 每个问题必须含：`track`、`severity`、`location`（行号/场景 ID）、`evidence`（原文引用）、`impact`、`minimal_fix`、`status`。严禁写“逻辑不通”“加强铺垫”等空话。
- 固定修复顺序：**逻辑 → 连续性 → 理解 → 语言完整性 → 节奏与文风**。
- 单项问题最多自动修复 **3 轮**；仍失败就回滚该项、记录失败原因并继续独立任务。
