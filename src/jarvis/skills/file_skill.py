"""Restricted local file and directory operations."""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from jarvis.models import SkillMatch, SkillResult
from jarvis.skills.base import BaseSkill
from jarvis.utils.paths import require_allowed_path

PathOpener = Callable[[Path], None]

_DIRECTORY_ALIASES = {
    "desktop": ("桌面", "desktop"),
    "downloads": ("下载文件夹", "下载目录", "下载", "downloads"),
    "documents": ("文档文件夹", "文档目录", "文档", "documents"),
}


def _default_opener(path: Path) -> None:
    if os.name != "nt":
        raise OSError("文件打开功能仅支持 Windows")
    os.startfile(str(path))  # type: ignore[attr-defined]


class FileSkill(BaseSkill):
    name = "file_skill"
    description = "在允许目录中搜索、打开和查看本地文件。"
    examples = ("打开下载文件夹", "查找桌面上的 PDF", "打开名为项目计划书的文件")
    llm_parameters = {
        "operation": "open_directory | search | open_file | file_info",
        "query": "file name, extension, or allowed path when required",
        "directory_key": "optional configured directory key",
        "sort_latest": "optional boolean for search",
    }

    def __init__(
        self,
        allowed_directories: dict[str, Path],
        opener: PathOpener | None = None,
        max_results: int = 20,
    ) -> None:
        if not allowed_directories:
            raise ValueError("至少需要配置一个允许搜索的目录")
        self._directories = {
            key.strip().casefold(): path.expanduser().resolve()
            for key, path in allowed_directories.items()
        }
        self._allowed_roots = tuple(dict.fromkeys(self._directories.values()))
        self._opener = opener or _default_opener
        self._max_results = max_results
        self._alias_to_key: dict[str, str] = {}
        for key, path in self._directories.items():
            self._alias_to_key[key] = key
            self._alias_to_key[path.name.casefold()] = key
            canonical = self._canonical_directory(key, path)
            for alias in _DIRECTORY_ALIASES.get(canonical, ()):
                self._alias_to_key[alias.casefold()] = key

    @staticmethod
    def _canonical_directory(key: str, path: Path) -> str:
        combined = f"{key} {path.name}".casefold()
        for canonical, aliases in _DIRECTORY_ALIASES.items():
            if any(alias.casefold() in combined for alias in aliases):
                return canonical
        return key

    def _directory_key_in_text(self, text: str) -> str | None:
        normalized = text.casefold()
        for alias in sorted(self._alias_to_key, key=len, reverse=True):
            if alias and alias in normalized:
                return self._alias_to_key[alias]
        return None

    def match(self, text: str) -> SkillMatch:
        normalized_text = text.strip()
        directory_key = self._directory_key_in_text(normalized_text)

        if re.match(r"^打开", normalized_text) and directory_key and re.search(
            r"(?:文件夹|目录|桌面)", normalized_text, flags=re.IGNORECASE
        ):
            return self._match("open_directory", directory_key=directory_key)

        if re.match(r"^(?:查找|找到)", normalized_text) or (
            re.match(r"^搜索", normalized_text)
            and bool(directory_key or re.search(r"文件|\.\w+$", normalized_text))
        ):
            query = self._extract_search_query(normalized_text)
            if query:
                return self._match(
                    "search",
                    query=query,
                    directory_key=directory_key,
                    sort_latest="最近修改" in normalized_text,
                )

        open_file_match = re.fullmatch(
            r"^打开(?:名为)?\s*(.+?)(?:的文件)?[。！？!?]?$", normalized_text
        )
        if open_file_match and (
            "文件" in normalized_text or self._looks_like_path(open_file_match.group(1))
        ):
            return self._match(
                "open_file",
                query=open_file_match.group(1).strip(),
                directory_key=directory_key,
            )

        info_match = re.fullmatch(
            r"^(?:查看|获取)\s*(.+?)(?:的)?文件信息[。！？!?]?$", normalized_text
        )
        if info_match:
            return self._match(
                "file_info",
                query=info_match.group(1).strip(),
                directory_key=directory_key,
            )
        return SkillMatch(skill_name=self.name, confidence=0.0)

    def _match(self, operation: str, **parameters: Any) -> SkillMatch:
        return SkillMatch(
            skill_name=self.name,
            confidence=1.0,
            extracted_parameters={"operation": operation, **parameters},
        )

    @staticmethod
    def _looks_like_path(value: str) -> bool:
        return bool(re.match(r"^[A-Za-z]:[\\/]", value.strip()) or "\\" in value)

    def _extract_search_query(self, text: str) -> str:
        query = re.sub(r"^(?:查找|搜索|找到)\s*", "", text).strip("。！？!? ")
        phrases = [
            "最近修改的",
            "桌面上的",
            "下载文件夹里的",
            "下载目录里的",
            "文档目录里的",
            "文档里的",
            "中的",
            "里的",
            "文件",
        ]
        for phrase in phrases:
            query = query.replace(phrase, "")
        return query.strip()

    def execute(self, text: str, **kwargs: Any) -> SkillResult:
        parameters = kwargs or self.match(text).extracted_parameters
        operation = parameters.get("operation")
        directory_key = parameters.get("directory_key")

        if operation == "open_directory":
            directory = self._directories.get(str(directory_key).casefold())
            if directory is None or not directory.is_dir():
                return SkillResult(success=False, message="目标文件夹不存在。")
            return self._open(directory, "文件夹")

        query = str(parameters.get("query") or "").strip()
        if not query:
            return SkillResult(success=False, message="请提供文件名或搜索条件。")

        direct_path = Path(query).expanduser()
        if self._looks_like_path(query) or direct_path.is_absolute():
            try:
                target = require_allowed_path(direct_path, self._allowed_roots)
            except PermissionError as exc:
                return SkillResult(success=False, message=str(exc))
            matches = [target] if target.exists() else []
        else:
            matches = self._search(
                query,
                str(directory_key) if directory_key else None,
                sort_latest=bool(parameters.get("sort_latest")),
            )

        if operation == "search":
            if not matches:
                return SkillResult(success=False, message=f"未找到与“{query}”匹配的文件。")
            paths = [str(path) for path in matches]
            return SkillResult(
                success=True,
                message=f"找到 {len(paths)} 个结果：" + "；".join(path.name for path in matches[:5]),
                data={"paths": paths, "count": len(paths)},
            )

        if not matches:
            return SkillResult(success=False, message=f"未找到文件：{query}")
        target = matches[0]
        if operation == "open_file":
            if not target.is_file():
                return SkillResult(success=False, message="目标不是文件。")
            return self._open(target, "文件")
        if operation == "file_info":
            return self._file_info(target)
        return SkillResult(success=False, message="无法识别文件操作。")

    def _search(
        self, query: str, directory_key: str | None, sort_latest: bool
    ) -> list[Path]:
        roots: tuple[Path, ...]
        if directory_key:
            root = self._directories.get(directory_key.casefold())
            roots = (root,) if root else ()
        else:
            roots = self._allowed_roots

        normalized_query = query.casefold().lstrip(".")
        extension_only = normalized_query in {
            "pdf",
            "txt",
            "doc",
            "docx",
            "xls",
            "xlsx",
            "csv",
        }
        found: list[Path] = []
        for root in roots:
            if not root.is_dir():
                continue
            try:
                candidates = root.rglob("*")
                for candidate in candidates:
                    if not candidate.is_file():
                        continue
                    try:
                        resolved = require_allowed_path(candidate, self._allowed_roots)
                    except (PermissionError, OSError):
                        continue
                    matches = (
                        resolved.suffix.casefold() == f".{normalized_query}"
                        if extension_only
                        else normalized_query in resolved.name.casefold()
                    )
                    if matches:
                        found.append(resolved)
                        if len(found) >= self._max_results:
                            break
            except OSError:
                continue
            if len(found) >= self._max_results:
                break

        if sort_latest:
            found.sort(key=lambda path: path.stat().st_mtime, reverse=True)
        else:
            found.sort(key=lambda path: path.name.casefold())
        return found

    def _open(self, path: Path, kind: str) -> SkillResult:
        try:
            self._opener(path)
        except OSError as exc:
            return SkillResult(success=False, message=f"无法打开{kind}：{exc}")
        return SkillResult(
            success=True,
            message=f"已打开{kind}：{path.name}",
            data={"path": str(path)},
        )

    @staticmethod
    def _file_info(path: Path) -> SkillResult:
        try:
            stat = path.stat()
        except OSError as exc:
            return SkillResult(success=False, message=f"无法读取文件信息：{exc}")
        return SkillResult(
            success=True,
            message=f"{path.name}，大小 {stat.st_size} 字节。",
            data={
                "path": str(path),
                "size_bytes": stat.st_size,
                "modified_at": datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(),
                "is_file": path.is_file(),
            },
        )
