<p align="center">
  <h1 align="center">ResearchTrace</h1>
  <p align="center"><strong>本地优先的计算研究黑匣子。</strong></p>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="许可证"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.10--3.13-blue" alt="Python 3.10 至 3.13"></a>
</p>

<br />

---

## 🪟 Windows 安装程序候选版

Windows 用户可以使用本地构建的
`dist/windows/ResearchTrace-Setup-0.1.0.exe`。安装程序按当前用户安装，创建
ResearchTrace 启动、停止和卸载的开始菜单快捷方式，并可选创建桌面快捷方式。
安装后不需要预装 Python、Node.js 或 npm。安装过程和首次运行无需联网，因为安装
程序已经包含 CPython 3.13.2、经过审计的 ResearchTrace Wheel、全部运行依赖、迁移
和正式 SPA。

该候选版已在当前 Windows 环境完成静默安装、首次启动、单实例复用、仅回环监听、
优雅停止、卸载、用户数据保留和重装验证。安装程序没有代码签名，Windows 可能显示
信誉提示；它是等待独立审计的候选版，不是正式发布。详见
[Windows 启动器与安装程序](docs/WINDOWS_LAUNCHER_AND_INSTALLER.md)。

最低安装限制为 Windows 10。已验证平台是 Windows 10 22H2 x64；Windows 11
在技术上允许安装，但尚未完成独立验证；Windows 8.1 及更早版本会被拒绝。构建依赖
由 `uv.lock` 精确锁定，构建脚本根据自身位置定位项目，不依赖固定绝对路径。安装程序
未签名，因此 SmartScreen 可能提示；安装和首次启动均无需联网。

最新的第二次独立收口审计已拒绝上一版 Windows 候选中的 Runtime RECORD 与
sanitizer 来源链。替代构建流程会逐字节保留全部锁定第三方 Wheel 成员，验证 33 个
RECORD，并把有哈希来源证明的第三方上游路径与本机路径泄漏分开报告。旧的
`b8103e...` 安装程序哈希仅是历史基线；只有重新构建出哈希不同的新 EXE 并重新
生成完整动态 freeze 证据后，安装程序才可交给独立复核。Ubuntu CI 实际运行、
Windows 11、代码签名、SmartScreen 信誉和正式发布仍未验证。

四种使用方式彼此独立：

1. 源码检出运行：开发者使用 editable Python 安装和前端工具链。
2. 本地 Wheel 安装：把经过审计的 Wheel 安装到用户管理的 Python 环境。
3. Windows 安装程序：使用自包含的当前用户 EXE，不需要系统 Python 或 Node.js。
4. 未来 PyPI 安装：当前不可用；ResearchTrace 尚未发布到 PyPI。

---

## 🛡️ Pre-Wheel 安全状态

2026-07-29 已重新核验安全与交付一致性。前端使用的 React Router 7.18.1
仍落在已知公告的受影响版本范围内；Python 元数据声明为 `>=3.10,<3.14`。
该公告影响不稳定 RSC API；ResearchTrace 仅使用声明式 SPA API，未使用受影响
的不稳定 RSC API，源码和正式 bundle 中均不存在该调用面。当前只接受其作为
Pre-Wheel 技术验证阶段的有条件风险，不代表正式发布无风险，并继续保持
`release_ready=false`。本检查点不进行 React Router 8 或 React 19 破坏性迁移。
开发工具链漏洞仍需后续破坏性升级任务处理。CI 工作流已存在并通过静态检查，
但尚未实际运行验证。

Wheel 审计现已改为确定性识别 Windows、Linux 和 macOS 本地用户路径形状，
不再把当前用户名作为普通单词全局匹配。回归测试和未变化 Wheel 的真实审计均
已通过。获得授权后，Wheel-only Verifier 已在源码树外通过 18/18，外部环境已
删除。本轮独立审计收口仍为部分完成，唯一原因是三个测试缓存根的普通删除受
Windows ACL 阻塞；本轮没有修改 ACL 或所有权。既有 installed-wheel 验证仍然
有效，但继续保持 `release_ready=false`。

---

## 🔎 问题背景

计算研究实验难以复现。研究人员在数天或数周内不断修改代码、调整超参数、切换数据集并运行实验——但每次运行的精确条件往往随之丢失。手动记录容易出错，而重量级平台则需要代码改造或基础设施投入。

---

## 🧭 ResearchTrace 的作用

ResearchTrace 包装你现有的实验命令，自动捕获理解、比较和复现实验运行所需的一切信息——无需修改你的代码。

```bash
rtrace init
rtrace run -- python train.py --seed 42 --lr 0.001
rtrace run -- python train.py --seed 42 --lr 0.01
rtrace compare <run1> <run2>
rtrace open
```

ResearchTrace 记录以下内容：命令、时间、退出状态、Git 状态、环境变量、日志、文件变更、制品和确定性指标——全部存储在本地 SQLite 中。

---

## ✅ 已验证的使用方式

