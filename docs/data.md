# DataSkill 本地数据分析

## 支持范围

DataSkill 只读取允许目录中的 `.csv`、`.xlsx` 和 `.xls` 文件，提供以下固定操作：

| 操作 | 命令示例 |
|---|---|
| 字段和类型 | `数据字段 sales.csv` |
| 缺失值 | `数据缺失 sales.xlsx` |
| 描述统计 | `描述统计 sales.csv` |
| 分组聚合 | `数据聚合 sales.csv 分组列=部门 数值列=销售额 方法=总和` |
| 图表 | `数据图表 sales.csv 类型=柱状图 分组列=部门 数值列=销售额 方法=平均值` |

包含空格的路径或字段名应使用引号：

```text
数据字段 "C:\Users\me\Downloads\quarter sales.xlsx"
数据聚合 sales.csv 分组列="销售部门" 数值列="销售金额" 方法=平均值
```

## 白名单

聚合方法仅允许：

- `sum` / 总和 / 求和
- `mean` / 平均值
- `count` / 计数
- `min` / 最小值
- `max` / 最大值
- `median` / 中位数

图表类型仅允许：

- `bar` / 柱状图 / 条形图
- `line` / 折线图
- `histogram` / 直方图

柱状图和折线图需要分组列与数值列；直方图只需要数值列。图表使用非交互 Matplotlib 后端写入 `data/outputs/`。

## 资源限制

默认配置：

```yaml
data:
  enabled: true
  output_directory: data/outputs
  max_file_size_mb: 50
  max_rows: 100000
  max_columns: 200
  max_group_results: 100
```

CSV 按 UTF-8 BOM、UTF-8 和 GB18030 兼容方式读取。读取时使用最大行数加一进行越界检测，不会无界加载数据。图表最多绘制 `max_group_results` 组。

## 路径和代码安全

- 输入文件必须位于 `paths.allowed_search_directories` 配置的目录内。
- 绝对路径和搜索结果都经过 `Path.resolve()` 与 `Path.is_relative_to()` 校验。
- 拒绝 `..` 路径跳转和不支持的扩展名。
- 导出路径由 Jarvis 生成，不能由用户或 LLM 指定。
- Pydantic 拒绝额外参数，包括 `code`、`python`、`shell` 等字段。
- DataSkill 不调用 `eval`、`exec`、Shell、PowerShell 或 Jupyter，不运行模型生成的代码。
- 原始数据内容不写入日志、对话数据库或 LLM Prompt。
