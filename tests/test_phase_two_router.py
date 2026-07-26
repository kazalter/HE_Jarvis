from pathlib import Path

from jarvis.config import RouterSettings
from jarvis.models import AppDefinition
from jarvis.router.rule_router import RuleRouter
from jarvis.skills.app_skill import AppSkill
from jarvis.skills.file_skill import FileSkill
from jarvis.skills.registry import SkillRegistry
from jarvis.skills.system_skill import SystemSkill
from jarvis.skills.todo_skill import TodoSkill
from jarvis.skills.web_skill import WebSkill
from jarvis.storage.database import Database
from jarvis.storage.repositories import TodoRepository


def make_router(tmp_path: Path) -> RuleRouter:
    directories: dict[str, Path] = {}
    for name in ("Desktop", "Downloads", "Documents"):
        directory = tmp_path / name
        directory.mkdir()
        directories[name.casefold()] = directory
    app = AppDefinition(
        display_name="Chrome",
        aliases=["Chrome", "谷歌浏览器"],
        executable="chrome.exe",
        process_names=["chrome.exe"],
    )
    skills = [
        AppSkill({"chrome": app}),
        FileSkill(directories),
        SystemSkill(),
        WebSkill(
            "https://example.com/search?q={query}",
            {"github": "https://github.com"},
        ),
        TodoSkill(TodoRepository(Database(tmp_path / "jarvis.db"))),
    ]
    return RuleRouter(SkillRegistry(skills), RouterSettings())


def test_phase_two_acceptance_commands_route_locally(tmp_path: Path) -> None:
    router = make_router(tmp_path)
    expectations = {
        "打开 Chrome": "app_skill",
        "关闭 Chrome": "app_skill",
        "打开下载文件夹": "file_skill",
        "查找桌面上的 PDF": "file_skill",
        "查看 CPU 使用率": "system_skill",
        "查看内存使用率": "system_skill",
        "搜索 SQL 窗口函数": "web_skill",
        "添加待办：复习 SQL": "todo_skill",
        "查看待办": "todo_skill",
    }

    for command, expected_skill in expectations.items():
        route = router.route(command)
        assert route.status == "matched", command
        assert route.skill_name == expected_skill, command


def test_dangerous_unknown_command_remains_unmatched(tmp_path: Path) -> None:
    route = make_router(tmp_path).route("删除所有文件")

    assert route.status == "unmatched"
    assert route.skill_name is None
