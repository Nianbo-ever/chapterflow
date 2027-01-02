# 模式：沉浸执笔（Write）

- **负责商业指标**：**完读率**（节奏呼吸、兑现密度、人味与声音连续性）+ **点开率/追读率落地**（把开篇前三段钩子与章末钩子写实）

## 执笔正向包白名单（严格隔离，先过硬门控再一键组装）
**进入执笔前必须先通过场景卡确认门控，再由脚本生成执笔包**（严禁手工混入 `modes/review.md` 与 `craft/mistake-log.md`）：
```bash
python scripts/gate_check.py check <PROJECT_DIR> --chapter <N> --stage write
python scripts/assemble_pack.py <PROJECT_DIR> --chapter <N> --scene-card <scene_card.md> --out <PROJECT_DIR>/drafts/ch<N>_write_pack.md
```
默认预算上限 6,000 字符（上章结尾 800–1200、模式卡 ≤800、锚段 ≤600、题材卡 ≤1000、台账投影 ≤800，超限按优先级裁剪并在包头显式标注）。执笔上下文**只加载以下正向材料**，**严禁加载 `modes/review.md` 与 `craft/mistake-log.md`**：
1. **书卡精简版**（`book-card.md` 中的卖点、核心循环、文风基调）
2. **上一章结尾 800–1200 字原文**（声音连续性靠原文不靠摘要；运行 `python scripts/collect_context.py <PROJECT_DIR> --chapter <N> --max-chars 3000 --tail-chars 1000`，预算优先保最近章原文结尾，设定不得挤占）
3. **出场人物语言指纹**（来自 `characters.md` / 人物卡：口癖、句长、高频词域、绝不会说的词）
4. **1 段文风锚例 + 统计指纹摘要**（来自 `<PROJECT_DIR>/distill/style-card.md`，选与本章情绪最贴近的 1 段作者自有锚例，可选）
5. **本章单页场景卡**（[templates/scene-card.md](../templates/scene-card.md)，含开场钩子、3–5 情节点、场景进出状态、兑现点、章末钩子与硬约束）
6. **对应题材风味卡 1 份**（`packs/`，可选）
7. **正向执笔 Do 清单**（[craft/write-positive.md](../craft/write-positive.md)，由错题本蒸馏出的正向写戏画面）
8. **按需能力卡 1–2 张**（如开篇章带 `cards/opening-hook.md`，兑现章带 `cards/payoff-delivery.md`，多对话场带 `cards/dialogue-voice.md`，设定重带 `cards/concept-budget.md`）

---

## 写戏正向原则（底层事实账见 [logic-principles.md](../craft/logic-principles.md)，手感见 [prose-taste.md](../craft/prose-taste.md)）
1. **前三段立刻进现场**：直接落到具体画面、感官与当下矛盾里，不写背景说明书。
2. **人物带着欲望和肉身说话做事**：按语言指纹写对话，用呼吸、微动作和潜台词演情绪，写完有力动作干脆收住。
3. **对手按最优解出招，主角靠已有筹码与代价破局**：严格守住信息边界与物理/伤势/资源账，让翻盘来得扎实解气。
4. **松紧呼吸，因果生钩**：高潮后留短喘息落地，章末钩子从本章因果自然裂开，落在具体画面或台词上，不加旁白预告。
5. **先写透戏、把句子写完整**：不设机械修辞配额，绝不为压字数砍残主语或连接词。

## 落盘与交接
- 遵守 [SKILL.md](../SKILL.md) 安全底线，新稿仅写 `<PROJECT_DIR>/drafts/<章标识>.md`，正文不夹带任何工作流标签；
- 完成后交由**未参与执笔的独立上下文**执行 [modes/review.md](review.md)。
