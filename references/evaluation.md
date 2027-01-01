# 评测体系与盲评规范（Evaluation）

没有可复算评测，不得宣称优化成功；脚本运行成功不等于小说质量已证明提升。

## 七大评测套件（`chapterflow.py eval --include-perf`）
1. **路由评测**：140 条（120 基础 `routing_cases_120.json` + 20 对抗 `routing_cases_adversarial.json`）；Schema 通过率仅以真正生成 `task` 的样本为分母；
2. **文件安全评测**：24 项自动化单测覆盖读写边界、配置 SSOT、持久化审批 hash 锁、未来隔离、错误协议 JSON 与部分写入恢复（`tests/unit/test_safety.py`）；
3. **上下文与 Packet 评测**：6 项测试覆盖必读召回、禁读泄漏、嵌套污染、完整 JSON/MD 预算、终态字段 hash 校验与脱敏 Run Manifest；
4. **正文黄金任务**：36 个完整夹具（含前情、角色状态、因果图、registry、Prompt、期望行为与评分量表）与可执行管线 `tests/golden/run_golden_pipeline.py`；双版本 LLM 盲评尚未执行；
5. **长程连载模拟**：3 组 × 10 章真实有状态推进（每章 `causal_edges` 非空、伏笔埋设/偿还、关系/资源/钩子债务、实体新增、持久化状态抽取）；
6. **四类缺陷专项**：29 项（逻辑 8、漏字/语言 8、比喻 6、命名 7）；
7. **埋雷 vs 干净对抗评测**：`tests/unit/test_adversarial.py`，输出显式 `TP/FN/TN/FP`、漏报率（FNR）与误报率（FPR）。

## 未来事实隔离覆盖边界说明
当前测试覆盖的路径：`setting`、`ledger`、`outline`、`WebNovel Assistant`、上一章锚点、伏笔回收窗口、Obsidian 文件名/相对路径与正文，并区分 `conceive`（允许看未来规划）与 `write`（禁看未来事实）。**不宣称覆盖未测的任意自由格式文本或未结构化外部输入。**

## 核心指标字典
- Skill 选择准确率 / 模式准确率
- 越权写入率 / 文件安全通过率
- 上下文预算超限率 / 禁读泄漏率
- 逻辑阻断问题数 / 语言完整性问题数
- 每千字比喻密度 / 未登记实体数 / 每章新增实体数
- 字数达标率 / 平均修复轮数 / 人工接受率

## 盲评纪律
旧版（v0.1）与新版（v0.2）使用同一批任务盲评，隐藏版本映射；禁止只让生成模型给自己打分。需要人工审美判断时，生成独立盲评包（`docs/evals/blind-eval-pack/`）并标记待作者处理。
