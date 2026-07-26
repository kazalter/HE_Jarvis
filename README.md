# Jarvis Desktop Agent

Jarvis Desktop Agent 是一个面向 Windows 的本地优先桌面助手。当前版本为 **0.6.0**，完成了基础本地 Skill、安全网关、可选 LLM 结构化兜底，以及按键式本地语音输入输出。

## 设计原则

- 本地规则和 Skill 优先
- 简单命令零 Token
- 未识别指令才允许调用 LLM
- LLM 输出必须通过 Pydantic 结构校验
- 所有 Skill 执行必须经过 SafetyGuard
- 不使用无限 ReAct 或自主规划循环
- 语音采用按键录音，不持续监听麦克风

## 当前能力

- AppSkill：打开、关闭、检查配置中的 Windows 应用
- FileSkill：在允许目录中搜索、打开和查看文件
- SystemSkill：CPU、内存、磁盘、电池、进程摘要和音量控制
- TimeSkill：本地时间、日期和非阻塞计时器
- WebSkill：默认浏览器搜索和安全 URL 打开
- TodoSkill：SQLite 本地待办管理
- DataSkill：受限 CSV/Excel 字段、缺失值、统计、聚合与图表导出
- Ollama Provider
- OpenAI-compatible Chat Completions Provider
- Local-first IntentRouter 与结构化 LLM Router
- 最近上下文和输入/输出 Token 预算
- Faster Whisper 按键式本地语音识别
- Whisper 繁体转简体、Beam Search、命令热词和低置信度拦截
- 可选项目内 CUDA 12 运行库与 `large-v3` GPU 高精度识别
- 可关闭的 Windows SAPI TTS
- `LOW / MEDIUM / HIGH / CRITICAL` 风险策略
- PySide6 小型交互窗口与安全配置摘要
- Windows 系统托盘和 `Ctrl + Alt + J` 全局快捷键
- 桌面端一次性点击录音，CLI 继续作为回退入口

当前不包含持续监听、唤醒词、文件删除、关机重启、任意 Shell、代码执行或浏览器自动化。

## 环境要求

- Windows 10 或 Windows 11
- Windows PowerShell 5.1 或 PowerShell 7
- Python 3.11 或 Python 3.12

## 安装与启动

```powershell
.\scripts\setup.ps1
.\scripts\run-desktop.ps1
```

CLI 回退入口：

```powershell
.\scripts\run.ps1
# 或
.\.venv\Scripts\python.exe -m jarvis
```

PowerShell 脚本使用纯 ASCII，兼容 Windows PowerShell 5.1 的默认脚本编码行为。安装脚本默认使用清华 PyPI 镜像安装依赖；可通过 `-IndexUrl` 覆盖。Whisper 模型仅在第一次使用语音时下载。

## 桌面窗口

桌面端与 CLI 使用同一个 `JarvisRuntime`，不会绕过 Registry 或 SafetyGuard：

- 关闭窗口时隐藏到系统托盘
- 单击托盘图标或按 `Ctrl + Alt + J` 显示/隐藏
- 点击“开始语音”后录音，再次点击才停止并识别
- “设置摘要”只显示非敏感配置，不展示 API Key
- 托盘菜单可显式退出

桌面配置位于 `config/settings.yaml` 的 `desktop` 段。详细说明参见 [docs/desktop.md](docs/desktop.md)。

## 本地命令示例

```text
现在几点
今天几号
设置一个 5 分钟计时器

打开 Chrome
打开 VS Code
关闭记事本
Chrome 开了吗

打开下载文件夹
查找桌面上的 PDF
打开名为项目计划书的文件

查看 CPU 使用率
查看内存使用率
还有多少磁盘空间
查看当前运行进程
把音量调低

搜索 SQL 窗口函数
打开 GitHub

添加待办：明天下午复习 SQL
查看待办
把复习 SQL 标记为完成

数据字段 sales.csv
数据缺失 sales.xlsx
描述统计 sales.csv
数据聚合 sales.csv 分组列=部门 数值列=销售额 方法=总和
数据图表 sales.csv 类型=柱状图 分组列=部门 数值列=销售额 方法=平均值
```

以上明确命令不会调用 LLM。

## 启用按键语音

复制并编辑本地环境变量：

```powershell
Copy-Item .env.example .env
```

```dotenv
JARVIS_SPEECH_ENABLED=true
JARVIS_WHISPER_MODEL=small
JARVIS_WHISPER_DEVICE=cpu
JARVIS_TTS_ENABLED=false
```

