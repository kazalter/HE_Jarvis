"""Safe default-browser search and URL opening."""

from __future__ import annotations

import re
import webbrowser
from collections.abc import Callable
from typing import Any
from urllib.parse import quote_plus, urlparse

from jarvis.models import SkillMatch, SkillResult
from jarvis.skills.base import BaseSkill

BrowserOpener = Callable[[str], bool]


class WebSkill(BaseSkill):
    name = "web_skill"
    description = "使用默认浏览器搜索关键词或打开安全网址。"
    examples = ("搜索 SQL 窗口函数", "用浏览器搜索武汉天气", "打开 GitHub")
    llm_parameters = {
        "operation": "search | open_url",
        "query": "search text, required for search",
        "url": "HTTP/HTTPS URL, required for open_url",
    }

    def __init__(
        self,
        search_url: str,
        known_sites: dict[str, str],
        opener: BrowserOpener | None = None,
    ) -> None:
        if "{query}" not in search_url:
            raise ValueError("搜索 URL 必须包含 {query} 占位符")
        self._search_url = search_url
        self._known_sites = {name.casefold(): url for name, url in known_sites.items()}
        self._opener = opener or webbrowser.open

    def match(self, text: str) -> SkillMatch:
        normalized = text.strip()
        search_match = re.fullmatch(
            r"^(?:用(?:默认)?浏览器)?(?:搜索|搜一下)\s*(.+?)[。！？!?]?$",
            normalized,
            flags=re.IGNORECASE,
        )
        if search_match:
            query = search_match.group(1).strip()
            if query:
                return self._match("search", query=query)

        open_match = re.fullmatch(
            r"^打开\s*(https?://\S+|www\.\S+|[^。！？!?]+)[。！？!?]?$",
            normalized,
            flags=re.IGNORECASE,
        )
        if open_match:
            destination = open_match.group(1).strip()
            site_url = self._known_sites.get(destination.casefold())
            if site_url or destination.casefold().startswith(("http://", "https://", "www.")):
                return self._match("open_url", url=site_url or destination)
        return SkillMatch(skill_name=self.name, confidence=0.0)

    def _match(self, operation: str, **parameters: Any) -> SkillMatch:
        return SkillMatch(
            skill_name=self.name,
            confidence=1.0,
            extracted_parameters={"operation": operation, **parameters},
        )

    @staticmethod
    def _safe_url(url: str) -> str | None:
        normalized_url = url if not url.casefold().startswith("www.") else f"https://{url}"
        parsed = urlparse(normalized_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return None
        if parsed.username or parsed.password:
            return None
        return normalized_url

    def execute(self, text: str, **kwargs: Any) -> SkillResult:
        parameters = kwargs or self.match(text).extracted_parameters
        operation = parameters.get("operation")
        if operation == "search":
            query = str(parameters.get("query") or "").strip()
            if not query:
                return SkillResult(success=False, message="搜索关键词不能为空。")
            requested_url = self._search_url.format(query=quote_plus(query))
            safe_url = self._safe_url(requested_url)
            if safe_url is None:
                return SkillResult(success=False, message="搜索地址配置不是有效的 HTTP 或 HTTPS 地址。")
            url = safe_url
            message = f"已在浏览器中搜索：{query}"
        elif operation == "open_url":
            requested_url = str(parameters.get("url") or "").strip()
            safe_url = self._safe_url(requested_url)
            if safe_url is None:
                return SkillResult(success=False, message="仅允许打开有效的 HTTP 或 HTTPS 地址。")
            url = safe_url
            message = f"已打开网址：{url}"
        else:
            return SkillResult(success=False, message="无法识别网页操作。")

        try:
            opened = self._opener(url)
        except (webbrowser.Error, OSError) as exc:
            return SkillResult(success=False, message=f"浏览器启动失败：{exc}")
        if opened is False:
            return SkillResult(success=False, message="默认浏览器未能打开该地址。")
        return SkillResult(success=True, message=message, data={"url": url})