当前已验证方式包括 **Windows 源码检出运行**，以及把**本地 Wheel 安装到
Windows 全新 Python 3.13 虚拟环境**。本地 Wheel 已分别通过官方 PyPI 在线
依赖解析安装和预先准备 wheelhouse 的离线安装验证。Linux 和 macOS 的
installed-wheel 运行验证尚未完成。ResearchTrace 尚未发布到 PyPI，因此当前
不把未来的 `pip install researchtrace` 声明为可用安装方式。

```powershell
# 在 Windows 源码检出目录中
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
cd web
npm ci
npm run build
cd ..

# 初始化并使用 ResearchTrace
rtrace init
rtrace run -- python train.py --seed 42
rtrace list
rtrace show <run-id>
rtrace open
```

本地 Wheel 的构建和安装方式如下；该过程不会发布软件包：

```powershell
# 在源码检出目录中只构建 Wheel
uv build --wheel

# 在全新环境中安装本地 Wheel
py -3.13 -m venv .wheel-venv
.\.wheel-venv\Scripts\python.exe -m pip install `
  .\dist\researchtrace-0.1.0-py3-none-any.whl
.\.wheel-venv\Scripts\rtrace.exe --help
```

本地 Wheel 安装与 editable 源码检出安装不同，也与未来的 PyPI 安装不同。
验证详情见
[Wheel 与 installed-wheel 验证](docs/WHEEL_AND_INSTALLED_WHEEL_VERIFICATION.md)。

---

## ✨ 核心特性

- **零侵入捕获** — 包装任意命令，无需导入 SDK
- **自动溯源** — Git 状态、环境变量、文件变更、制品
- **确定性指标** — 从 `RTRACE_METRIC` 协议、JSON、CSV 或日志中提取
- **隐私优先** — 默认仅本地存储，自动脱敏，无遥测
- **跨平台设计** — Windows 源码检出和本地 Wheel 已验证；Linux 和 macOS 运行验证尚未完成
- **快速 Web 界面** — 时间线、运行详情、对比、报告
- **CLI + API + Web** — 从终端、脚本或浏览器使用
- **内容寻址存储** — 去重的制品存储

---

## 📊 对比

| 特性 | ResearchTrace | Git | MLflow | DVC | 手动笔记 |
|------|:---:|:---:|:---:|:---:|:---:|
| 零侵入捕获 | 是 | 否 | 否 | 否 | 不适用 |
| 自动 Git 状态 | 是 | 部分 | 是 | 是 | 否 |
| 环境捕获 | 是 | 否 | 是 | 否 | 否 |
| 文件变更检测 | 是 | 部分 | 否 | 是 | 否 |
| 日志捕获与脱敏 | 是 | 否 | 是 | 否 | 否 |
| 本地优先（无需服务器） | 是 | 是 | 否 | 是 | 是 |
| 无遥测 | 是 | 是 | 否 | 是 | 是 |
| Web 界面 | 是 | 否 | 是 | 否 | 否 |
| 指标对比 | 是 | 否 | 是 | 部分 | 否 |
| 支持离线使用 | 是 | 是 | 部分 | 是 | 是 |

---

## 🏗️ 架构

```
CLI / API / Web
      |
应用服务层
      |
领域模型与接口
      |
采集器 | 仓库 | 对象存储 | 适配器
```

- **CLI**：基于 Typer 的命令行界面
- **API**：基于 FastAPI 和 Pydantic 模型
- **Web**：React + TypeScript + Vite
- **存储**：SQLAlchemy 2.x + SQLite + 内容寻址对象存储
- **采集**：Git、环境变量、文件系统、进程、资源监控
- **指标**：面向插件的提取方式（显式协议、日志解析、JSON、CSV）
- **安全**：日志脱敏、密钥过滤、路径安全

---

## 🔒 隐私声明

- 所有数据默认仅保存在你的本地机器上
- 无遥测、无分析、无需账户
- 默认不记录密钥相关的环境变量
- 存储前自动对日志进行常见密钥模式脱敏
- Git 远程 URL 中的凭据会被自动剥离
- 完整详情参见 [docs/privacy.md](docs/privacy.md)

---

## ⚠️ 当前限制

- v0.1.0 针对非交互式计算工作负载进行了优化
- 交互式终端应用尚未完全支持
- 暂无内置远程同步功能（计划在未来版本中提供）
- 暂无 Jupyter Notebook 集成（计划中）
- GPU 监控为尽力而为模式（基于 nvidia-smi）

---

## 📖 文档

- [架构指南](docs/architecture.md)
- [数据模型](docs/data-model.md)
- [隐私政策](docs/privacy.md)
- [开发指南](docs/development.md)
- [插件开发](docs/plugin-development.md)
- [故障排除](docs/troubleshooting.md)
- [Wheel 与 installed-wheel 验证](docs/WHEEL_AND_INSTALLED_WHEEL_VERIFICATION.md)

---

## 🗺️ 路线图

参见 [ROADMAP.md](ROADMAP.md) 了解计划中的功能。

---

## 🛠️ 参与贡献

参见 [CONTRIBUTING.md](CONTRIBUTING.md) 了解开发环境搭建和贡献指南。

---

## 📄 许可证

Apache License 2.0 — 参见 [LICENSE](LICENSE)。
