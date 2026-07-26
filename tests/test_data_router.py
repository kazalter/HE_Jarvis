from pathlib import Path

from jarvis.config import DataSettings, PathsSettings, RouterSettings, Settings
from jarvis.main import build_registry
from jarvis.router.rule_router import RuleRouter
from jarvis.skills.data_skill import DataSkill
from jarvis.skills.registry import SkillRegistry


def make_router(tmp_path: Path) -> RuleRouter:
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    skill = DataSkill({"downloads": downloads}, tmp_path / "outputs")
    return RuleRouter(SkillRegistry([skill]), RouterSettings())


def test_data_commands_route_locally_with_structured_parameters(tmp_path: Path) -> None:
    router = make_router(tmp_path)
    commands = {
        "数据字段 sales.csv": "fields",
        "数据缺失 sales.xlsx": "missing",
        "描述统计 sales.csv": "describe",
        "数据聚合 sales.csv 分组列=部门 数值列=销售额 方法=平均值": "aggregate",
        "数据图表 sales.csv 类型=柱状图 分组列=部门 数值列=销售额 方法=总和": "chart",
    }

    for command, operation in commands.items():
        route = router.route(command)
        assert route.status == "matched", command
        assert route.skill_name == "data_skill", command
        assert route.parameters["operation"] == operation, command
        assert route.llm_called is False


def test_composition_root_registers_data_skill(tmp_path: Path) -> None:
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    settings = Settings(
        paths=PathsSettings(
            allowed_search_directories=[str(downloads)],
            database=tmp_path / "jarvis.db",
            app_aliases_file=Path("config/app_aliases.yaml"),
        ),
        data=DataSettings(output_directory=tmp_path / "outputs"),
    )

    names = {skill.name for skill in build_registry(settings).list_skills()}

    assert "data_skill" in names


def test_arbitrary_data_code_command_remains_unmatched(tmp_path: Path) -> None:
    route = make_router(tmp_path).route("用 Python 执行 sales.csv 并删除原文件")

    assert route.status == "unmatched"
    assert route.skill_name is None
