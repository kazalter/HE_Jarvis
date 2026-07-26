from collections.abc import Iterable
from typing import Any

from jarvis.config import load_app_catalog
from jarvis.models import AppDefinition
from jarvis.safety.permissions import RiskLevel
from jarvis.skills.app_skill import AppSkill, ProcessLike


class FakeResolver:
    def __init__(self, target: str | None) -> None:
        self.target = target

    def resolve(self, definition: AppDefinition) -> str | None:
        return self.target


class FakeProcess:
    def __init__(self, name: str) -> None:
        self.info: dict[str, Any] = {"name": name}
        self.terminated = False

    def terminate(self) -> None:
        self.terminated = True


def app_definition() -> AppDefinition:
    return AppDefinition(
        display_name="Chrome",
        aliases=["Chrome", "谷歌浏览器"],
        executable="chrome.exe",
        process_names=["chrome.exe"],
    )


def make_skill(
    target: str | None = "C:/Apps/chrome.exe",
    processes: Iterable[ProcessLike] = (),
    launches: list[str] | None = None,
) -> AppSkill:
    captured = launches if launches is not None else []
    return AppSkill(
        {"chrome": app_definition()},
        resolver=FakeResolver(target),  # type: ignore[arg-type]
        launcher=captured.append,
        process_provider=lambda: processes,
    )


def test_project_aliases_cover_vscode_and_notepad_acceptance_commands() -> None:
    skill = AppSkill(load_app_catalog("config/app_aliases.yaml").apps)

    assert skill.match("打开 VS Code").extracted_parameters == {
        "operation": "open",
        "app_key": "vscode",
    }
    assert skill.match("关闭记事本").extracted_parameters == {
        "operation": "close",
        "app_key": "notepad",
    }


def test_open_configured_application() -> None:
    launches: list[str] = []
    skill = make_skill(launches=launches)
    match = skill.match("打开 Chrome")

    result = skill.execute("打开 Chrome", **match.extracted_parameters)

    assert match.confidence == 1.0
    assert result.success is True
    assert launches == ["C:/Apps/chrome.exe"]


def test_missing_application_returns_failure() -> None:
    skill = make_skill(target=None)
    match = skill.match("启动谷歌浏览器")

    result = skill.execute("启动谷歌浏览器", **match.extracted_parameters)

    assert result.success is False
    assert "未找到" in result.message


def test_close_application_is_medium_risk() -> None:
    process = FakeProcess("chrome.exe")
    skill = make_skill(processes=[process])
    match = skill.match("关闭 Chrome")

    assert skill.risk_level("关闭 Chrome", **match.extracted_parameters) is RiskLevel.MEDIUM
    result = skill.execute("关闭 Chrome", **match.extracted_parameters)

    assert result.success is True
    assert process.terminated is True


def test_application_status_reports_not_running() -> None:
    skill = make_skill(processes=[])
    match = skill.match("Chrome 开了吗")

    result = skill.execute("Chrome 开了吗", **match.extracted_parameters)

    assert result.success is True
    assert result.data["running"] is False
