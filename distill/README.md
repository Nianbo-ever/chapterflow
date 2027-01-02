# 样本蒸馏与改稿回流协议（Distill）

> **为什么重做蒸馏层**：不带样本的空泛品味词（如“写得更有张力”“节奏紧凑”）模型早已知道，注入执笔上下文几乎不产生可测差异。  
> ChapterFlow v0.4 的蒸馏以**作者自己的满意样本**为输入，产出**可测量的统计指纹 + 具体锚段 + 改稿回流闭环**。

## 版权与隔离底线
- **只蒸馏作者自己的文本与抽象机制**，严禁把任何第三方作品原文、桥段或专名放进锚段库、风格卡或指纹文件。

## 闭环四步

### 1. 样本输入 → 提取统计指纹
挑选作者最满意的 **3–5 章自有正文**（如本书前几章终稿或同题材代表章），运行：
```bash
python scripts/style_fingerprint.py extract ch01.md ch02.md ch03.md --avoid "空气仿佛凝固" --json > <PROJECT_DIR>/distill/style-fingerprint.json
```
提取内容：均段字数、均句长、短句占比（≤12 字）、对话占比、高频实词偏好、AI 套话基线密度与自定义避用词。

### 2. 建立定性风格卡与锚段库
按 [../templates/style-card.md](../templates/style-card.md) 在 `<PROJECT_DIR>/distill/style-card.md` 写入：
- 统计指纹摘要（给模型可感知的量化手感参照）；
- 正向文风描述（叙事距离、呼吸节奏、情绪表达、对话质感）；
- **1–3 段作者自有锚段**（按日常/紧张/兑现分类，每段 150–300 字）。

### 3. 写时注入 / 审时比对偏差
- **执笔（Write）**：从 `distill/style-card.md` 选取与本章情绪最贴近的 **1 段锚例 + 指纹摘要** 放入执笔正向包（严禁带入错题本本体）。
- **审稿（Review）**：运行偏差比对，检查新章声音是否漂移（仅作参考提示，不强制锁死文体）：
  ```bash
  python scripts/style_fingerprint.py compare <PROJECT_DIR>/distill/style-fingerprint.json <PROJECT_DIR>/drafts/ch05.md
  ```

### 4. 作者改稿回流（Diff Feedback）
作者亲手改完一章后，运行 diff 分析，把作者反复删掉的词、改短的句式和修正的节奏提炼成增量草案：
```bash
python scripts/style_fingerprint.py diff-feedback <PROJECT_DIR>/drafts/ch05.md <PROJECT_DIR>/chapters/ch05.md
```
经作者确认后：
- 反复出现的写作病灶 → 追加进 `craft/mistake-log.md`（审稿用），同时把对应正向画面同步进 `craft/write-positive.md`（执笔用）；
- 稳定的文风偏好 → 更新 `<PROJECT_DIR>/distill/style-card.md` 与锚段库。
