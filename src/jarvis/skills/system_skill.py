"""Local system status and safe volume controls."""

from __future__ import annotations

import ctypes
import os
import re
from pathlib import Path
from typing import Any, Protocol

import psutil

from jarvis.models import SkillMatch, SkillResult
from jarvis.safety.permissions import RiskLevel
from jarvis.skills.base import BaseSkill


class VolumeController(Protocol):
    def change(self, operation: str) -> None: ...


class WindowsVolumeController:
    _KEYS = {"volume_down": 0xAE, "volume_up": 0xAF, "volume_mute": 0xAD}

    def change(self, operation: str) -> None:
        if os.name != "nt":
            raise OSError("音量控制仅支持 Windows")
        virtual_key = self._KEYS[operation]
        user32 = ctypes.windll.user32  # type: ignore[attr-defined]
        presses = 2 if operation in {"volume_down", "volume_up"} else 1
        for _ in range(presses):
            user32.keybd_event(virtual_key, 0, 0, 0)
            user32.keybd_event(virtual_key, 0, 2, 0)


class SystemSkill(BaseSkill):
    name = "system_skill"
    description = "查询 CPU、内存、磁盘、电池和进程，或安全调节音量。"
    examples = ("查看 CPU 使用率", "查看内存使用率", "还有多少磁盘空间", "把音量调低")
    llm_parameters = {
        "operation": "cpu | memory | disk | battery | processes | volume_down | volume_up | volume_mute"
    }

    def __init__(
        self,
        psutil_module: Any = psutil,
        volume_controller: VolumeController | None = None,
    ) -> None:
        self._psutil = psutil_module
        self._volume = volume_controller or WindowsVolumeController()

    def match(self, text: str) -> SkillMatch:
        normalized = re.sub(r"\s+", "", text).casefold()
        operation: str | None = None
        if "cpu" in normalized and any(word in normalized for word in ("使用", "占用", "状态")):
            operation = "cpu"
        elif "内存" in normalized and any(word in normalized for word in ("使用", "占用", "多少", "状态")):
            operation = "memory"
        elif "磁盘" in normalized and any(word in normalized for word in ("空间", "使用", "剩余", "多少")):
            operation = "disk"
        elif "电池" in normalized and any(word in normalized for word in ("状态", "电量", "多少")):
            operation = "battery"
        elif "进程" in normalized and any(word in normalized for word in ("查看", "当前", "运行", "哪些")):
            operation = "processes"
        elif "音量" in normalized:
            if any(word in normalized for word in ("调低", "降低", "小一点", "减小")):
                operation = "volume_down"
            elif any(word in normalized for word in ("调高", "提高", "大一点", "增大")):
                operation = "volume_up"
            elif any(word in normalized for word in ("静音", "关闭声音")):
                operation = "volume_mute"

        return SkillMatch(
            skill_name=self.name,
            confidence=1.0 if operation else 0.0,
            extracted_parameters={"operation": operation} if operation else {},
        )

    def risk_level(self, text: str, **kwargs: Any) -> RiskLevel:
        operation = str(kwargs.get("operation") or "")
        return RiskLevel.MEDIUM if operation.startswith("volume_") else RiskLevel.LOW

    def execute(self, text: str, **kwargs: Any) -> SkillResult:
        operation = kwargs.get("operation")
        if not isinstance(operation, str):
            operation = self.match(text).extracted_parameters.get("operation")

        if operation == "cpu":
            percent = float(self._psutil.cpu_percent(interval=0.1))
            return SkillResult(
                success=True,
                message=f"当前 CPU 使用率为 {percent:.1f}%。",
                data={"cpu_percent": percent},
            )
        if operation == "memory":
            memory = self._psutil.virtual_memory()
            percent = float(memory.percent)
            return SkillResult(
                success=True,
                message=f"当前内存使用率为 {percent:.1f}%。",
                data={
                    "memory_percent": percent,
                    "available_bytes": int(memory.available),
                    "total_bytes": int(memory.total),
                },
            )
        if operation == "disk":
            anchor = Path.home().resolve().anchor or str(Path.home().resolve())
            disk = self._psutil.disk_usage(anchor)
            free_gb = float(disk.free) / (1024**3)
            percent = float(disk.percent)
            return SkillResult(
                success=True,
                message=f"系统盘已使用 {percent:.1f}%，剩余 {free_gb:.1f} GB。",
                data={
                    "disk_percent": percent,
                    "free_bytes": int(disk.free),
                    "total_bytes": int(disk.total),
                },
            )
        if operation == "battery":
            battery = self._psutil.sensors_battery()
            if battery is None:
                return SkillResult(success=False, message="未检测到电池信息。")
            percent = float(battery.percent)
            charging = bool(battery.power_plugged)
            status = "正在充电" if charging else "未充电"
            return SkillResult(
                success=True,
                message=f"当前电量 {percent:.1f}%，{status}。",
                data={"battery_percent": percent, "charging": charging},
            )
        if operation == "processes":
            processes = self._list_processes(limit=10)
            return SkillResult(
                success=True,
                message=f"当前进程示例：{'、'.join(item['name'] for item in processes)}",
                data={"processes": processes, "count": len(processes)},
            )
        if isinstance(operation, str) and operation.startswith("volume_"):
            try:
                self._volume.change(operation)
            except (KeyError, OSError) as exc:
                return SkillResult(success=False, message=f"音量控制失败：{exc}")
            messages = {
                "volume_down": "已调低音量。",
                "volume_up": "已调高音量。",
                "volume_mute": "已切换静音状态。",
            }
            return SkillResult(success=True, message=messages[operation])
        return SkillResult(success=False, message="无法识别系统操作。")

    def _list_processes(self, limit: int) -> list[dict[str, Any]]:
        processes: list[dict[str, Any]] = []
        for process in self._psutil.process_iter(["pid", "name"]):
            try:
                name = str(process.info.get("name") or "未知进程")
                processes.append({"pid": int(process.info["pid"]), "name": name})
            except (self._psutil.NoSuchProcess, self._psutil.AccessDenied, KeyError, TypeError):
                continue
            if len(processes) >= limit:
                break
        return processes
