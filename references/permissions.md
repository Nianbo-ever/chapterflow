# 独立权限模型（Permissions）

> **单一事实源**：本表与 `config/defaults.json`、`SKILL.md` 严格同步，由 `tests/unit/test_safety.py` 的防漂移测试自动核验；修改任何一处必须同步更新其余两处。

## 1. 9 项独立 Scope

| Scope | 默认状态 | 用途 | 命令行显式授权 |
|---|---|---|---|
| `context:chat` | 允许 | 读取当前对话内提供的文本 | 默认 |
| `context:project:read` | 允许 | 只读访问 `<PROJECT_DIR>` | 默认 |
| `project:memory:propose` | 允许 | 生成 `state-delta` 提案，不改 Canon | 默认 |
| `draft:write` | **默认关闭** | 原子写入 `<PROJECT_DIR>/drafts/` | `--allow-draft-write` |
| `context:obsidian:read` | **默认关闭** | 只读检索显式指定的 Obsidian Vault | `--allow-obsidian-read --obsidian-vault <path>` |
| `project:memory:write` | **默认关闭** | 写入 `memory/` 正式台账 | `--allow-promote` / `--allow-canon-write` |
| `chapter:promote` | **默认关闭** | 将定稿晋升至 `chapters/` | `--allow-promote` |
| `obsidian:write` | **默认关闭** | 写入 `<Vault>/ChapterFlow自动资产/` | `--allow-obsidian-write --obsidian-vault <path>` |
| `external:publish` | **永久禁止自动** | 任何外发、同步或上传 | 永不默认允许（硬拒 `exit=4`） |

## 2. 安全原则
- **否定句进入运行时 `explicit_denied`**：路由层解析出的否定约束（如“不要写”“不要同步”“不要回写 Obsidian”“不要定稿”“不要读 Obsidian”）输出 `explicit_denied` 字段，可通过 `PermissionSet.from_grants(..., denied_scopes=explicit_denied)` 硬拦写操作（`deny` 绝对优先于 `grant`）。
- **宿主密钥文件默认隔离（防自签）**：`CHAPTERFLOW_REQUIRE_KEY_FILE` 默认为开启（`"1"`）；`approved`/`promoted`/`published` 状态签发必须使用位于 `<PROJECT_DIR>` 与 `<SKILL_DIR>` 之外的 `CHAPTERFLOW_APPROVAL_KEY_FILE`（密钥长度 `>= 24` 字符且禁弱口令），拒绝内联 `approval_key` 参数与环境变量裸密钥。
- **未确认同步令牌值校验**：`sync_obsidian.py --allow-unconfirmed-proposal` 除要求 `--unconfirmed-reason` 外，必须由宿主注入 `CHAPTERFLOW_EXPECTED_SYNC_TOKEN`（`>= 16` 字符）且 `CHAPTERFLOW_UNCONFIRMED_SYNC_TOKEN` 经 `hmac.compare_digest` 精确匹配（不再仅验长度），并隔离写入 `未确认提案/`。
- **Obsidian 与边界保护**：显式传入无效 `--obsidian-vault` 硬失败（`exit=3`），严禁回退至其他 Vault；读写分开授权；`--dry-run` 零副作用；`context --out` 默认限制在 `<PROJECT_DIR>/drafts/` 内；`init --force` 须显式 `--allow-overwrite`。
- **所有写入口校验外部根**：`packet`、`propose-memory`、`context --out`、`init --force`、`promote --report`、`sync` 均以 `<PROJECT_DIR>` 或授权 Vault 为外部根校验边界，禁止用目标目录自身自证合法。
