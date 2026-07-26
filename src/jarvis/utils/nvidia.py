"""Windows CUDA runtime discovery for pip-installed NVIDIA libraries."""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path
from typing import Any

_DLL_DIRECTORY_HANDLES: list[Any] = []
_PRELOADED_LIBRARIES: list[Any] = []
_CONFIGURED = False


def configure_cuda_dlls() -> tuple[Path, ...]:
    """Expose pip-installed CUDA DLLs to CTranslate2 on Windows."""

    global _CONFIGURED
    if _CONFIGURED or os.name != "nt":
        return ()

    nvidia_root = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    bin_directories = tuple(sorted(nvidia_root.glob("*/bin")))
    if not bin_directories:
        raise RuntimeError(
            "未找到项目内 CUDA 运行库，请运行 scripts\\setup-gpu.ps1。"
        )

    for directory in bin_directories:
        _DLL_DIRECTORY_HANDLES.append(os.add_dll_directory(str(directory)))

    preload_order = (
        nvidia_root / "cuda_runtime/bin/cudart64_12.dll",
        nvidia_root / "cublas/bin/cublasLt64_12.dll",
        nvidia_root / "cublas/bin/cublas64_12.dll",
    )
    try:
        for library in preload_order:
            if not library.is_file():
                raise FileNotFoundError(library)
            _PRELOADED_LIBRARIES.append(ctypes.WinDLL(str(library)))
    except (FileNotFoundError, OSError) as exc:
        raise RuntimeError(
            "CUDA DLL 加载失败，请重新运行 scripts\\setup-gpu.ps1。"
        ) from exc

    _CONFIGURED = True
    return bin_directories
