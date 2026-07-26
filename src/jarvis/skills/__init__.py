"""Built-in Jarvis skills."""

from jarvis.skills.app_skill import AppSkill
from jarvis.skills.base import BaseSkill
from jarvis.skills.file_skill import FileSkill
from jarvis.skills.registry import SkillRegistry
from jarvis.skills.system_skill import SystemSkill
from jarvis.skills.time_skill import TimeSkill
from jarvis.skills.todo_skill import TodoSkill
from jarvis.skills.web_skill import WebSkill

__all__ = [
    "AppSkill",
    "BaseSkill",
    "FileSkill",
    "SkillRegistry",
    "SystemSkill",
    "TimeSkill",
    "TodoSkill",
    "WebSkill",
]
