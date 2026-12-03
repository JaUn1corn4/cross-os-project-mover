# Cross-OS Project Mover

一个 Codex skill，用于把 Windows 上的 Python 命令行项目迁到 Ubuntu 或 WSL2。Codex 在项目副本中适配代码，再使用目标环境的 Python 运行项目，按原定标准检查本次生成的结果。

## 适用范围

- Python 3.10+ 命令行项目，迁移方向为 Windows → Ubuntu / WSL2。
- 检查 Windows 绝对路径、文件名大小写、启动脚本和虚拟环境等兼容性问题。
- 支持仅检查、迁移并验收，以及仅在目标环境验收。C++、ROS、GPU、图形应用、系统安装与驱动配置超出当前范围。

## 安装与调用

把仓库下载或克隆到 Codex 的用户 skills 目录中，文件夹命名为 `cross-os-project-mover`。Windows 上可放在 `%USERPROFILE%\.codex\skills\cross-os-project-mover`（使用自定义 `CODEX_HOME` 时放在其 `skills` 目录下）。确认该文件夹的根目录包含 [SKILL.md](SKILL.md)。

在 Codex 中调用 `$cross-os-project-mover`，给出源项目目录、目标位置、程序入口和预期结果。只想做迁移前扫描时，说明「仅检查」。已有 `verification.json` 时可直接提供，否则按 [验收格式](references/migration-rules.md#verificationjson-v1) 根据现有测试或预期产物确定标准。

## 工作流程

1. 扫描源项目，报告兼容性线索以及跳过的文件。
2. 创建迁移副本，记录被排除的虚拟环境、Git 内部目录和常见生成文件。
3. 由 Codex 在副本中修正路径、大小写和入口，在 Linux 中按项目依赖重建虚拟环境。
4. 在目标系统上从外部临时工作目录启动项目，检查退出码和本次生成的 JSON / CSV 产物。
5. 汇总修改和验证证据。目标 Linux 环境不可用时，报告「Linux 运行待验证」。

脚本仅使用 Python 标准库，待迁移项目仍需安装自己的依赖。WSL2 验收时建议把副本放在 Linux 主目录下，验收器可以实际检测目标目录是否区分大小写。复杂行为应以项目自身的测试为准。

## 仓库结构

| 文件 | 用途 |
| --- | --- |
| [SKILL.md](SKILL.md) | Codex 执行流程与完整命令 |
| [scripts/scan_project.py](scripts/scan_project.py) | 扫描兼容性线索 |
| [scripts/stage_project.py](scripts/stage_project.py) | 建立迁移副本并记录排除项 |
| [scripts/verify_project.py](scripts/verify_project.py) | 执行目标项目并检查产物 |
| [references/migration-rules.md](references/migration-rules.md) | 迁移规则与验收文件格式 |
| [agents/openai.yaml](agents/openai.yaml) | Codex 展示配置 |
