---
name: cross-os-project-mover
description: 将本地 Windows Python 命令行项目适配到 Ubuntu，检查路径、大小写、启动脚本和环境重建问题，在项目副本中修改并用真实 Linux 运行结果验收。适用于 Windows 到 Ubuntu/WSL2 的迁移、迁移前检查和迁移后验证。
---

# Windows—Ubuntu 项目搬家助手

首版面向 Python 3.10+ 命令行项目。脚本只用标准库，模型负责理解业务和适配代码，脚本负责取证、隔离复制及实际验收。

## 工作方式

- 要求迁移：执行扫描、创建副本、适配、Ubuntu 验收及报告。
- 只要求检查：扫描后报告线索，不修改项目。
- 只要求验收：读取验收文件，在指定目标环境执行验证。
- Windows 专属 API、二进制扩展不能机械转换；定位受影响功能，说明需要的移植工作。不得通过删除功能获得通过。

首版不覆盖双系统安装、分区、驱动、C++、ROS、GPU 和图形应用。迁移副本不是包含所有文件及 Git 历史的备份。

## 1. 明确输入与验收

确认源目录、目标目录和入口。有 `verification.json` 就先读取它。其他项目根据 README、现有测试和需求，在修改前建立验收文件。格式见 [迁移规则与验收格式](references/migration-rules.md)。

所有命令使用完整且正确引用的路径。Windows 通常用 `python`，Ubuntu 用实际检测到的 `python3` 或虚拟环境 Python。下面 `<skill>` 指本 SKILL.md 所在目录。

## 2. 扫描与核实

```text
python <skill>/scripts/scan_project.py --project <source> --output <outputs>/scan-before.json
```

查看 findings、skipped、unreadable 和 coverage。扫描提示是证据线索；结合代码确认路径含义，不承诺覆盖动态路径和所有兼容性问题。如需 Windows 基线，用原运行方式或验收器的 `--cwd project` 模式实测，不能把 Windows 结果当成 Linux 结果。

## 3. 创建源代码副本

```text
python <skill>/scripts/stage_project.py --source <source> --destination <new-target>
```

目标必须是新目录，不能与源目录重叠。脚本排除虚拟环境、Git 内部目录、生成文件、编译产物、常见凭据及符号链接。查看目标 `.migration/staging.json`；若需要被排除的文件，明确处理并记录。后续只修改副本，保留源项目及原始验收标准。

## 4. 适配

读取 [迁移规则](references/migration-rules.md)，使用正常文件编辑工具实施适配：

- 基于项目位置或明确配置定位数据，不全局替换反斜杠。
- 引用与实际文件大小写一致；多个候选或冲突时不猜测。
- 提供 Ubuntu 启动脚本：LF、正确引用路径、明确解释器；保留有用的 Windows 入口。
- 在目标系统重建虚拟环境，不复制 Windows `.venv`。根据真实依赖安装，不把本机所有包塞进项目。
- 保持算法、输入、数值容差和验收要求。不能硬编码结果、降低标准或修改数据来获得通过。

适配后再次扫描，保存 scan-after.json，解释剩余提示。扫描无提示不等于业务运行成功。

## 5. 在目标系统验收

WSL2 下将目标项目放在 Ubuntu 主目录等区分大小写的 Linux 目录。用目标解释器调用：

```text
python3 <skill>/scripts/verify_project.py --project <target> --spec <original-verification.json> --require-linux --require-case-sensitive --cwd external --output <outputs>/validation.json
```

验收器用自己的 Python 启动程序，从外部临时工作目录运行，检查本次新生成的产物、JSON 数值与 CSV 结构。使用虚拟环境时须用该环境 Python 调用验收器。

从 Windows 经 WSL 执行时先确认发行版、Linux Python 和路径。`--require-linux` 检测实际平台，`--require-case-sensitive` 对目标目录实测。Windows 命令与 Linux 命令分开执行。

没有 Linux 执行环境就完成可做的适配，标为“Linux 运行待验证”，不伪造结果。根据真实失败修正后复检；同一原因连续两次复检失败，保存证据并报告阻塞，不无限重试。

## 6. 输出

生成 migration-report.md，列出：源与目标、范围和状态；问题位置与证据、修改及复检；系统、解释器、命令、退出码和产物检查；运行方式与剩余限制。链接扫描及 validation.json。

结论区分“静态适配完成”“运行待验证”“运行失败”和“指定 Linux 用例通过”。只对实际验证过的范围给出通过结论。

## 检查清单

- 原项目未被适配操作覆盖，排除项已查看。
- 路径、大小写、启动方式和必要依赖已结合上下文处理。
- 业务逻辑、数据、容差及验收标准保持一致。
- Linux 平台、解释器和目录大小写行为有证据。
- 外部目录启动通过，结果是本次生成，数值与结构符合原标准。
- 未验证事项、失败和日志如实保留。
