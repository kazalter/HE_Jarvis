# 安全设计

## 执行链

```text
用户输入
  → Pydantic 长度与类型校验
  → RuleRouter 本地匹配
  → SkillRegistry
  → SafetyGuard
  → Skill.execute
```

Safety Guard 在 Skill 产生副作用之前运行。即使 Skill 由 LLM 选择，也不能绕过 Registry 和 Safety Guard。

## 风险等级

- `LOW`：查询状态、搜索文件、打开目录、打开应用或网页
- `MEDIUM`：关闭普通应用、调节音量、修改待办；允许执行并记录日志
- `HIGH`：必须输入完整短语“确认执行”后才能继续
- `CRITICAL`：即使确认也拒绝执行

CLI 不接受模糊的“是”“好”等作为高风险确认，避免语音转写或误输入触发操作。

## 当前默认禁用

- 文件删除、覆盖和批量移动
- 任意 Shell、PowerShell 或脚本执行
- 关机、重启、注销
- 任意进程结束
- 管理员操作
- 关键注册表修改
- 软件安装和卸载

这些命令没有对应 Skill，因此会保持未匹配状态。

## 路径安全

- 文件搜索仅访问配置中的 Desktop、Downloads、Documents 或显式允许目录。
- 使用 `Path.resolve()` 获取规范路径。
- 使用 `Path.is_relative_to()` 验证路径仍在允许根目录中。
- 搜索结果再次进行包含关系验证，避免链接或目录穿越越界。
- 不扫描磁盘根目录。

## 数据分析安全

- DataSkill 仅接受允许目录内的 `.csv/.xlsx/.xls`。
- 配置限制文件大小、最大行列数和聚合结果数，避免无界加载。
- 聚合方法和图表类型使用 Pydantic `Literal` 白名单；额外字段一律拒绝。
- 图表文件名由 Jarvis 生成，只写入项目内 `data/outputs/`。
- 不支持 `eval`、`exec`、Python 代码、公式执行、Shell 或用户指定输出路径。
- 原始表格内容不会进入日志、对话数据库或 LLM Prompt。

## 网页与进程安全

- WebSkill 只允许 `http` 和 `https`。
- 拒绝 URL 中嵌入用户名或密码。
- AppSkill 使用参数数组或 Windows `startfile`，不使用 `shell=True`。
- AppSkill 只能关闭配置中声明的进程名。

## LLM 输出安全

- 模型只能返回 `use_skill` 或 `chat` 结构化 JSON。
- Pydantic 拒绝未知字段、未知 Skill 和不合法数据类型。
- 低置信度选择不会执行。
- `confirmed` 参数禁止由模型提供，高风险确认只能来自 CLI 用户输入。
- Prompt 不包含 Skill 源码、完整文件内容或全部历史。
- 不提供 Shell、文件删除、关机或代码执行 Skill。

## 语音安全

- 不持续监听，不实现唤醒词；只有用户输入 `/voice` 后才打开麦克风。
- 原始录音只保存在内存中，不写入文件、SQLite 或日志。
- 过短、空白、低置信度和语言不确定的转写不会进入路由。
- 中文转写先进行本地繁转简，再经过与文字输入相同的 Pydantic 校验和安全链。
- 麦克风、Whisper 或 TTS 失败时自动回退到文字模式。
- 高风险操作不能通过语音自动确认，仍需 CLI 精确输入“确认执行”。

## 桌面界面安全

- 桌面窗口和 CLI 共享同一 Runtime、SkillRegistry 和 SafetyGuard。
- `Ctrl + Alt + J` 使用 Windows `RegisterHotKey`，不使用低级键盘钩子，也不记录按键。
- 界面显示用户或模型文本前进行 HTML 转义。
- 设置摘要不读取或显示 API Key。
- 桌面语音按钮保持一次性按键录音；隐藏到托盘不会启动麦克风。
- 后台工作线程不能直接执行 Skill，必须通过 DesktopSession 和 Registry。

## 敏感信息

- API Key 只从指定环境变量读取，不允许写入配置 YAML。
- `.env` 和数据库被 Git 忽略。
- 日志记录路由、Skill、风险等级、Token 数量、结果和耗时，不记录 API Key、Prompt、文件正文或数据库完整内容。
