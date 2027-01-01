# 模式：上下文构思（Conceive）

> 预算：≤ 14,000 中文字符。仅在获得授权时才启用 Obsidian 只读检索。

## 执行步骤
1. **确定性采集上下文（严禁盲猜前情）**：
   ```bash
   python <SKILL_DIR>/scripts/chapterflow.py context <PROJECT_DIR> --chapter <N> --count <K> --json
   ```
   确认 `telemetry.redacted_future_lines` 已拦截未来章节信息。
2. **四维诊断**：
   - 上章硬钩与物理姿态（强钩下章前 300 字必须正面回应或部分偿还）；
   - 人物伤势/资源/道具/知识边界连续性；
   - 伏笔账龄与逾期提醒；
   - 节奏与**高辨识度意象重复风险提示**（仅提示，不逼迫生造新比喻）。
3. **给出 2–3 套差异化方案**（标注推荐方案、章节功能、预期因果边、预计新增实体数）。
4. **停点**：等待作者选定方案；若用户明确指示“直通自动出章”且无 Canon 冲突，才将选定方案转为因果图与 `writer-packet` 进入 `modes/write.md`。