启动后输入：

```text
Jarvis > /voice
Jarvis：录音已开始，请说话。
按 Enter 停止录音 >
```

再次按 Enter 后才会转写和执行。也可以输入 `voice` 或 `语音`。麦克风、模型或 TTS 不可用时会自动保留文字模式。详细说明参见 [docs/speech.md](docs/speech.md)。

### 高精度 GPU 语音（可选）

8 GB 以上 NVIDIA 显存建议使用 `large-v3 + CUDA + int8_float16`。CUDA 包从清华 PyPI 镜像安装，模型从 Hugging Face 国内镜像下载并保存在项目内：

```powershell
.\scripts\setup-gpu.ps1
.\scripts\download-whisper-model.ps1 -Model large-v3
```

然后在 `.env` 中设置：

```dotenv
JARVIS_WHISPER_MODEL=data/models/whisper/faster-whisper-large-v3
JARVIS_WHISPER_DEVICE=cuda
JARVIS_WHISPER_COMPUTE_TYPE=int8_float16
```

没有 NVIDIA GPU 时继续使用默认 `CPU + int8`。模型和 CUDA 依赖都不会提交到 Git。

## 启用 Ollama

LLM 默认关闭，因此未安装 Ollama 或未配置 API 时，本地 Skill 仍可正常运行。

准备本地模型：

```powershell
ollama pull qwen3
```

复制环境变量示例：

```powershell
Copy-Item .env.example .env
```

编辑 `.env`：

```dotenv
JARVIS_LLM_ENABLED=true
JARVIS_LLM_PROVIDER=ollama
JARVIS_LLM_MODEL=qwen3
JARVIS_LLM_BASE_URL=http://localhost:11434
```

## 启用 OpenAI-compatible API

```dotenv
JARVIS_LLM_ENABLED=true
JARVIS_LLM_PROVIDER=openai_compatible
JARVIS_LLM_MODEL=your-model
JARVIS_LLM_BASE_URL=https://your-provider.example/v1
OPENAI_API_KEY=your-secret
```

API Key 只能放在环境变量或本地 `.env`，不要写入 `settings.yaml`。`.env` 已被 Git 忽略。

详细说明参见 [docs/llm.md](docs/llm.md)。

## LLM 路由安全

```text
输入
 → RuleRouter
 ├─ 本地匹配 → SkillRegistry → SafetyGuard → Skill
 └─ 未匹配且 LLM 已启用
      → 单次 LLM 调用
      → Pydantic JSON 校验
      ├─ use_skill → SkillRegistry → SafetyGuard → Skill
      └─ chat → 返回回答
```

模型不能：

- 自行确认高风险操作
- 调用未注册 Skill
- 执行 Shell 或生成代码运行
- 绕过路径限制
- 绕过 SafetyGuard

## 配置与数据

- 主配置：`config/settings.yaml`
- 应用别名：`config/app_aliases.yaml`
- SQLite：`data/jarvis.db`
- 日志：`data/logs/jarvis.log`
- 图表导出：`data/outputs/`
- 本地密钥：`.env`

文件搜索和数据读取默认仅限 Desktop、Downloads 和 Documents。DataSkill 只接受 `.csv/.xlsx/.xls`，并限制文件大小、行列数和聚合结果数。

## 测试

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check src tests
```

Provider 测试使用 `httpx.MockTransport`，不会访问真实 LLM 服务。应用启动、文件打开、进程关闭、浏览器、音量、录音、STT 和 TTS 单元测试均使用模拟对象。DataSkill 测试使用临时 CSV/Excel 和临时图表目录。PySide6 窗口、一次性语音按钮、托盘关闭策略和全局快捷键使用离屏或模拟后端测试。

## 文档

- [Skill 说明](docs/skills.md)
- [安全设计](docs/security.md)
- [LLM Provider 与路由](docs/llm.md)
- [按键语音与 TTS](docs/speech.md)
- [DataSkill 本地数据分析](docs/data.md)
- [Windows 桌面窗口与托盘](docs/desktop.md)

## MVP 状态

阶段一至阶段六均已完成：本地 Skill、安全执行链、结构化 LLM 兜底、按键语音、DataSkill、桌面窗口、托盘和全局快捷键均可用。持续监听、唤醒词、任意代码执行和危险系统操作明确不属于本 MVP。
