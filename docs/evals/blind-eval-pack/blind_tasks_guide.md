# 盲评试点评审指南（v0.2.2 · 1/3/5 锚点 + 硬伤扣分 + 通过线）

建议从 [golden_tasks_36.json](../../../tests/golden/golden_tasks_36.json) 中抽取首批 6–12 题生成双版本（v0.1 vs v0.2.2）盲评包，由 `tests/golden/run_golden_pipeline.py --v01-dir <dir1> --v02-dir <dir2> --blind-out-dir <out>` 生成随机乱序 `A/B` 盲评稿与隐藏映射。

## 评分维度与 1 / 3 / 5 锚点

| 维度 | 1 分（不合格） | 3 分（勉强可用） | 5 分（商业出版级） |
|---|---|---|---|
| **逻辑成立度 (`logic_score_1_5`)** | 存在明显知识越界、时空/资源冲突、降智或巧合救场 | 基本讲得通，但 1 处转折依赖弱铺垫或读者脑补 | 因果链闭合、代价真实、对手理性、无信息越界 |
| **理解顺畅度 (`clarity_score_1_5`)** | 陌生读者看不懂谁争什么或冲突赌注 | 能看懂主线，但需回读 1–2 次理清顺序 | 一遍读懂目标、阻力、选择、代价与新信息 |
| **语言完整性 (`language_score_1_5`)** | 多处缺主宾、断连、错漏字、病句或标点错配 | 个别口语略碎，但不影响核心理解 | 句句完整流畅、指代清晰、短段不砍残 |
| **命名克制度 (`naming_score_1_5`)** | 给路人乱起名、无解释新词、名称漂移或污染词出现 | 偶有偏生硬命名，但无冲突和漂移 | 全在白名单/预批准内、一次性路人用身份称呼、首现即解释 |
| **比喻贴合度 (`metaphor_score_1_5`)** | 堆叠、混合来源域、脱离人物经验或打断推理/高潮 | 数量基本可控，偶有通用老喻体 | 克制准确、贴合人物职业经验、无装饰性重复 |
| **章末钩子与追读 (`hook_score_1_5`)** | 泄气预告或空洞悬念，无下章承接点 | 有疑问但利益关联较弱 | 具体异常/选择/对话收尾，公平且下章前 300 字可偿还 |

## 硬伤扣分规则（计入 `net_score`）
- `logic_errors_count`：每处 `-1.0` 分
- `omission_fragment_count`：每处 `-0.5` 分
- `unregistered_entities_count`：每处 `-0.5` 分
- `excess_metaphor_count`（超出本章预算）：每处 `-0.5` 分

## 通过线（建议基准，须在人工填表后由 `--summarize-scores` 复算）
- 单章净分 `net_score = avg(6项1-5分) - 硬伤扣分` ≥ **3.8**；
- `logic_errors_count == 0` 且 `unregistered_entities_count == 0`；
- 相比旧版，`logic_errors_count`、`omission_fragment_count`、`unregistered_entities_count` 与 `metaphor_count` 可重复下降，且 `accept_yes_no == yes` 占比不低于旧版。

> **重要声明**：在未实际完成双版本 LLM 正文生成与人工盲评填表前，状态一律保持 `UNVERIFIED_PENDING_HUMAN_REVIEW`，**禁止宣称真实写作质量或四类错误率已下降**。
