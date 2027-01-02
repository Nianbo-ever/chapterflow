# 锚段库规范与标签标准（Anchor Bank）

- **服务指标**：完读率（写前语感校准，解决“活人感”与声音连续性）
- **来源优先级**：① 作者自有满意稿件（`<PROJECT_DIR>/distill/author/anchors.json`）> ② 蒸馏抽象风格锚（只存节奏/句式特征，绝不存第三方原文）> ③ 本仓库原创 `eval` 场景示范锚段（`distill/anchors/anchors.json`）。
- **版权铁律**：严禁收录任何第三方小说原文或角色专名。

## 强制入库标签标准（缺任意一项不得入库，`assemble_pack.py` 自动过滤）
每段锚段必须包含：
- `function`：七类功能之一（`开场` / `博弈` / `兑现` / `喘息` / `章末` / `修辞` / `意境`）
- `emotion_arc`：具体情绪走向（如 `日常→警觉`、`压抑→反制`、`松弛→寒意`）
- `syntax_features`：可执行的句式特征（如 `首段<=60字 / 短句为主 / 动作替代心理`）
- `positioning`：适用定位（`入局` / `推进` / `兑现` / `喘息` / `反转` / `高潮`）
- `tone`：对接八维风格指纹的情感色调（`cold_grim` / `tense_urgent` / `humorous_light` / `warm_tender`）

## 七类功能库容（每类 5 段，共 35 段，含 5 段修辞锚点 + 5 段意境发动机范文）
全部存储于 [anchors.json](anchors.json)，执笔时由 `scripts/assemble_pack.py` 结合场景定位、八维指纹色调与 MMR（相关性-冗余权衡）自动选出 1–2 段注入正向执笔包，并在包头标注来源与功能标签。
