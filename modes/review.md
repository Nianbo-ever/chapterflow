# 模式：独立审稿五问（Review — 独立 Agent 执笔隔离版）

> 预算：≤ 10,000 中文字符。**必须由未参与本章正文写作的独立 Agent 执行，只出带原文引用的报告，不擅自改稿。**

## 1. 审稿前置准备
读取以下文件并确认与执笔上下文物理隔离：
- 待审正文：`chapter.md`
- 写前三表：`beat-sheet.md` · `antagonist-plan.md` · `information-ledger.md`
- 审稿模板：[templates/independent-review-checklist.md](../templates/independent-review-checklist.md)
- 历史错题：[logic-drills/mistake-log.md](../logic-drills/mistake-log.md)

并随机抽取 3 道逻辑自检题（开启选项洗牌防蒙位置，零联网）：
```bash
python <SKILL_DIR>/scripts/draw_logic_drills.py --count 3 --shuffle-options --hide-answer
```

## 2. 独立审稿只查五问（逐问必须引用正文原句！）
1. **动作有动机吗？**（对照 ATOMIC `xIntent / xNeed`：是否出现无关寒暄、凑字动作或违背处境利益的选择？）
2. **知识越界吗？**（对照信息表：是否有角色未卜先知？是否有上帝视角提前泄底？是否守住“只揭 1 谜、留 2 谜”？）
3. **反派为什么不直接赢？**（对照反派计划卡：对手是否采取了自身最合理的做法？底线/约束是否可信？破局是否真针对计划漏洞？）
4. **靠巧合推动吗？**（对照 ROCStories 因果链 + Story Cloze 结尾：删掉前文铺垫后转折是否崩塌？结尾钩子是否由本章因果自然推出？）
5. **资源账对吗？**（期初/消耗/期末、时间/路程、空间位移与伤势是否闭合？）

**严禁空话**：禁止只写“逻辑基本通顺”“加强铺垫”，**每一问至少引用 1–2 句正文原句作证**。

## 3. 历史错题复发快查 + 抽题答错录入 + 原创与 AI 标注核验
- 逐项核对 `logic-drills/mistake-log.md`（同步最新全部条目，当前含 `M-01`–`M-10` 及后续改稿 diff 新增条目，详见 `templates/independent-review-checklist.md`）。
- **AI 内容标注与原创自检**：核查草稿是否具备 AI 辅助生成标注声明，检查是否存在模板化照搬桥段、禁用示例污染词或公开语料原文摘录；发现即退回。
- 若审稿随机抽题自检中发现正文（或作者反馈/改稿 diff）踩中某题型，立即按追加协议录入 `mistake-log.md` 并同步更新 `templates/independent-review-checklist.md`。

## 4. 辅助确定性工具（可选参考，不再当真逻辑裁判）
- 可选运行 `python <SKILL_DIR>/scripts/count_words.py <draft.md>` 与 `lint_prose.py` 仅作字数、标点与套话提示；**真逻辑结论以独立五问与作者盲读为准**。
- **不得替人类作者填写盲读打分**；所有主观评价保持待作者盲读状态。
