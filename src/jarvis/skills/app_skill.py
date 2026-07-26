"""Open, close, and inspect configured Windows applications."""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, Protocol

import psutil

from jarvis.models import AppDefinition, SkillDescriptor, SkillMatch, SkillResult
from jarvis.safety.permissions import RiskLevel
from jarvis.skills.base import BaseSkill


class ProcessLike(Protocol):
    info: dict[str, Any]

    def terminate(self) -> None: ...


ProcessProvider = Callable[[], Iterable[ProcessLike]]
Launcher = Callable[[str], None]


def _normalize_name(value: str) -> str:
    return "".join(value.split()).casefold()


def _default_launcher(target: str) -> None:
    suffix = Path(target).suffix.casefold()
    if suffix in {".lnk", ".cmd", ".bat"}:
        if os.name != "nt":
            raise OSError("快捷方式启动仅支持 Windows")
        os.startfile(target)  # type: ignore[attr-defined]
        return
    subprocess.Popen([target], close_fds=True)


def _default_process_provider() -> Iterable[ProcessLike]:
    return psutil.process_iter(["name"])  # type: ignore[return-value]


class AppResolver:
    """Resolve app targets from config, PATH, Start Menu, then App Paths registry."""

    def resolve(self, definition: AppDefinition) -> str | None:
        for configured_path in definition.candidate_paths:
            expanded = os.path.expandvars(configured_path)
            if "%" not in expanded and Path(expanded).is_file():
                return str(Path(expanded).resolve())

        executable_path = Path(os.path.expandvars(definition.executable))
        if executable_path.is_absolute() and executable_path.is_file():
            return str(executable_path.resolve())

        path_target = shutil.which(definition.executable)
        if path_target:
            return path_target

        shortcut = self._find_start_menu_shortcut(definition)
        if shortcut:
            return str(shortcut)
        return self._find_registered_app(definition.executable)

    @staticmethod
    def _find_start_menu_shortcut(definition: AppDefinition) -> Path | None:
        roots: list[Path] = []
        app_data = os.getenv("APPDATA")
        program_data = os.getenv("PROGRAMDATA")
        if app_data:
            roots.append(Path(app_data) / "Microsoft/Windows/Start Menu/Programs")
        if program_data:
            roots.append(Path(program_data) / "Microsoft/Windows/Start Menu/Programs")

        accepted_names = {
            _normalize_name(definition.display_name),
            *(_normalize_name(alias) for alias in definition.aliases),
        }
        for root in roots:
            if not root.is_dir():
                continue
            for shortcut in root.rglob("*.lnk"):
                stem = _normalize_name(shortcut.stem)
                if stem in accepted_names:
                    return shortcut.resolve()
        return None

    @staticmethod
    def _find_registered_app(executable: str) -> str | None:
        if os.name != "nt":
            return None
        try:
            import winreg

            key_path = rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{executable}"
            for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                try:
                    with winreg.OpenKey(hive, key_path) as key:
                        value, _ = winreg.QueryValueEx(key, None)
                    path = Path(value)
                    if path.is_file():
                        return str(path.resolve())
                except OSError:
                    continue
        except ImportError:
            return None
        return None


