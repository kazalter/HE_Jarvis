from types import SimpleNamespace
from typing import Any

from jarvis.safety.permissions import RiskLevel
from jarvis.skills.system_skill import SystemSkill


class FakeProcessError(Exception):
    pass


class FakePsutil:
    NoSuchProcess = FakeProcessError
    AccessDenied = FakeProcessError

    @staticmethod
    def cpu_percent(interval: float) -> float:
        assert interval == 0.1
        return 12.5

    @staticmethod
    def virtual_memory() -> SimpleNamespace:
        return SimpleNamespace(percent=63.0, available=4_000, total=10_000)

    @staticmethod
    def disk_usage(path: str) -> SimpleNamespace:
        assert path
        return SimpleNamespace(percent=70.0, free=5 * 1024**3, total=20 * 1024**3)

    @staticmethod
    def sensors_battery() -> SimpleNamespace:
        return SimpleNamespace(percent=88.0, power_plugged=True)

    @staticmethod
    def process_iter(attrs: list[str]) -> list[Any]:
        assert attrs == ["pid", "name"]
        return [SimpleNamespace(info={"pid": 1, "name": "system.exe"})]


class FakeVolume:
    def __init__(self) -> None:
        self.operations: list[str] = []

    def change(self, operation: str) -> None:
        self.operations.append(operation)


def test_system_metrics_return_numeric_data() -> None:
    skill = SystemSkill(psutil_module=FakePsutil())

    cpu = skill.execute("查看 CPU 使用率", operation="cpu")
    memory = skill.execute("查看内存使用率", operation="memory")
    disk = skill.execute("还有多少磁盘空间", operation="disk")
    battery = skill.execute("查看电池状态", operation="battery")

    assert cpu.data["cpu_percent"] == 12.5
    assert memory.data["memory_percent"] == 63.0
    assert disk.data["free_bytes"] == 5 * 1024**3
    assert battery.data == {"battery_percent": 88.0, "charging": True}


def test_process_result_is_compressed() -> None:
    result = SystemSkill(psutil_module=FakePsutil()).execute(
        "查看当前运行进程", operation="processes"
    )

    assert result.data["processes"] == [{"pid": 1, "name": "system.exe"}]


def test_volume_control_is_medium_risk() -> None:
    volume = FakeVolume()
    skill = SystemSkill(psutil_module=FakePsutil(), volume_controller=volume)
    match = skill.match("把音量调低")

    assert skill.risk_level("把音量调低", **match.extracted_parameters) is RiskLevel.MEDIUM
    result = skill.execute("把音量调低", **match.extracted_parameters)

    assert result.success is True
    assert volume.operations == ["volume_down"]
