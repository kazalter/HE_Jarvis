"""Local time and date queries."""

from __future__ import annotations

import re
import threading
from collections.abc import Callable
from datetime import datetime
from typing import Any

from jarvis.models import SkillMatch, SkillResult
from jarvis.skills.base import BaseSkill


TimerScheduler = Callable[[float, Callable[[], None]], None]


def _default_timer_notifier() -> None:
    try:
        import winsound

        winsound.MessageBeep(winsound.MB_ICONASTERISK)
    except (ImportError, RuntimeError):
        return


def _default_timer_scheduler(seconds: float, callback: Callable[[], None]) -> None:
    timer = threading.Timer(seconds, callback)
    timer.daemon = True
    timer.start()


class TimeSkill(BaseSkill):
    """Answer current date and time using the local system clock."""

    name = "time_skill"
    description = "查询本机当前时间或日期。"
    examples = ("现在几点", "今天几号", "设置一个 5 分钟计时器")
    llm_parameters = {
        "operation": "current_time | current_date | timer",
        "seconds": "integer 1..86400, required only for timer",
    }

    _time_pattern = re.compile(
        r"^(?:现在|当前)?(?:是)?几点(?:了)?[。！？!?]?$|^当前时间[。！？!?]?$"
    )
    _date_pattern = re.compile(
        r"^(?:今天|当前)(?:是)?(?:几号|几月几日|什么日期)[。！？!?]?$|^当前日期[。！？!?]?$"
    )

    _timer_pattern = re.compile(
        r"^(?:设置|开始)?(?:一个)?(\d{1,5})(秒|分钟)(?:的)?计时器[。！？!?]?$"
    )

    def __init__(
        self,
        clock: Callable[[], datetime] | None = None,
        timer_scheduler: TimerScheduler | None = None,
        timer_notifier: Callable[[], None] | None = None,
    ) -> None:
        self._clock = clock or datetime.now
        self._timer_scheduler = timer_scheduler or _default_timer_scheduler
        self._timer_notifier = timer_notifier or _default_timer_notifier

    def match(self, text: str) -> SkillMatch:
        normalized_text = re.sub(r"\s+", "", text.strip())
        operation: str | None = None
        if self._time_pattern.fullmatch(normalized_text):
            operation = "current_time"
        elif self._date_pattern.fullmatch(normalized_text):
            operation = "current_date"
        else:
            timer_match = self._timer_pattern.fullmatch(normalized_text)
            if timer_match:
                value = int(timer_match.group(1))
                seconds = value * 60 if timer_match.group(2) == "分钟" else value
                return SkillMatch(
                    skill_name=self.name,
                    confidence=1.0,
                    extracted_parameters={"operation": "timer", "seconds": seconds},
                )

        return SkillMatch(
            skill_name=self.name,
            confidence=1.0 if operation else 0.0,
            extracted_parameters={"operation": operation} if operation else {},
        )

    def execute(self, text: str, **kwargs: Any) -> SkillResult:
        operation = kwargs.get("operation")
        if operation not in {"current_time", "current_date", "timer"}:
            match = self.match(text)
            operation = match.extracted_parameters.get("operation")

        now = self._clock()
        if operation == "current_time":
            return SkillResult(
                success=True,
                message=f"现在是 {now:%H:%M:%S}。",
                data={"time": now.strftime("%H:%M:%S")},
            )
        if operation == "current_date":
            return SkillResult(
                success=True,
                message=f"今天是 {now.year}年{now.month}月{now.day}日。",
                data={"date": now.date().isoformat()},
            )
        if operation == "timer":
            seconds = kwargs.get("seconds")
            if not isinstance(seconds, int) or not 1 <= seconds <= 86_400:
                return SkillResult(success=False, message="计时器时长必须在 1 秒到 24 小时之间。")
            self._timer_scheduler(float(seconds), self._timer_notifier)
            return SkillResult(
                success=True,
                message=f"已开始 {seconds} 秒计时器。",
                data={"seconds": seconds},
            )
        return SkillResult(success=False, message="无法识别时间查询类型。")
