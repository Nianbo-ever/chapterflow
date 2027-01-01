# 旧版 (v0.1) vs 新版 (v0.2.3) 人工盲评包

> 状态：**UNVERIFIED_PENDING_HUMAN_REVIEW（待人工盲评）**。禁止用“脚本通过”或“同模型自评”替代本盲评。

## 操作步骤
1. 使用去同构 `tests/golden/golden_tasks_36.json`（含 1/2/3/4 场景分布、完整四 Schema 与 64 位 `packet_hash`）分别由旧版与新版 LLM 独立生成 36 篇纯正文（`--v01-dir` 与 `--v02-dir`）；
2. 运行：
   ```bash
   python tests/golden/run_golden_pipeline.py \
     --v01-dir <v01_prose_dir> \
     --v02-dir <v02_prose_dir> \
     --blind-out-dir <blind_pack_dir> \
     --mapping-out <separate_mapping_dir>/mapping_hidden.json
   ```
   - 内部采用 `secrets.SystemRandom()` 不可预测随机打乱 `A/B`；
   - **强制校验映射文件位于 `--blind-out-dir` 之外**；
   - **全量预检 36 对样本**，任意缺失立即硬失败且不留半成品目录；
3. 至少 2 位评审人在不接触映射表的前提下填写 `scoring_sheet.csv`（含 `rater_id`、1–5 分与硬伤计数）；
4. 运行 `--summarize-scores scoring_sheet.csv --mapping <separate_mapping_dir>/mapping_hidden.json` 校验完整性、评分范围、评审一致性与仲裁标记（分差 ≥ 1.5 或硬伤/接收分歧触发 `NEEDS_ARBITRATION`）。
