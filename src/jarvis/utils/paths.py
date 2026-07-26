"""Windows-aware path resolution and containment validation."""

from __future__ import annotations

import os
from pathlib import Path

_KNOWN_DIRECTORY_NAMES = {
    "desktop": "Desktop",
    "桌面": "Desktop",
    "downloads": "Downloads",
    "download": "Downloads",
    "下载": "Downloads",
    "下载目录": "Downloads",
    "documents": "Documents",
    "document": "Documents",
    "文档": "Documents",
    "文档目录": "Documents",
}

_REGISTRY_VALUE_NAMES = {
    "Desktop": "Desktop",
    "Downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
    "Documents": "Personal",
}


def _registry_known_directory(name: str) -> Path | None:
    if os.name != "nt":
        return None
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            value, _ = winreg.QueryValueEx(key, _REGISTRY_VALUE_NAMES[name])
        return Path(os.path.expandvars(value)).expanduser()
    except (ImportError, FileNotFoundError, OSError, KeyError):
        return None


def resolve_known_directory(name: str, home: Path | None = None) -> Path:
    """Resolve a configured known-folder name without embedding a user path."""

    canonical_name = _KNOWN_DIRECTORY_NAMES.get(name.strip().casefold())
    if canonical_name is None:
        candidate = Path(name).expanduser()
        if not candidate.is_absolute():
            raise ValueError(f"未知搜索目录：{name}")
        return candidate.resolve()

    registry_path = _registry_known_directory(canonical_name) if home is None else None
    if registry_path is not None:
        return registry_path.resolve()

    user_home = (home or Path.home()).expanduser().resolve()
    default_path = user_home / canonical_name
    one_drive = os.getenv("ONEDRIVE")
    if not default_path.exists() and one_drive:
        one_drive_path = Path(one_drive) / canonical_name
        if one_drive_path.exists():
            return one_drive_path.resolve()
    return default_path.resolve()


def build_allowed_directories(
    configured_names: list[str], home: Path | None = None
) -> dict[str, Path]:
    """Resolve and de-duplicate configured search roots."""

    directories: dict[str, Path] = {}
    for configured_name in configured_names:
        directory = resolve_known_directory(configured_name, home=home)
        directories[configured_name.strip().casefold()] = directory
    return directories


def is_path_allowed(path: Path, allowed_roots: tuple[Path, ...]) -> bool:
    resolved_path = path.expanduser().resolve()
    return any(resolved_path.is_relative_to(root.resolve()) for root in allowed_roots)


def require_allowed_path(path: Path, allowed_roots: tuple[Path, ...]) -> Path:
    """Resolve a path and reject directory traversal or out-of-scope access."""

    resolved_path = path.expanduser().resolve()
    if not is_path_allowed(resolved_path, allowed_roots):
        raise PermissionError(f"路径不在允许范围内：{resolved_path}")
    return resolved_path
