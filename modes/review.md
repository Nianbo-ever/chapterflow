# 模式：独立新鲜眼审稿（Review）

- **负责商业指标**：**完读率 × 追读率守门**（拦截出戏硬伤、守住情绪翻转/信息释放底线、核查声音漂移）

> **隔离铁律**：必须由**未参与本章执笔的独立子 Agent（或新上下文）**执行。  
> 只读：① 待审正文；② 本章《单页场景卡》（及必要前情/台账）；③ [craft/mistake-log.md](../craft/mistake-log.md)；④ 可选指纹对比与能力卡。  
> **只出带原句定位的审稿报告，不擅自替作者改稿。**

---

## 一、核心五问硬伤核查（每条必须引正文原句）
1. **动作有动机吗？** 有无违背当下处境、利益或紧迫感的怪动作/废话？
2. **信息越界了吗？** 有无未卜先知、上帝视角剧透或超证据跳步推断？
3. **对手降智或自曝了吗？** 对手是否放着更省力的最优解不用，或无动机泄密？
4. **靠巧合或现场发明设定推动吗？** 关键破局是不是靠“刚好捡到/手滑/临时补丁”？
5. **时间、空间、物理常识和关键账目对吗？** 站位、光源（死黑禁辨色）、伤势、穿戴、关键消耗品前后是否自洽？

同时对照 [craft/mistake-log.md](../craft/mistake-log.md) 核查 M-01 至 M-10 是否复发；若场景卡填写了「分叉约束」与「避开走向」（见 [distill/ANTI_CLICHE.md](../distill/ANTI_CLICHE.md)），必须核对正文是否真实遵守了分叉约束、且未撞上被避开的默认骨架。

---

## 二、追读价值证据门禁（要原句证据，不要配额）
除无硬伤外，本章还必须能**直接引出正文原句**证明以下至少一项真实发生：
- **情绪翻转 / 明显加压**：局势、预期或人物处境发生了至少一次清晰转折（不是一条直线平推）；
- **信息释放配新悬念**：揭晓了一个有效信息或旧疑问，同时自然抛出了新的具体悬念。

---

## 三、按需辅助工具（只参考，不替代判断）
- **客观字数与语义段体检**：`python scripts/count_words.py <draft.md>`
- **声音分布指纹偏差检查**（若项目已有 `distill/author/style-fingerprint.json`）：`python scripts/style_fingerprint.py compare <baseline.json> <draft.md>`（仅在落出分布区间外时提醒，不强制锁死文体）；若执笔包注入了模式卡，顺手核查其结构动作是否真的在正文中落地。
- **陌生读者冷读模拟**：需要检验翻页欲/认知负荷/共情时，由独立冷读上下文按 [cards/reader-test.md](../cards/reader-test.md) 执行
- **跨章一致性对账与人物信念核查**：每 3–5 章或大转折后，按 [cards/cross-chapter-audit.md](../cards/cross-chapter-audit.md) 与 `state/story_state.json` / `ledger/` 对账，可用 `python scripts/merge_memory.py query-belief <PROJECT_DIR> --character "<名>"` 核验信息边界。

---

## 四、判定与局部返修规则（防无限重写）
- **PASS 条件（必须同时满足）**：
  1. 无「核心五问」与错题本中的必须修硬伤；
  2. 能引出正文原句证明“情绪翻转”或“信息释放”至少发生一次。
- **REVISE 规则**：
  - 任一条件不满足即判 `REVISE`，明确指认**本章最弱的那一场**与必须修的硬伤原句；
  - 返修时**只重写最弱一场或最小范围修补硬伤**，绝不整章推倒重来；
  - **最多返修两轮**，两轮后仍未达成一致，停止自动返修并附具体分歧交由作者裁决。
- 输出固定两栏：**必须修项（原句 + 根因 + 最小修改建议）** 与 **可选优化（最多 3 条）**；**绝不代填人工主观评分**。
- 过审后登记 `gate_check.py mark <PROJECT_DIR> --chapter <N> --event review-pass`，通过 `gate_check.py check --stage delta` 后生成 [templates/memory-delta.md](../templates/memory-delta.md) 草案交作者确认；作者确认后登记 `delta-confirmed` 并通过 `gate_check.py check --stage merge`，再执行 `merge_memory.py apply --confirm` 写入 `state/story_state.json` 并投影更新台账。
