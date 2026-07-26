# Skill 开发与使用

## 统一接口

所有 Skill 继承 `BaseSkill`，并实现：

- `match(text) -> SkillMatch`：本地匹配并提取参数
- `execute(text, **parameters) -> SkillResult`：执行但不直接打印
- 可选 `risk_level(...) -> RiskLevel`：在执行前声明风险等级
- `descriptor() -> SkillDescriptor`：仅向 LLM 暴露一句话描述和必要参数格式

Skill 只能通过 `SkillRegistry.execute()` 执行。Registry 会先调用 `SafetyGuard`，因此禁止绕过 Registry 直接连接 CLI。LLM Router 只读取 `descriptor()`，不会接收 Skill 源码。

## 当前 Skill

### AppSkill

- 打开配置应用
- 关闭配置应用
- 检查运行状态
- 别名和候选路径位于 `config/app_aliases.yaml`
- 发现顺序：配置路径、PATH、开始菜单、Windows App Paths 注册表

关闭应用为 `MEDIUM` 风险。启动过程不会使用 `shell=True`。

### FileSkill

- 打开允许目录
- 搜索文件
- 打开文件
- 查看文件信息

搜索根目录由 `paths.allowed_search_directories` 配置。每个候选路径都会解析后检查是否位于允许根目录中；不会扫描整个磁盘，也未实现删除、移动或覆盖。

### SystemSkill

- CPU、内存、磁盘、电池状态
- 最多返回 10 个进程摘要
- 使用固定 Windows 虚拟键调节音量

未实现关机、重启、注销、结束任意进程或系统设置修改。

### TimeSkill

- 当前本地时间
- 当前本地日期
- 1 秒到 24 小时的非阻塞计时器；到时使用 Windows 系统提示音

### WebSkill

- 使用默认浏览器搜索
- 打开配置站点或显式 HTTP/HTTPS URL

不执行自动点击、登录、表单填写或网页脚本。

### TodoSkill

- 新增、查看、完成、删除待办
- 使用参数化 SQLite 查询
- 简单识别“今天”和“明天”日期

待办修改属于 `MEDIUM` 风险。待办删除不等同于文件删除。

### DataSkill

- 读取允许目录中的 CSV、XLSX 和 XLS
- 展示字段、类型、非空数量和缺失数量
- 缺失值比例与描述统计
- 白名单分组聚合：`sum/mean/count/min/max/median`
- 白名单图表：柱状图、折线图和直方图

读取和分析为 `LOW` 风险；图表导出为 `MEDIUM` 风险。输入受文件大小、行数、列数和分组结果数限制，输出固定在 `data/outputs/`。不执行任意 Python、Shell 或模型生成代码。完整命令参见 [data.md](data.md)。

## 新增 Skill

1. 在 `src/jarvis/skills/` 新建模块并继承 `BaseSkill`。
2. 为外部参数和输出使用现有 Pydantic 模型，必要时新增模型。
3. 正确声明风险等级。
4. 在 `build_registry()` 中注册。
5. 添加匹配、成功、失败和安全边界测试。
6. 确保 Skill 不直接打印、不互相调用、不执行模型生成代码。
