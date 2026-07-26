from datetime import datetime
from pathlib import Path

import pandas as pd

from jarvis.safety.permissions import RiskLevel
from jarvis.skills.data_skill import DataSkill


def make_skill(tmp_path: Path, **kwargs: object) -> tuple[DataSkill, Path, Path]:
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    output = tmp_path / "outputs"
    skill = DataSkill(
        {"downloads": downloads},
        output,
        clock=lambda: datetime(2026, 3, 21, 12, 0, 0),
        **kwargs,
    )
    return skill, downloads, output


def write_sales_csv(path: Path) -> None:
    path.write_text(
        "部门,销售额,负责人\n研发,100,小王\n研发,200,小李\n市场,300,\n",
        encoding="utf-8-sig",
    )


def test_data_skill_matches_only_explicit_whitelisted_commands(tmp_path: Path) -> None:
    skill, downloads, _ = make_skill(tmp_path)
    write_sales_csv(downloads / "sales.csv")

    fields = skill.match("数据字段 sales.csv")
    aggregate = skill.match(
        "数据聚合 sales.csv 分组列=部门 数值列=销售额 方法=总和"
    )

    assert fields.extracted_parameters == {
        "operation": "fields",
        "file_path": "sales.csv",
    }
    assert aggregate.extracted_parameters["aggregation"] == "sum"
    assert skill.match("运行 Python 分析 sales.csv").confidence == 0.0


def test_fields_missing_and_describe_csv(tmp_path: Path) -> None:
    skill, downloads, _ = make_skill(tmp_path)
    source = downloads / "sales.csv"
    write_sales_csv(source)

    fields = skill.execute("", operation="fields", file_path=str(source))
    missing = skill.execute("", operation="missing", file_path="sales.csv")
    description = skill.execute("", operation="describe", file_path="sales.csv")

    assert fields.success is True
    assert fields.data["rows"] == 3
    assert [item["name"] for item in fields.data["fields"]] == [
        "部门",
        "销售额",
        "负责人",
    ]
    assert missing.data["missing"][2] == {
        "column": "负责人",
        "count": 1,
        "percent": 33.33,
    }
    assert description.success is True
    assert description.data["statistics"]["销售额"]["mean"] == 200.0


def test_excel_fields_are_supported(tmp_path: Path) -> None:
    skill, downloads, _ = make_skill(tmp_path)
    source = downloads / "sales.xlsx"
    pd.DataFrame({"name": ["A", "B"], "amount": [10, 20]}).to_excel(
        source, index=False
    )

    result = skill.execute("", operation="fields", file_path="sales.xlsx")

    assert result.success is True
    assert result.data["rows"] == 2
    assert [item["name"] for item in result.data["fields"]] == ["name", "amount"]


def test_group_aggregation_uses_fixed_method_whitelist(tmp_path: Path) -> None:
    skill, downloads, _ = make_skill(tmp_path)
    write_sales_csv(downloads / "sales.csv")

    result = skill.execute(
        "",
        operation="aggregate",
        file_path="sales.csv",
        group_by="部门",
        value_column="销售额",
        aggregation="sum",
    )

    assert result.success is True
    assert result.data["results"] == [
        {"group": "市场", "value": 300},
        {"group": "研发", "value": 300},
    ]


def test_chart_is_exported_only_to_configured_output(tmp_path: Path) -> None:
    skill, downloads, output = make_skill(tmp_path)
    write_sales_csv(downloads / "sales.csv")

    result = skill.execute(
        "",
        operation="chart",
        file_path="sales.csv",
        group_by="部门",
        value_column="销售额",
        aggregation="sum",
        chart_type="bar",
    )

    exported = Path(result.data["output_path"])
    assert result.success is True
    assert exported.is_file()
    assert exported.stat().st_size > 0
    assert exported.is_relative_to(output.resolve())
    assert skill.risk_level("", operation="chart") is RiskLevel.MEDIUM


def test_histogram_requires_numeric_values(tmp_path: Path) -> None:
    skill, downloads, _ = make_skill(tmp_path)
    write_sales_csv(downloads / "sales.csv")

    result = skill.execute(
        "",
        operation="chart",
        file_path="sales.csv",
        value_column="负责人",
        chart_type="histogram",
    )

    assert result.success is False
    assert "数值类型" in result.message


def test_outside_traversal_and_unknown_columns_are_rejected(tmp_path: Path) -> None:
    skill, downloads, _ = make_skill(tmp_path)
    write_sales_csv(downloads / "sales.csv")
    outside = tmp_path / "outside.csv"
    write_sales_csv(outside)

    outside_result = skill.execute(
        "", operation="fields", file_path=str(outside)
    )
    traversal_result = skill.execute(
        "", operation="fields", file_path="../outside.csv"
    )
    column_result = skill.execute(
        "",
        operation="aggregate",
        file_path="sales.csv",
        group_by="不存在",
        value_column="销售额",
        aggregation="sum",
    )

    assert outside_result.success is False
    assert "允许范围" in outside_result.message
    assert traversal_result.success is False
    assert "上级目录" in traversal_result.message
    assert column_result.success is False
    assert "字段不存在" in column_result.message


def test_resource_limits_are_enforced(tmp_path: Path) -> None:
    skill, downloads, _ = make_skill(tmp_path, max_rows=2, max_columns=2)
    write_sales_csv(downloads / "sales.csv")

    result = skill.execute("", operation="fields", file_path="sales.csv")

    assert result.success is False
    assert "行数" in result.message


def test_arbitrary_code_and_extra_llm_parameters_are_rejected(tmp_path: Path) -> None:
    skill, downloads, _ = make_skill(tmp_path)
    write_sales_csv(downloads / "sales.csv")

    result = skill.execute(
        "",
        operation="describe",
        file_path="sales.csv",
        code="__import__('os').system('whoami')",
    )

    assert result.success is False
    assert "只允许预定义" in result.message
