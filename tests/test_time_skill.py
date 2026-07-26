from datetime import datetime

from jarvis.skills.time_skill import TimeSkill


def test_time_skill_returns_local_time() -> None:
    skill = TimeSkill(clock=lambda: datetime(2026, 3, 21, 16, 5, 9))

    result = skill.execute("现在几点")

    assert result.success is True
    assert result.message == "现在是 16:05:09。"
    assert result.data == {"time": "16:05:09"}


def test_time_skill_returns_local_date() -> None:
    skill = TimeSkill(clock=lambda: datetime(2026, 3, 21, 16, 5, 9))

    result = skill.execute("今天几号")

    assert result.success is True
    assert result.message == "今天是 2026年3月21日。"
    assert result.data == {"date": "2026-03-21"}


def test_time_skill_starts_non_blocking_timer() -> None:
    scheduled: list[tuple[float, object]] = []
    notifications: list[bool] = []
    skill = TimeSkill(
        timer_scheduler=lambda seconds, callback: scheduled.append((seconds, callback)),
        timer_notifier=lambda: notifications.append(True),
    )
    match = skill.match("设置一个 5 分钟计时器")

    result = skill.execute("设置一个 5 分钟计时器", **match.extracted_parameters)

    assert result.success is True
    assert result.data == {"seconds": 300}
    assert scheduled[0][0] == 300.0
    callback = scheduled[0][1]
    assert callable(callback)
    callback()
    assert notifications == [True]


def test_time_skill_rejects_invalid_timer_duration() -> None:
    result = TimeSkill().execute("ignored", operation="timer", seconds=0)

    assert result.success is False


def test_time_skill_rejects_unknown_query() -> None:
    result = TimeSkill().execute("明天天气")

    assert result.success is False
    assert result.data == {}
