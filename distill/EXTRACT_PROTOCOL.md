# 五路并行章节结构抽取规程（Extract Protocol v0.6）

> **职责边界**：
> - **模型 / 本地结构抽取器负责**：按本规程「五路视角」逐章完成有据可查的抽象提取，合并为单条 JSONL 记录；
> - **脚本负责**：`scripts/distill_extract.py` 切章骨架与字段/枚举强校验；`scripts/distill_aggregate.py` 三重验证、跨书合并、冲突保留与遗漏扫描。  
> **版权底线**：仅存抽象机制、量化特征与章号定位，**严禁写入任何原书句子、具体桥段细节或角色专名**。

---

## 一、五路分工视角（支持子代理并行，否则单上下文分五遍过）

| 路线 | 专注维度 | 专属检查清单 | 写入字段 |
|---|---|---|---|
| **1. 钩子路** | 点开率 × 追读率 | 前三段是否抛出异常/危机/矛盾？章末三段是否裂开新悬念？排除旁白泄气收尾 | `opening_hook_type`, `cliffhanger_hook_type` |
| **2. 兑现路** | 完读率 | 本章是否有压迫→筹码→反制/收益的现场落地？预期落差是否成立？ | `has_payoff`, `payoff_summary`（纯抽象描述） |
| **3. 人物路** | 完读率 | 出场人物是否发生不可逆状态/立场/资源变化？对手是否按最优解施压？ | `character_state_changes`（去专名抽象状态） |
| **4. 信息路** | 完读率 × 追读率 | 本章证实了哪条旧悬念？新裂开了哪条具体疑问？两者严格分开 | `info_revealed`, `new_questions`（纯抽象描述） |
| **5. 节奏路** | 全指标 | 本章定位属于哪类？情绪强度 1–5 落在哪档？归属哪种可复用抽象机制及相对先验的增量？ | `positioning`, `emotion_intensity`, `emotion_arc`, `pattern_mechanism` |

---

## 二、章级 JSONL 标准记录与必填字段

每行对应 1 章，必须为合法 JSON 对象（严禁含角色专名与原书句子）：
```json
{
  "book_id": "book_01",
  "chapter": 1,
  "positioning": "入局",
  "opening_hook_type": "anomaly_hook",
  "cliffhanger_hook_type": "crisis_hook",
  "emotion_intensity": 4,
  "emotion_arc": "异常压境->试探博弈->局部反制->新危机",
  "has_payoff": true,
  "payoff_summary": "利用已有物理环境漏洞反制试探者并夺得先机",
  "info_revealed": ["封闭规则存在可被利用的判定盲区"],
  "new_questions": ["幕后规则制定者为何设置矛盾条款"],
  "character_state_changes": ["主角消耗关键应急道具并暴露部分底牌"],
  "pattern_mechanism": {
    "name": "规则盲区反制",
    "trigger_condition": "密闭空间遭遇不对称规则压迫与限时倒计时",
    "action_sequence": ["先验证规则字面边界", "再诱导对手先触碰惩罚条件", "最后借规则反噬夺回主动权"],
    "expected_outcome": "高概率触发反转钩子或智力爽点兑现",
    "emotion_effect": "从窒息压迫转为智商掌控感",
    "increment_type": "加深",
    "prior_ref": "对照先验#2：不靠战力硬拼，而是借规则字面夹缝借力打力"
  }
}
```

---

## 三、枚举与判定标准（严禁越界）

1. **章节定位（`positioning`）**：`入局` / `推进` / `兑现` / `喘息` / `反转` / `高潮`。
2. **钩子类型（`opening_hook_type` & `cliffhanger_hook_type`）**：`crisis_hook` / `anomaly_hook` / `reversal_hook` / `benefit_hook` / `relation_hook` / `none`。
3. **情绪强度（`emotion_intensity`）**：`1`（平缓日常） / `2`（轻度试探） / `3`（明确施压） / `4`（高强度翻转或兑现） / `5`（卷级大高潮）。
4. **增量类型（`increment_type`）**：`推翻` / `加深` / `新增`（必填，对照 `PRIOR_CHECK.md` 先验条目）。
5. **去专名底线**：`payoff_summary`、`info_revealed`、`new_questions`、`character_state_changes`、`pattern_mechanism` 全部使用抽象角色代称（如“主角”“对手”“规则执行者”“同伴”），严禁出现原书人名、地名与原句。
