# `logic-drills/` — 生成期逻辑训练资产库

> **设计原则**：五版实践证明，靠正则门禁“事后抓病句/误报”解决不了真正的叙事逻辑问题。真正的杠杆在**写前结构 + 对抗思维 + 独立审稿五问**。本目录只抽取公开常识推理数据集的**字段结构、关系维度、题型与因果模式**，**绝不复制任何数据集原文段落进 Skill**。

## 1. 数据集结构来源与许可台账（逐项登记）

| 数据集 | 公开仓库 / 来源标识 | 规模（公开口径） | 许可状态 | 商用边界 | 本 Skill 抽取的结构用途 | 是否复制原文 |
|---|---|---|---|---|---|---|
| **ATOMIC 2020** | `allenai/comet-atomic-2020` | 多关系常识图谱 | `CC-BY-4.0`（数据）/ 代码见原仓 | 须保留署名（Attribution） | 关系维度：`xIntent`（动机）、`xNeed`（前置需求）、`xWant`（下一步）、`xEffect`（代价/后果）、`xReact`（主角反应）、`oReact`（他人反应）→ 写入 `beat-template.md` | **否** |
| **Social IQa** | `allenai/social-iqa` | ~37,588 题 | `CC-BY`（研究/评测许可，发布前复核原仓条款） | 发布商用前须人工复核官方条款 | 三选项题型：情境 + 问题（为什么做 / 下一步 / 感受）+ 3 选项（1 合理 + 2 降智/无动机）→ 写入 `motivation-questions.json` | **否** |
| **ROCStories** | Rochester NLP (`ROCStories`) | ~98,159 篇五句故事 | 学术研究许可（需核原站商用限制） | **默认仅作内部训练/结构参考，不直接进商用包** | 五句强因果递进模式（`A → B → C → D → E`，每拍由上拍推出）→ 写入节拍因果链 | **否** |
| **Story Cloze Test** | Rochester NLP (`SCT`) | 四句 premise + 二选一结尾 | 学术研究许可（需核原站商用限制） | **默认仅作内部训练/结构参考，不直接进商用包** | 四句前情 + 正/反双结尾对照（筛选因果成立的章末钩子）→ 写入 `motivation-questions.json` | **否** |
| **LOT (`LOT-LongLM`)** | `thu-coai/LOT-LongLM`（清华大学 CoAI） | 中文故事理解与生成基准 | `Apache-2.0` / 数据子集许可需逐项核对（含 `CC BY-NC` 研究参考声明） | **`CC BY-NC` 部分严禁商用**，仅作结构参考 | 中文因果话语关系、指代连贯与续写合理性审稿题型 → 写入 `motivation-questions.json` | **否** |
| **TinyStories-zh-3** | 中文合成短故事集 | ~69,113 篇 | `MIT`（原声明口径） | 允许复用结构（注意不学低幼文风） | 中文基础简单因果正例结构（`因 → 行动 → 果`）→ 写入中文因果对照说明 | **否** |
| **Event2Mind / Story Commonsense** | `allenai/event2mind` / `story-commonsense` | 意图与情绪心理标注 | 学术许可 / `CC BY-NC` 风险提示 | **涉及 `CC BY-NC` 仅作研究参考，不进商用包** | 人物心理状态与情绪意图槽位（表层动机 vs 深层情绪反应）→ 写入节拍表心理抓手 | **否** |

> **合规红线**：本目录全部 `contrast-samples.md`（80 条）与 `motivation-questions.json`（60 题）均为**针对中文商业网文场景全新原创**的训练样本，不含任何来自上述数据集的译文或原文摘录。若后续需要引入外部 `CC BY-NC` 数据集进行离线研究，须保持在 Skill 包之外且严禁随商用包分发。

## 2. 文件清单
- [beat-template.md](beat-template.md)：融合 ATOMIC / ROCStories / Event2Mind 与情绪曲线的节拍表训练模板
- [motivation-questions.json](motivation-questions.json)：60 道原创结构化审稿自检题（Social IQa 20 + Story Cloze 20 + LOT 20）
- [contrast-samples.md](contrast-samples.md)：80 条原创中文网文对照样本（4 类 × 20 例：降智版 / 聪明版 / 差异标注）
- [mistake-log.md](mistake-log.md)：作者实抓错题集（首批 `M-01`–`M-07`）与自动追加同步协议
- 随机抽题工具：`python <SKILL_DIR>/scripts/draw_logic_drills.py --count 3`
