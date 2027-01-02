# 结构化故事状态 Schema（Story State — 单一事实源）

> 存放位置：`<PROJECT_DIR>/state/story_state.json`  
> 写入原则：**仅在审稿 PASS → 生成 `memory-delta.md` → 作者显式 `--confirm` 后由 `scripts/merge_memory.py` 写入**。  
> `ledger/*.md` 均为由本文件确定性投影生成的人类可读视图，避免多份 Markdown 手改漂移。

```json
{
  "schema": "chapterflow.story_state.v1",
  "last_updated_chapter": 3,
  "world_facts": [
    {
      "chapter": 1,
      "fact": "整栋楼于极寒第 1 天断水断电，电梯与水泵停摆"
    }
  ],
  "characters": {
    "陆远": {
      "location": "702 安全屋",
      "condition": "左手食指轻度冻伤",
      "relations": "已识破 502 住户探底",
      "last_seen_chapter": 3,
      "note": ""
    }
  },
  "character_beliefs": {
    "陆远": {
      "knows": ["物业主任私藏柴油", "B区气阀三周前已关闭"],
      "unknowns": ["顶楼水箱纸条究竟是谁塞的"],
      "misbeliefs": ["以为老钱是单独行动"],
      "updated_chapter": 3
    }
  },
  "open_commitments": {
    "F-01": {
      "planted_chapter": 1,
      "content": "门缝塞进的顶楼水箱纸条来源",
      "due_chapter": 5,
      "status": "待兑现",
      "note": ""
    }
  },
  "resources": {
    "防爆手电": {
      "holder": "陆远",
      "status": "电量剩余 30%",
      "source_chapter": 1,
      "last_change": "第 3 章地下车库照明消耗"
    }
  }
}
```
