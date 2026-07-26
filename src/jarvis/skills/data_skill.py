"""Bounded CSV and Excel analysis without arbitrary code execution."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pandas as pd
from pydantic import ValidationError

from jarvis.models import DataAnalysisRequest, SkillMatch, SkillResult
from jarvis.safety.permissions import RiskLevel
from jarvis.skills.base import BaseSkill
from jarvis.utils.paths import require_allowed_path

_SUPPORTED_SUFFIXES = frozenset({".csv", ".xlsx", ".xls"})
_AGGREGATION_ALIASES = {
    "总和": "sum",
    "求和": "sum",
    "sum": "sum",
    "平均": "mean",
    "平均值": "mean",
    "mean": "mean",
    "数量": "count",
    "计数": "count",
    "count": "count",
    "最小": "min",
    "最小值": "min",
    "min": "min",
    "最大": "max",
    "最大值": "max",
    "max": "max",
    "中位数": "median",
    "median": "median",
}
_CHART_ALIASES = {
    "柱状图": "bar",
    "条形图": "bar",
    "bar": "bar",
    "折线图": "line",
    "line": "line",
    "直方图": "histogram",
    "histogram": "histogram",
}


class DataSkill(BaseSkill):
    name = "data_skill"
    description = "在允许目录中读取 CSV/Excel，执行字段、缺失值、描述统计、白名单聚合和图表导出。"
    examples = (
        "数据字段 sales.csv",
        "数据缺失 sales.xlsx",
        "数据统计 sales.csv",
        "数据聚合 sales.csv 分组列=部门 数值列=销售额 方法=总和",
    )
    llm_parameters = {
        "operation": "fields | missing | describe | aggregate | chart",
        "file_path": "path to a .csv, .xlsx, or .xls file in an allowed directory",
        "group_by": "required column for aggregate, bar, and line",
        "value_column": "required numeric column for aggregate and chart",
        "aggregation": "sum | mean | count | min | max | median",
        "chart_type": "bar | line | histogram",
    }

    def __init__(
        self,
        allowed_directories: dict[str, Path],
        output_directory: Path,
        *,
        max_file_size_mb: int = 50,
        max_rows: int = 100_000,
        max_columns: int = 200,
        max_group_results: int = 100,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if not allowed_directories:
            raise ValueError("DataSkill 至少需要一个允许读取的目录")
        self._allowed_roots = tuple(
            dict.fromkeys(path.expanduser().resolve() for path in allowed_directories.values())
        )
        self._output_directory = output_directory.expanduser().resolve()
        self._max_file_size_bytes = max_file_size_mb * 1024 * 1024
        self._max_rows = max_rows
        self._max_columns = max_columns
        self._max_group_results = max_group_results
        self._clock = clock or datetime.now

    def match(self, text: str) -> SkillMatch:
        normalized = text.strip()
        file_path = self._extract_file_path(normalized)
        if not file_path:
            return SkillMatch(skill_name=self.name, confidence=0.0)

        operation: str | None = None
        if re.search(r"(?:数据)?(?:字段|列名|数据类型|表结构)", normalized, re.I):
            operation = "fields"
        elif re.search(r"(?:缺失值|缺失|空值)", normalized, re.I):
            operation = "missing"
        elif re.search(r"(?:描述统计|数据统计|数据概况|统计摘要)", normalized, re.I):
            operation = "describe"
        elif re.search(r"(?:数据聚合|分组聚合|分组统计)", normalized, re.I):
            operation = "aggregate"
        elif re.search(r"(?:数据图表|生成图表|柱状图|条形图|折线图|直方图)", normalized, re.I):
            operation = "chart"
        if operation is None:
            return SkillMatch(skill_name=self.name, confidence=0.0)

        parameters: dict[str, Any] = {
            "operation": operation,
            "file_path": file_path,
        }
        group_by = self._extract_named_parameter(normalized, "分组列")
        value_column = self._extract_named_parameter(normalized, "数值列")
        if group_by:
            parameters["group_by"] = group_by
        if value_column:
            parameters["value_column"] = value_column

        aggregation_text = self._extract_named_parameter(normalized, "方法")
        if aggregation_text:
            aggregation = _AGGREGATION_ALIASES.get(aggregation_text.casefold())
            if aggregation:
                parameters["aggregation"] = aggregation
        chart_text = self._extract_named_parameter(normalized, "类型")
        if chart_text:
            chart_type = _CHART_ALIASES.get(chart_text.casefold())
            if chart_type:
                parameters["chart_type"] = chart_type
        else:
            for alias, chart_type in _CHART_ALIASES.items():
                if alias.casefold() in normalized.casefold():
                    parameters["chart_type"] = chart_type
                    break

        return SkillMatch(
            skill_name=self.name,
            confidence=1.0,
            extracted_parameters=parameters,
        )

    @staticmethod
    def _extract_file_path(text: str) -> str | None:
        quoted = re.search(
            r"[\"'“](?P<path>[^\"'”]+?\.(?:csv|xlsx|xls))[\"'”]",
            text,
            flags=re.IGNORECASE,
        )
        if quoted:
            return quoted.group("path").strip()
        absolute = re.search(
            r"(?P<path>[A-Za-z]:[\\/][^?*|\"<>]+?\.(?:csv|xlsx|xls))",
            text,
            flags=re.IGNORECASE,
        )
        if absolute:
            return absolute.group("path").strip()
        filename = re.search(
            r"(?P<path>[^\s=：,，;；]+\.(?:csv|xlsx|xls))",
            text,
            flags=re.IGNORECASE,
        )
        return filename.group("path").strip() if filename else None

    @staticmethod
    def _extract_named_parameter(text: str, name: str) -> str | None:
        match = re.search(
            rf"{re.escape(name)}\s*[:=：]\s*(?:[\"'“](?P<quoted>[^\"'”]+)[\"'”]|(?P<plain>[^\s,，;；]+))",
            text,
            flags=re.IGNORECASE,
        )
        if not match:
            return None
        return (match.group("quoted") or match.group("plain")).strip()

    def risk_level(self, text: str, **kwargs: Any) -> RiskLevel:
        operation = kwargs.get("operation")
        return RiskLevel.MEDIUM if operation == "chart" else RiskLevel.LOW

    def execute(self, text: str, **kwargs: Any) -> SkillResult:
        raw_parameters = kwargs or self.match(text).extracted_parameters
        try:
            request = DataAnalysisRequest.model_validate(raw_parameters)
        except ValidationError:
            return SkillResult(
                success=False,
                message="数据分析参数无效，只允许预定义字段、统计、聚合和图表操作。",
            )

        try:
            source = self._resolve_input_path(request.file_path)
            frame = self._load_frame(source)
            if request.operation == "fields":
                return self._fields_result(source, frame)
            if request.operation == "missing":
                return self._missing_result(source, frame)
            if request.operation == "describe":
                return self._describe_result(source, frame)
            if request.operation == "aggregate":
                return self._aggregate_result(source, frame, request)
            if request.operation == "chart":
                return self._chart_result(source, frame, request)
        except (OSError, PermissionError, ValueError, ImportError) as exc:
            return SkillResult(success=False, message=str(exc))
        return SkillResult(success=False, message="无法识别数据分析操作。")

    def _resolve_input_path(self, value: str) -> Path:
        requested = Path(value).expanduser()
        if requested.is_absolute():
            candidate = require_allowed_path(requested, self._allowed_roots)
            return self._validate_source_file(candidate)

        if ".." in requested.parts:
            raise PermissionError("数据文件路径不能包含上级目录跳转。")
        for root in self._allowed_roots:
            candidate = root / requested
            try:
                candidate = require_allowed_path(candidate, self._allowed_roots)
            except PermissionError:
                continue
            if candidate.is_file():
                return self._validate_source_file(candidate)

        if requested.name != value:
            raise FileNotFoundError(f"未找到数据文件：{value}")
        for root in self._allowed_roots:
            if not root.is_dir():
                continue
            try:
                for candidate in root.rglob(requested.name):
                    safe_candidate = require_allowed_path(candidate, self._allowed_roots)
                    if safe_candidate.is_file():
                        return self._validate_source_file(safe_candidate)
            except OSError:
                continue
        raise FileNotFoundError(f"未找到数据文件：{value}")

    def _validate_source_file(self, path: Path) -> Path:
        if not path.is_file():
            raise FileNotFoundError(f"数据文件不存在：{path.name}")
        if path.suffix.casefold() not in _SUPPORTED_SUFFIXES:
            raise ValueError("仅支持 .csv、.xlsx 和 .xls 数据文件。")
        if path.stat().st_size > self._max_file_size_bytes:
            raise ValueError("数据文件超过配置的大小限制。")
        return path

    def _load_frame(self, path: Path) -> pd.DataFrame:
        try:
            if path.suffix.casefold() == ".csv":
                frame = self._read_csv(path)
            else:
                frame = pd.read_excel(path, nrows=self._max_rows + 1)
        except Exception as exc:
            raise ValueError("数据文件读取失败，请检查格式或编码。") from exc
        if len(frame.index) > self._max_rows:
            raise ValueError("数据行数超过配置限制。")
        if len(frame.columns) > self._max_columns:
            raise ValueError("数据列数超过配置限制。")
        frame.columns = [str(column).strip() for column in frame.columns]
        if any(not column for column in frame.columns):
            raise ValueError("数据文件包含空字段名。")
        return frame

    def _read_csv(self, path: Path) -> pd.DataFrame:
        last_error: UnicodeError | None = None
        for encoding in ("utf-8-sig", "gb18030"):
            try:
                return pd.read_csv(path, nrows=self._max_rows + 1, encoding=encoding)
            except UnicodeError as exc:
                last_error = exc
        if last_error is not None:
            raise last_error
        raise ValueError("CSV 读取失败。")

    @staticmethod
    def _json_value(value: Any) -> Any:
        if pd.isna(value):
            return None
        if isinstance(value, (datetime, pd.Timestamp)):
            return value.isoformat()
        item = getattr(value, "item", None)
        return item() if callable(item) else value

    def _fields_result(self, path: Path, frame: pd.DataFrame) -> SkillResult:
        fields = [
            {
                "name": column,
                "dtype": str(frame[column].dtype),
                "non_null": int(frame[column].notna().sum()),
                "missing": int(frame[column].isna().sum()),
            }
            for column in frame.columns
        ]
        return SkillResult(
            success=True,
            message=f"{path.name} 共 {len(frame.index)} 行、{len(fields)} 列："
            + "、".join(item["name"] for item in fields),
            data={"path": str(path), "rows": len(frame.index), "fields": fields},
        )

    def _missing_result(self, path: Path, frame: pd.DataFrame) -> SkillResult:
        row_count = len(frame.index)
        missing = [
            {
                "column": column,
                "count": int(frame[column].isna().sum()),
                "percent": round(
                    float(frame[column].isna().sum()) / row_count * 100, 2
                )
                if row_count
                else 0.0,
            }
            for column in frame.columns
        ]
        total = sum(item["count"] for item in missing)
        return SkillResult(
            success=True,
            message=f"{path.name} 共发现 {total} 个缺失值。",
            data={"path": str(path), "rows": row_count, "missing": missing},
        )

    def _describe_result(self, path: Path, frame: pd.DataFrame) -> SkillResult:
        if frame.empty:
            return SkillResult(success=False, message="数据文件没有可统计的数据行。")
        description = frame.describe(include="all").transpose()
        statistics: dict[str, dict[str, Any]] = {}
        for column, row in description.iterrows():
            statistics[str(column)] = {
                str(key): self._json_value(value) for key, value in row.items()
            }
        numeric_columns = [
            str(column)
            for column in frame.select_dtypes(include="number").columns
        ]
        return SkillResult(
            success=True,
            message=f"已完成 {path.name} 的描述统计，数值字段 {len(numeric_columns)} 个。",
            data={
                "path": str(path),
                "rows": len(frame.index),
                "numeric_columns": numeric_columns,
                "statistics": statistics,
            },
        )

    @staticmethod
    def _find_column(frame: pd.DataFrame, requested: str) -> str:
        if requested in frame.columns:
            return requested
        matches = [
            str(column)
            for column in frame.columns
            if str(column).casefold() == requested.casefold()
        ]
        if len(matches) == 1:
            return matches[0]
        raise ValueError(f"数据字段不存在：{requested}")

    def _aggregate_series(
        self, frame: pd.DataFrame, request: DataAnalysisRequest
    ) -> tuple[str, str, pd.Series]:
        group_by = self._find_column(frame, request.group_by or "")
        value_column = self._find_column(frame, request.value_column or "")
        if request.aggregation != "count" and not pd.api.types.is_numeric_dtype(
            frame[value_column]
        ):
            raise ValueError(f"聚合字段必须是数值类型：{value_column}")
        grouped = frame.groupby(group_by, dropna=False)[value_column]
        series = grouped.agg(request.aggregation)
        return group_by, value_column, series

    def _aggregate_result(
        self, path: Path, frame: pd.DataFrame, request: DataAnalysisRequest
    ) -> SkillResult:
        group_by, value_column, series = self._aggregate_series(frame, request)
        truncated = len(series.index) > self._max_group_results
        results = [
            {
                "group": self._json_value(group),
                "value": self._json_value(value),
            }
            for group, value in series.iloc[: self._max_group_results].items()
        ]
        suffix = "，结果已截断" if truncated else ""
        return SkillResult(
            success=True,
            message=f"已按 {group_by} 对 {value_column} 执行 {request.aggregation}，得到 {len(series.index)} 组{suffix}。",
            data={
                "path": str(path),
                "group_by": group_by,
                "value_column": value_column,
                "aggregation": request.aggregation,
                "results": results,
                "truncated": truncated,
            },
        )

    def _chart_result(
        self, path: Path, frame: pd.DataFrame, request: DataAnalysisRequest
    ) -> SkillResult:
        value_column = self._find_column(frame, request.value_column or "")
        if not pd.api.types.is_numeric_dtype(frame[value_column]):
            raise ValueError(f"图表数值字段必须是数值类型：{value_column}")

        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib import font_manager

        available_fonts = {font.name for font in font_manager.fontManager.ttflist}
        for candidate in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC"):
            if candidate in available_fonts:
                matplotlib.rcParams["font.sans-serif"] = [candidate]
                break
        matplotlib.rcParams["axes.unicode_minus"] = False

        self._output_directory.mkdir(parents=True, exist_ok=True)
        safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", path.stem).strip("_.") or "data"
        timestamp = self._clock().strftime("%Y%m%d-%H%M%S")
        output = (
            self._output_directory
            / f"{safe_stem}-{request.chart_type}-{timestamp}-{uuid4().hex[:8]}.png"
        ).resolve()
        if not output.is_relative_to(self._output_directory):
            raise PermissionError("图表输出路径越界。")

        figure, axis = plt.subplots(figsize=(10, 6))
        try:
            if request.chart_type == "histogram":
                values = frame[value_column].dropna()
                if values.empty:
                    raise ValueError("图表字段没有可绘制的数值。")
                axis.hist(values, bins=min(20, max(5, int(len(values) ** 0.5))))
                axis.set_xlabel(value_column)
                axis.set_ylabel("count")
            else:
                group_by, value_column, series = self._aggregate_series(frame, request)
                series = series.iloc[: self._max_group_results]
                if series.empty:
                    raise ValueError("没有可绘制的聚合数据。")
                labels = [str(self._json_value(value)) for value in series.index]
                if request.chart_type == "bar":
                    axis.bar(labels, series.values)
                else:
                    axis.plot(labels, series.values, marker="o")
                axis.set_xlabel(group_by)
                axis.set_ylabel(f"{request.aggregation}({value_column})")
                axis.tick_params(axis="x", rotation=30)
            axis.set_title(path.stem)
            figure.tight_layout()
            figure.savefig(output, dpi=140)
        finally:
            plt.close(figure)

        return SkillResult(
            success=True,
            message=f"图表已生成：{output}",
            data={"path": str(path), "output_path": str(output), "chart_type": request.chart_type},
        )
