# 独立权限模型（Permissions）

## 1. 9 项独立 Scope

| Scope | 默认状态 | 用途 | 命令行显式授权 |
|---|---|---|---|
| `context:chat` | 允许 | 读取当前对话内提供的文本 | 默认 |
| `context:project:read` | 允许 | 只读访问 `<PROJECT_DIR>` | 默认 |
| `draft:write` | 允许 | 原子写入 `<PROJECT_DIR>/drafts/` | 默认 |
| `project:memory:propose` | 允许 | 生成 `state-delta` 提案，不改 Canon | 默认 |
| `context:obsidian:read` | **默认关闭** | 只读检索显式指定的 Obsidian Vault | `--allow-obsidian-read --obsidian-vault <path>` |
| `project:memory:write` | **默认关闭** | 写入 `memory/` 正式台账 | `--allow-promote` |
| `chapter:promote` | **默认关闭** | 将定稿晋升至 `chapters/` | `--allow-promote` |
| `obsidian:write` | **默认关闭** | 写入 `<Vault>/ChapterFlow自动资产/` | `--allow-obsidian-write --obsidian-vault <path>` |
| `external:publish` | **永久禁止自动** | 任何外发、同步或上传 | 永不默认允许（硬拒 `exit=4`） |

## 2. 安全原则
- 显式传入无效 `--obsidian-vault` 时硬失败（`exit=3`），**严禁回退至其他 Vault**。
- Obsidian 读写必须分开授权：授予读权限不等同于授予写权限。
- `--dry-run` 必须零副作用：不创建目录、不写目标文件、不写缓存。
- 未获 `chapter:promote` 时，草稿与报告均标记为 `UNCONFIRMED_PROPOSAL`，不得进入 Canon。
