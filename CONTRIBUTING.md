# Contributing

1. **禁止提交真实稿件、私人 Obsidian 笔记、API Key、Token 或未经授权语料**。
2. 所有修改必须遵守质量优先级：**逻辑 → 连续性 → 理解 → 语言完整性 → 节奏与文风 → 字数**。
3. 修改 `scripts/` 或 `schemas/` 时，必须同步运行并通过安全、路由、缺陷与性能测试：
   ```bash
   python tests/unit/test_safety.py -v
   python tests/unit/test_four_defects.py -v
   python tests/routing/run_routing_eval.py
   python tests/integration/test_context_and_packet.py -v
   python tests/integration/test_serial_simulation.py -v
   python tests/integration/test_performance.py -v
   ```
4. 新增机制包或技法包禁止包含可识别原句、标志台词、独特道具、角色关系组合或可直接迁移的句式库。
5. 未经人工盲评验证，不得在 PR 或文档中宣称“主观小说质量已证明提升”。
