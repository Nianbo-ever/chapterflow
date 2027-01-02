---
name: chapterflow
description: 专用于番茄小说商业连载节奏、明确点名 ChapterFlow、番茄题材风味卡或“极简场景卡→隔离执笔→新鲜眼审稿”流程的中文网文 Skill。普通小说从零创作优先 chinese-novelist；复杂多线 Canon 优先 novel-control-station；只润色不改剧情优先 humanizer-zh。不因泛泛提到小说或润色触发。
---

# ChapterFlow v0.3（极简高上限版）

**少而硬的底线，大而活的创作空间。** 砍掉微操配额与假门禁，把注意力全部还给故事张力、人物活感、信息差与新鲜眼审稿。

## 4 模式（按需只读对应手册）
- **构思**：给 2–3 套有张力的走向，等作者拍板 → [modes/conceive.md](modes/conceive.md)
- **执笔**：只带前情摘要 + 单页场景卡 + 可选题材卡沉浸写作，绝不带审稿清单与错题本 → [modes/write.md](modes/write.md)
- **审稿**：必须换未参与执笔的独立上下文，用 5 问抓真硬伤，不吹毛求疵 → [modes/review.md](modes/review.md)
- **精修**：补病句漏字、去 AI 味，去水不删人，不改既定剧情 → [modes/polish.md](modes/polish.md)

## 3 条安全底线
1. 新稿只写 `<PROJECT_DIR>/drafts/`，绝不覆盖正式稿与已确认 Canon。
2. 记忆更新只提草案（`templates/memory-delta.md`），作者确认后才入档。
3. 默认不读不写 Obsidian，永不自动发布或上传。

## 资产与脚本
- 模板：`templates/book-card.md` · `scene-card.md` · `memory-delta.md`
- 心法：`craft/logic-principles.md` · `prose-taste.md` · `mistake-log.md`
- 题材卡：`packs/`（按需只读 1 份）
- 脚本：`scripts/count_words.py`（客观字数）· `scripts/collect_context.py`（安全只读前情，过滤未来章节）
