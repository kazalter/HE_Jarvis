"""Read-only safe configuration summary for the desktop UI."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from jarvis.config import Settings


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Jarvis 设置摘要")
        self.setMinimumWidth(480)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.addRow("本地规则", QLabel("优先执行"))
        form.addRow(
            "全局快捷键",
            QLabel(
                settings.desktop.global_hotkey
                if settings.desktop.global_hotkey_enabled
                else "未启用"
            ),
        )
        form.addRow(
            "系统托盘",
            QLabel("已启用" if settings.desktop.minimize_to_tray else "未启用"),
        )
        form.addRow("LLM", QLabel(self._llm_summary(settings)))
        form.addRow("语音输入", QLabel(self._speech_summary(settings)))
        form.addRow("语音播报", QLabel("已启用" if settings.tts.enabled else "未启用"))
        form.addRow("DataSkill", QLabel("已启用" if settings.data.enabled else "未启用"))
        form.addRow(
            "数据输出",
            self._selectable_label(str(settings.data.output_directory)),
        )
        form.addRow(
            "允许目录",
            self._selectable_label("、".join(settings.paths.allowed_search_directories)),
        )

        note = QLabel(
            "此窗口不会显示或编辑 API Key。完整配置位于 config/settings.yaml 和本地 .env。"
        )
        note.setWordWrap(True)
        note.setObjectName("settingsNote")

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(note)
        layout.addWidget(buttons)

    @staticmethod
    def _selectable_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        label.setWordWrap(True)
        return label

    @staticmethod
    def _llm_summary(settings: Settings) -> str:
        if not settings.llm.enabled:
            return "未启用"
        return f"{settings.llm.provider} / {settings.llm.model}"

    @staticmethod
    def _speech_summary(settings: Settings) -> str:
        if not settings.speech.enabled:
            return "未启用"
        model = Path(settings.speech.whisper_model).name
        return f"{model} / {settings.speech.device} / {settings.speech.compute_type}"
