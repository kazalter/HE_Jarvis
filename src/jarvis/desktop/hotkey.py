"""Windows global hotkey using RegisterHotKey instead of keyboard hooks."""

from __future__ import annotations

import ctypes
import os
from collections.abc import Callable, Iterator
from typing import Protocol

from PySide6.QtCore import QThread, Signal

_HOTKEY_ID = 0x4A41
_WM_HOTKEY = 0x0312
_WM_QUIT = 0x0012
_MOD_ALT = 0x0001
_MOD_CONTROL = 0x0002
_MOD_NOREPEAT = 0x4000


class HotkeyBackend(Protocol):
    def register(self) -> bool: ...

    def events(self) -> Iterator[bool]: ...

    def stop(self) -> None: ...

    def unregister(self) -> None: ...


class WindowsHotkeyBackend:
    """Blocking Win32 message loop owned by a dedicated thread."""

    def __init__(self, virtual_key: int = ord("J")) -> None:
        if os.name != "nt":
            raise OSError("全局快捷键仅支持 Windows。")
        self._virtual_key = virtual_key
        self._thread_id = 0
        self._user32 = ctypes.windll.user32  # type: ignore[attr-defined]
        self._kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]

    def register(self) -> bool:
        self._thread_id = int(self._kernel32.GetCurrentThreadId())
        modifiers = _MOD_CONTROL | _MOD_ALT | _MOD_NOREPEAT
        return bool(
            self._user32.RegisterHotKey(
                None, _HOTKEY_ID, modifiers, self._virtual_key
            )
        )

    def events(self) -> Iterator[bool]:
        from ctypes import wintypes

        message = wintypes.MSG()
        while True:
            result = int(
                self._user32.GetMessageW(ctypes.byref(message), None, 0, 0)
            )
            if result == 0:
                return
            if result == -1:
                raise OSError("Windows 快捷键消息循环失败。")
            yield message.message == _WM_HOTKEY and message.wParam == _HOTKEY_ID

    def stop(self) -> None:
        if self._thread_id:
            self._user32.PostThreadMessageW(self._thread_id, _WM_QUIT, 0, 0)

    def unregister(self) -> None:
        self._user32.UnregisterHotKey(None, _HOTKEY_ID)


class GlobalHotkeyThread(QThread):
    """Emit a Qt signal whenever Ctrl+Alt+J is pressed."""

    activated = Signal()
    failed = Signal(str)

    def __init__(
        self,
        backend_factory: Callable[[], HotkeyBackend] = WindowsHotkeyBackend,
    ) -> None:
        super().__init__()
        self._backend_factory = backend_factory
        self._backend: HotkeyBackend | None = None

    def run(self) -> None:
        try:
            backend = self._backend_factory()
            self._backend = backend
            if not backend.register():
                self.failed.emit("Ctrl + Alt + J 注册失败，可能已被其他程序占用。")
                return
            if self.isInterruptionRequested():
                backend.stop()
            for activated in backend.events():
                if self.isInterruptionRequested():
                    break
                if activated:
                    self.activated.emit()
        except OSError as exc:
            self.failed.emit(str(exc))
        finally:
            backend = self._backend
            if backend is not None:
                backend.unregister()
            self._backend = None

    def stop(self) -> None:
        self.requestInterruption()
        backend = self._backend
        if backend is not None:
            backend.stop()
        self.wait(3000)