class AppSkill(BaseSkill):
    name = "app_skill"
    description = "打开、关闭或检查配置中的 Windows 应用。"
    examples = ("打开 Chrome", "关闭记事本", "微信开了吗")
    llm_parameters = {
        "operation": "open | close | status",
        "app_key": "configured application key",
    }

    def __init__(
        self,
        apps: dict[str, AppDefinition],
        resolver: AppResolver | None = None,
        launcher: Launcher | None = None,
        process_provider: ProcessProvider | None = None,
    ) -> None:
        self._apps = apps
        self._resolver = resolver or AppResolver()
        self._launcher = launcher or _default_launcher
        self._process_provider = process_provider or _default_process_provider
        self._aliases: dict[str, str] = {}
        for app_key, definition in apps.items():
            names = [app_key, definition.display_name, *definition.aliases]
            for alias in names:
                normalized_alias = _normalize_name(alias)
                existing = self._aliases.get(normalized_alias)
                if existing and existing != app_key:
                    raise ValueError(f"应用别名重复：{alias}")
                self._aliases[normalized_alias] = app_key

    def descriptor(self) -> SkillDescriptor:
        return SkillDescriptor(
            name=self.name,
            description=self.description,
            parameters={
                "operation": "open | close | status",
                "app_key": "one of: " + ", ".join(sorted(self._apps)),
            },
        )

    def _resolve_app_key(self, app_name: str) -> str | None:
        return self._aliases.get(_normalize_name(app_name.strip("。！？!? ")))

    def match(self, text: str) -> SkillMatch:
        normalized_text = text.strip()
        candidates: tuple[tuple[str, str], ...] = (
            ("open", r"^(?:打开|启动|运行)\s*(.+?)[。！？!?]?$"),
            ("close", r"^(?:关闭|退出)\s*(.+?)[。！？!?]?$"),
            ("status", r"^(.+?)(?:开了吗|是否运行|在运行吗)[。！？!?]?$"),
            ("status", r"^查看\s*(.+?)\s*(?:是否运行|运行状态)[。！？!?]?$"),
        )
        import re

        for operation, pattern in candidates:
            matched = re.fullmatch(pattern, normalized_text, flags=re.IGNORECASE)
            if not matched:
                continue
            app_key = self._resolve_app_key(matched.group(1))
            if app_key:
                return SkillMatch(
                    skill_name=self.name,
                    confidence=1.0,
                    extracted_parameters={"operation": operation, "app_key": app_key},
                )
        return SkillMatch(skill_name=self.name, confidence=0.0)

    def risk_level(self, text: str, **kwargs: Any) -> RiskLevel:
        return RiskLevel.MEDIUM if kwargs.get("operation") == "close" else RiskLevel.LOW

    def execute(self, text: str, **kwargs: Any) -> SkillResult:
        operation = kwargs.get("operation")
        app_key = kwargs.get("app_key")
        if not isinstance(operation, str) or not isinstance(app_key, str):
            parameters = self.match(text).extracted_parameters
            operation = parameters.get("operation")
            app_key = parameters.get("app_key")
        if app_key not in self._apps:
            return SkillResult(success=False, message="未找到该应用的配置。")

        definition = self._apps[app_key]
        if operation == "open":
            target = self._resolver.resolve(definition)
            if target is None:
                return SkillResult(
                    success=False,
                    message=f"未找到 {definition.display_name}，请检查应用配置或安装状态。",
                )
            try:
                self._launcher(target)
            except OSError as exc:
                return SkillResult(
                    success=False,
                    message=f"无法启动 {definition.display_name}：{exc}",
                )
            return SkillResult(
                success=True,
                message=f"已启动 {definition.display_name}。",
                data={"app": app_key},
            )

        running = self._running_processes(definition)
        if operation == "status":
            is_running = bool(running)
            message = (
                f"{definition.display_name} 正在运行。"
                if is_running
                else f"{definition.display_name} 当前未运行。"
            )
            return SkillResult(
                success=True,
                message=message,
                data={"app": app_key, "running": is_running},
            )

        if operation == "close":
            if not running:
                return SkillResult(
                    success=False,
                    message=f"{definition.display_name} 当前未运行。",
                )
            terminated = 0
            for process in running:
                try:
                    process.terminate()
                    terminated += 1
                except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
                    continue
            if terminated == 0:
                return SkillResult(
                    success=False,
                    message=f"无法关闭 {definition.display_name}，可能权限不足。",
                )
            return SkillResult(
                success=True,
                message=f"已请求关闭 {definition.display_name}。",
                data={"app": app_key, "terminated_processes": terminated},
            )
        return SkillResult(success=False, message="无法识别应用操作。")

    def _running_processes(self, definition: AppDefinition) -> list[ProcessLike]:
        accepted_names = {name.casefold() for name in definition.process_names}
        running: list[ProcessLike] = []
        for process in self._process_provider():
            try:
                process_name = str(process.info.get("name") or "").casefold()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
            if process_name in accepted_names:
                running.append(process)
        return running
