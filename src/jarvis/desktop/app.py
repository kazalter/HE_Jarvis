"""PySide6 desktop window, tray icon, and push-to-talk controls."""

from __future__ import annotations

import html
import os
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from loguru import logger
from PySide6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, Signal
from PySide6.QtGui import (
    QCloseEvent,
    QColor,
    QFont,
    QFontDatabase,
    QIcon,
    QPainter,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSystemTrayIcon,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from jarvis.config import Settings
from jarvis.desktop.hotkey import GlobalHotkeyThread
from jarvis.desktop.session import DesktopResponse, DesktopSession
from jarvis.desktop.settings_dialog import SettingsDialog
from jarvis.main import JarvisRuntime, build_runtime
from jarvis.models import RouteResult, SpeechTranscription
from jarvis.speech.errors import SpeechError, TextToSpeechError

_APP_FONT_CONFIGURED = False


def configure_application_font() -> None:
    """Load a Windows Chinese font explicitly, including for offscreen rendering."""

    global _APP_FONT_CONFIGURED
    if _APP_FONT_CONFIGURED:
        return
    app = QApplication.instance()
    if app is None:
        return
    windows_directory = Path(os.environ.get("WINDIR", r"C:\Windows"))
    candidates = (
        windows_directory / "Fonts/msyh.ttc",
        windows_directory / "Fonts/segoeui.ttf",
    )
    for candidate in candidates:
        if not candidate.is_file():
            continue
        font_id = QFontDatabase.addApplicationFont(str(candidate))
        families = QFontDatabase.applicationFontFamilies(font_id)
        if families:
            app.setFont(QFont(families[0], 10))
            _APP_FONT_CONFIGURED = True
            return
    _APP_FONT_CONFIGURED = True


class WorkerSignals(QObject):
    result = Signal(object)
    error = Signal(str)
    status = Signal(str)
    finished = Signal()


class FunctionWorker(QRunnable):
    def __init__(
        self,
        function: Callable[[Callable[[str], None]], Any],
    ) -> None:
        super().__init__()
        self.function = function
        self.signals = WorkerSignals()

    def run(self) -> None:
        try:
            result = self.function(self.signals.status.emit)
        except SpeechError as exc:
            self.signals.error.emit(str(exc))
        except Exception:
            logger.exception("desktop background task failed")
            self.signals.error.emit("后台任务执行失败，请查看日志。")
        else:
            self.signals.result.emit(result)
        finally:
            self.signals.finished.emit()


class JarvisDesktopWindow(QMainWindow):
    def __init__(
        self,
        settings: Settings,
        session: DesktopSession,
        *,
        voice_input: Any | None = None,
        text_to_speech: Any | None = None,
    ) -> None:
        super().__init__()
        configure_application_font()
        self._settings = settings
        self._session = session
        self._voice_input = voice_input
        self._text_to_speech = text_to_speech
        self._thread_pool = QThreadPool.globalInstance()
        self._workers: set[FunctionWorker] = set()
        self._voice_stop_event: threading.Event | None = None
        self._tray_available = False
        self._command_busy = False

        self.setWindowTitle("Jarvis Desktop Agent")
        self.setWindowIcon(create_app_icon())
        self.resize(720, 590)
        self.setMinimumSize(580, 460)
        self._build_ui()
        self._apply_style()
        self.append_message(
            "Jarvis",
            "本地助手已就绪。可输入命令，或点击麦克风进行一次按键录音。",
        )

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        header = QHBoxLayout()
        mark = QLabel("J")
        mark.setObjectName("mark")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setFixedSize(42, 42)
        title_box = QVBoxLayout()
        title = QLabel("JARVIS")
        title.setObjectName("title")
        subtitle = QLabel("LOCAL-FIRST DESKTOP AGENT")
        subtitle.setObjectName("subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addWidget(mark)
        header.addLayout(title_box)
        header.addStretch()
        self.status_badge = QLabel("● LOCAL")
        self.status_badge.setObjectName("statusBadge")
        header.addWidget(self.status_badge)
        layout.addLayout(header)

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setObjectName("divider")
        layout.addWidget(divider)

        self.transcript = QTextBrowser()
        self.transcript.setObjectName("transcript")
        self.transcript.setOpenExternalLinks(False)
        layout.addWidget(self.transcript, 1)

        input_row = QHBoxLayout()
        self.command_input = QLineEdit()
        self.command_input.setObjectName("commandInput")
        self.command_input.setPlaceholderText("输入本地命令，例如：现在几点")
        self.command_input.setClearButtonEnabled(True)
        self.command_input.returnPressed.connect(self.submit_current_text)
        self.send_button = QPushButton("发送")
        self.send_button.setObjectName("primaryButton")
        self.send_button.clicked.connect(self.submit_current_text)
        input_row.addWidget(self.command_input, 1)
        input_row.addWidget(self.send_button)
        layout.addLayout(input_row)

        action_row = QHBoxLayout()
        self.voice_button = QPushButton("●  开始语音")
        self.voice_button.setObjectName("voiceButton")
        self.voice_button.setEnabled(self._voice_input is not None)
        self.voice_button.clicked.connect(self.toggle_voice)
        settings_button = QPushButton("设置摘要")
        settings_button.setObjectName("secondaryButton")
        settings_button.clicked.connect(self.show_settings)
        action_row.addWidget(self.voice_button)
        action_row.addWidget(settings_button)
        action_row.addStretch()
        self.status_label = QLabel("Ctrl + Alt + J 显示或隐藏")
        self.status_label.setObjectName("footerStatus")
        action_row.addWidget(self.status_label)
        layout.addLayout(action_row)

        self.setCentralWidget(root)

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QWidget#root { background: #0b1020; color: #e8eefc; }
            QLabel#mark {
                background: #4f7cff; color: white; border-radius: 12px;
                font-size: 22px; font-weight: 800;
            }
            QLabel#title { color: #f4f7ff; font-size: 20px; font-weight: 800; letter-spacing: 3px; }
            QLabel#subtitle { color: #7485a9; font-size: 10px; letter-spacing: 1px; }
            QLabel#statusBadge {
                color: #67e8b6; background: #12283a; border: 1px solid #1d4a55;
                border-radius: 10px; padding: 5px 10px; font-weight: 700;
            }
            QFrame#divider { color: #202b46; }
            QTextBrowser#transcript {
                background: #11182a; border: 1px solid #202b46; border-radius: 14px;
                padding: 12px; color: #dce6ff; selection-background-color: #4f7cff;
            }
            QLineEdit#commandInput {
                min-height: 42px; background: #11182a; border: 1px solid #293756;
                border-radius: 11px; padding: 0 14px; color: #f4f7ff; font-size: 14px;
            }
            QLineEdit#commandInput:focus { border: 1px solid #5d85ff; }
            QPushButton { min-height: 40px; border-radius: 10px; padding: 0 16px; font-weight: 700; }
            QPushButton#primaryButton { background: #4f7cff; color: white; border: none; }
            QPushButton#primaryButton:hover { background: #638cff; }
            QPushButton#voiceButton, QPushButton#secondaryButton {
                background: #17213a; color: #cbd8f6; border: 1px solid #2a3a5e;
            }
            QPushButton#voiceButton:hover, QPushButton#secondaryButton:hover { background: #202d4b; }
            QPushButton:disabled { color: #65718a; background: #121827; border-color: #20283a; }
            QLabel#footerStatus { color: #6f809f; font-size: 11px; }
            QLabel#settingsNote { color: #6f809f; padding-top: 8px; }
            QDialog { background: #0f1627; color: #e8eefc; }
            """
        )

    def append_message(self, sender: str, message: str) -> None:
        safe_sender = html.escape(sender)
        safe_message = html.escape(message).replace("\n", "<br>")
        color = "#6ee7b7" if sender == "Jarvis" else "#8fb0ff"
        self.transcript.append(
            f'<div style="margin:8px 0"><b style="color:{color}">{safe_sender}</b>'
            f'<div style="margin-top:3px;color:#dce6ff">{safe_message}</div></div>'
        )
        scrollbar = self.transcript.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def set_status(self, text: str) -> None:
        self.status_label.setText(text)

    def set_tray_available(self, available: bool) -> None:
        self._tray_available = available

    def submit_current_text(self) -> None:
        text = self.command_input.text().strip()
        if not text or self._command_busy:
            return
        self.command_input.clear()
        self.submit_text(text)

    def submit_text(self, text: str, *, echo: bool = True) -> None:
        normalized = text.strip()
        if not normalized or self._command_busy:
            return
        if echo:
            self.append_message("你", normalized)
        self._set_command_busy(True)
        worker = FunctionWorker(lambda _status: self._session.process(normalized))
        worker.signals.result.connect(self._command_finished)
        worker.signals.error.connect(self._command_failed)
        self._start_worker(worker)

    def _set_command_busy(self, busy: bool) -> None:
        self._command_busy = busy
        controls_available = not busy and self._voice_stop_event is None
        self.command_input.setEnabled(controls_available)
        self.send_button.setEnabled(controls_available)
        self.voice_button.setEnabled(
            self._voice_input is not None and controls_available
        )
        self.set_status("正在处理…" if busy else "Ctrl + Alt + J 显示或隐藏")

    def _command_finished(self, value: object) -> None:
        self._set_command_busy(False)
        if not isinstance(value, DesktopResponse):
            self._command_failed("桌面运行时返回了无效结果。")
            return
        self.append_message("Jarvis", value.message)
        if value.requires_confirmation:
            answer = QMessageBox.question(
                self,
                "确认高风险操作",
                value.message + "\n\n是否确认执行？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self._submit_confirmed(value.route)
            else:
                self.append_message("Jarvis", "操作已取消。")
            return
        self._speak(value.message)

    def _submit_confirmed(self, route: RouteResult) -> None:
        self._set_command_busy(True)
        worker = FunctionWorker(
            lambda _status: self._session.execute_route(route, confirmed=True)
        )
        worker.signals.result.connect(self._command_finished)
        worker.signals.error.connect(self._command_failed)
        self._start_worker(worker)

    def _command_failed(self, message: str) -> None:
        self._set_command_busy(False)
        self.append_message("Jarvis", message)

    def _speak(self, text: str) -> None:
        if self._text_to_speech is None:
            return
        try:
            self._text_to_speech.speak(text)
        except TextToSpeechError:
            self.append_message("Jarvis", "语音播报失败，已保留文字结果。")

    def toggle_voice(self) -> None:
        if self._voice_input is None:
            self.append_message("Jarvis", "语音输入未启用。")
            return
        if self._voice_stop_event is not None:
            self._voice_stop_event.set()
            self.voice_button.setEnabled(False)
            self.voice_button.setText("正在转写…")
            self.set_status("录音已结束，正在转写…")
            return

        stop_event = threading.Event()
        self._voice_stop_event = stop_event
        self.command_input.setEnabled(False)
        self.send_button.setEnabled(False)
        self.voice_button.setText("■  停止并识别")
        self.set_status("正在录音；再次点击停止")
        self.append_message("Jarvis", "录音已开始，请说话。")

        def capture(status: Callable[[str], None]) -> SpeechTranscription:
            return self._voice_input.capture_once(
                stop_event.wait,
                on_transcribing=lambda: status("录音已结束，正在转写…"),
            )

        worker = FunctionWorker(capture)
        worker.signals.status.connect(self.set_status)
        worker.signals.result.connect(self._voice_finished)
        worker.signals.error.connect(self._voice_failed)
        self._start_worker(worker)

    def _reset_voice(self) -> None:
        self._voice_stop_event = None
        controls_available = not self._command_busy
        self.command_input.setEnabled(controls_available)
        self.send_button.setEnabled(controls_available)
        self.voice_button.setEnabled(
            self._voice_input is not None and controls_available
        )
        self.voice_button.setText("●  开始语音")
        self.set_status("Ctrl + Alt + J 显示或隐藏")

    def _voice_finished(self, value: object) -> None:
        self._reset_voice()
        if not isinstance(value, SpeechTranscription):
            self._voice_failed("语音转写结果无效。")
            return
        self.append_message("你（语音）", value.text)
        self.submit_text(value.text, echo=False)

    def _voice_failed(self, message: str) -> None:
        self._reset_voice()
        self.append_message("Jarvis", message + " 已保留文字模式。")

    def _start_worker(self, worker: FunctionWorker) -> None:
        self._workers.add(worker)
        worker.signals.finished.connect(lambda: self._workers.discard(worker))
        self._thread_pool.start(worker)

    def show_settings(self) -> None:
        SettingsDialog(self._settings, self).exec()

    def toggle_visibility(self) -> None:
        if self.isVisible() and not self.isMinimized():
            self.hide()
        else:
            self.show_window()

    def show_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.command_input.setFocus()

    def shutdown(self) -> None:
        if self._voice_stop_event is not None:
            self._voice_stop_event.set()
        self._thread_pool.waitForDone(3000)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._tray_available:
            event.ignore()
            self.hide()
            self.set_status("Jarvis 正在系统托盘运行")
        else:
            event.accept()


def create_app_icon(size: int = 64) -> QIcon:
    pixmap = QPixmap(QSize(size, size))
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#4f7cff"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(2, 2, size - 4, size - 4, 16, 16)
    painter.setPen(QColor("white"))
    font = painter.font()
    font.setBold(True)
    font.setPixelSize(int(size * 0.52))
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "J")
    painter.end()
    return QIcon(pixmap)


def _build_tray(
    app: QApplication, window: JarvisDesktopWindow, icon: QIcon
) -> QSystemTrayIcon | None:
    if not QSystemTrayIcon.isSystemTrayAvailable():
        return None
    tray = QSystemTrayIcon(icon, app)
    tray.setToolTip("Jarvis Desktop Agent")
    menu = QMenu()
    show_action = menu.addAction("显示 / 隐藏 Jarvis")
    show_action.triggered.connect(window.toggle_visibility)
    voice_action = menu.addAction("开始语音输入")
    voice_action.setEnabled(window._voice_input is not None)
    voice_action.triggered.connect(lambda: (window.show_window(), window.toggle_voice()))
    menu.addSeparator()
    quit_action = menu.addAction("退出")
    quit_action.triggered.connect(app.quit)
    tray.setContextMenu(menu)
    tray.activated.connect(
        lambda reason: window.toggle_visibility()
        if reason == QSystemTrayIcon.ActivationReason.Trigger
        else None
    )
    tray.show()
    window.set_tray_available(True)
    return tray


def run_desktop(runtime: JarvisRuntime | None = None) -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Jarvis Desktop Agent")
    app.setQuitOnLastWindowClosed(False)
    configure_application_font()
    icon = create_app_icon()
    app.setWindowIcon(icon)

    try:
        selected_runtime = runtime or build_runtime()
    except Exception:
        logger.exception("desktop startup failed")
        QMessageBox.critical(None, "Jarvis 启动失败", "配置或运行时初始化失败，请查看日志。")
        return 1

    session = DesktopSession(selected_runtime.router, selected_runtime.registry)
    window = JarvisDesktopWindow(
        selected_runtime.settings,
        session,
        voice_input=selected_runtime.voice_input,
        text_to_speech=selected_runtime.text_to_speech,
    )
    tray = (
        _build_tray(app, window, icon)
        if selected_runtime.settings.desktop.minimize_to_tray
        else None
    )
    if tray is None:
        app.setQuitOnLastWindowClosed(True)

    hotkey: GlobalHotkeyThread | None = None
    if (
        os.name == "nt"
        and selected_runtime.settings.desktop.global_hotkey_enabled
    ):
        hotkey = GlobalHotkeyThread()
        hotkey.activated.connect(window.toggle_visibility)
        hotkey.failed.connect(window.set_status)
        hotkey.start()

    def shutdown() -> None:
        window.shutdown()
        if hotkey is not None:
            hotkey.stop()

    app.aboutToQuit.connect(shutdown)
    window._desktop_references = (tray, hotkey)  # Keep Qt objects alive.
    if selected_runtime.settings.desktop.start_minimized and tray is not None:
        tray.showMessage(
            "Jarvis Desktop Agent",
            "Jarvis 已在系统托盘运行，按 Ctrl + Alt + J 打开。",
            QSystemTrayIcon.MessageIcon.Information,
            3000,
        )
    else:
        window.show_window()
    return app.exec()


def main() -> None:
    raise SystemExit(run_desktop())


if __name__ == "__main__":
    main()
