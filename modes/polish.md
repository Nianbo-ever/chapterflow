# 模式：体检与去 AI 味精修（Polish）

- **负责商业指标**：**完读率终检**（清掉 AI 腔、残句与空转重复，留住人味与剧情功能）

## 边界与兜底声明
- 若用户要求“只润色不改剧情/结构/章末”且当前环境**已安装 `humanizer-zh`**，可优先交接给 `humanizer-zh`；
- 若当前环境**未安装 `humanizer-zh`**，或待精修稿件为 ChapterFlow 自产草稿，一律由本模式完整兜底承接。

---

## 执行流程（两级体检 + 删除比例保护）

### 1. 精修前体检（只读）
先运行轻量 lint 脚本获取客观指标：
```bash
python scripts/lint_prose.py <draft.md>
```
- **硬失败（`hard_errors`，exit 1）**：未闭合引号、空正文、异常控制字符——**必须修复**；
- **软警告（`soft_warnings`，exit 0）**：AI 套话密度、三类结构招式（`SYNONYM_TRIAD` 同义三层复述 / `OFFICIALESE_DIALECTIC` 公文翻案辩证腔 / `EMOTION_TELLING` 情绪总结贴标签）、高频重复短语、超长段、对话占比提示——**仅作参考信号，绝不替作者强行改文体**（若作者刻意写长段氛围或密集对话，直接放行）。

### 2. 精修四原则（手感正反例见 [craft/prose-taste.md](../craft/prose-taste.md)）
1. **剧情功能与事实账不可动**：不改既定剧情走向、人物选择、章末钩子与已通过审稿的物理/时空/资源账；
2. **补残句不砍句**：补回被压丢的主语、宾语、连接词与模糊指代，保证竖屏一眼读顺；
3. **去水不删人**：把 AI 高频套话、公文辩证腔、同义三层复述换成精准动词与现场细节，绝不删掉主角的犹疑、生理反应与心理微动作；
4. **严禁整段删除正文**：单次精修只做句级替换与局部压缩，保留每一段原有的叙事功能。

### 3. 精修后保护门禁（必跑）
精修稿写入 `<PROJECT_DIR>/drafts/<章标识>_polished.md`（不覆盖原初稿，更不触碰 `chapters/`）后，运行带删除保护的对比检查：
```bash
python scripts/lint_prose.py <polished.md> --compare-original <draft.md> --max-delete-ratio 0.15
```
- 若触发 `EXCESSIVE_DELETION`（删除比例 > 15%）或 `WHOLE_PARAGRAPH_DROPPED`（检测到 ≥25 字正文段被整段删除），说明下手过重，必须回补被误伤的剧情与细节后再交稿；
- 可选附 `python scripts/count_words.py <polished.md>` 客观字数报告。
