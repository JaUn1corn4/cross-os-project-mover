# 迁移规则与验收格式

## 分工与支持范围

模型理解代码、提出最小修改并编辑副本；脚本收集证据、创建源代码副本和执行固定标准。支持 Python 3.10+ 命令行项目。内置标准只覆盖 JSON 顶层字段及 CSV 列名/行数，复杂行为应使用项目自己的测试，不能将通过内置检查等同于全面正确。

## 扫描提示

| rule | 证据与处理 |
|---|---|
| WINDOWS_ABSOLUTE_PATH | 盘符或 UNC 字面量；判断是否是实际资源路径，再配置化或改为项目路径 |
| WINDOWS_PATH_SEPARATOR | Python/JSON 字符串中的路径分隔符线索；不替换正则、转义或显示文字 |
| CASE_MISMATCH | 以项目根目录为基准找到唯一的大小写近似路径；核实实际解析基准 |
| CASE_COLLISION | 同一大小写折叠路径存在多个文件；需明确命名与引用 |
| WINDOWS_LAUNCHER | 有 bat/cmd 而无同名 sh；提供 Linux 运行入口 |
| CRLF_SHELL | sh 原始字节包含 CRLF；只将对应脚本规范为 LF |
| WINDOWS_API | 识别到部分 Windows 模块或 DLL API；需要功能级移植 |
| RECREATE_ENVIRONMENT | 排除的虚拟环境目录；在目标系统重新创建 |
| REBUILD_ARTIFACT | 排除的编译产物；获取 Linux 构建或重新编译 |

扫描器不执行源代码。动态拼接、间接配置、非 UTF-8 文件、超过 1 MiB 的文本、依赖求解、所有 Windows API 均可能超出检测能力。未发现问题不代表可运行。最多清点 5000 个文件，超限明确失败。

不跟随符号链接；不解析完整 .gitignore。默认排除目录及凭据模式见 scripts/_common.py，并始终报告 skipped。符号链接、被忽略的代码、平台二进制若为运行必需，必须单独记录和处理。源代码复制不是完整备份。

## 路径与脚本

Python 数据路径一般使用 Path(__file__).resolve().parent 作为明确基准，再拼接相对路径；配置、用户输入及包资源根据实际语义处理。输出目录也应有明确基准。不要把每条路径改成同一台 Ubuntu 的绝对主目录。

Shell 脚本以脚本所在目录定位项目，正确引用带空格和中文的路径，默认允许从其他目录调用。使用显式解释器；需要虚拟环境就通过环境内 Python 启动。用 bash 执行脚本与直接 ./执行需要执行权限是不同验证项目，报告应说明实际方式。

## verification.json v1

下面是字段说明：

- schema_version：1。
- entrypoint：项目内 .py 入口的相对 POSIX 路径。
- arguments：传给入口的字符串列表，默认空列表，不交给 Shell 解析。
- timeout_seconds：大于 0、最多 120 秒，默认 20。
- json_checks：每项含 path、非空 expected 顶层对象、abs_tolerance（默认 1e-6）。
- csv_checks：每项含 path、columns（精确列名顺序）、rows（数据行数）。

至少指定一种产物检查。所有入口及产物路径必须留在目标项目内，不接受绝对路径、反斜杠和 ..。不能将入口或验收文件作为输出。

验收器使用自身 sys.executable 执行项目；不自动安装软件。默认 cwd=external，在临时目录运行；cwd=project 可用于原 Windows 基线。输出必须在本次运行中创建或更新：比较运行前后的文件 mtime_ns、大小与哈希，避免把历史输出误判为本次成功。相同数值仍要求文件实际重写。

--require-linux 检查 platform.system 与 os.name；--require-case-sensitive 在目标目录内创建临时探针测试真实行为。二者不表示 Ubuntu 的所有功能均已验证，也不构成进程沙箱。验收会执行用户指定项目入口；应先查看入口及其影响。

退出码：扫描/复制正常为 0；验收通过为 0、用例失败为 1、参数或准备错误为 2。所有失败信息保留；不要为了获得 0 而降低标准。

## 官方依据

- Python 虚拟环境应在目标位置重新创建：https://docs.python.org/3/library/venv.html
- Git 换行规范及 eol 属性：https://git-scm.com/docs/gitattributes
- WSL 与普通 Linux 环境的差异：https://learn.microsoft.com/en-us/windows/wsl/faq
