"""Find HM executables in the build output tree.

The HM CMake build places executables in different locations depending on
the generator and platform:
  - MinGW: third_party/HM/bin/mgwmake/gcc-mingw-<ver>/x86_64/release/
  - MSVC:  build/hm/bin/msvc/...  or  build/hm/TAppDecoder/TAppDecoder.exe
  - Linux: build/hm/TAppDecoder/TAppDecoder

This module searches for the executables automatically.
"""

from __future__ import annotations

import sys
from pathlib import Path

import paths


def find_hm_executable(name: str) -> Path | None:
    """Find an HM executable (TAppDecoder, TAppEncoder) in the build tree.

    Returns the path if found, None otherwise.
    """
    exe_name = f"{name}.exe" if sys.platform == "win32" else name

    search_dirs = [
        paths.BUILD_DIR / "hm" / name,
        paths.BUILD_DIR / "hm",
        paths.THIRD_PARTY_DIR / "HM" / "bin",
    ]

    for base in search_dirs:
        if not base.exists():
            continue
        # Search recursively for the exe
        for path in base.rglob(exe_name):
            if path.is_file():
                return path

    return None


def get_decoder_path() -> Path:
    """Return the path to the HM decoder executable.

    Raises FileNotFoundError if not found.
    """
    path = find_hm_executable("TAppDecoder")
    if path is None:
        raise FileNotFoundError(
            "HM decoder not found. Build HM first: "
            "python hm/setup_hm.py all"
        )
    return path


def get_encoder_path() -> Path:
    """Return the path to the HM encoder executable.

    Raises FileNotFoundError if not found.
    """
    path = find_hm_executable("TAppEncoder")
    if path is None:
        raise FileNotFoundError(
            "HM encoder not found. Build HM first: "
            "python hm/setup_hm.py all"
        )
    return path


def get_hm_environment() -> dict:
    """Return an environment dict with HM + MinGW DLL paths on PATH."""
    import os
    env = os.environ.copy()

    extra_paths = []
    for name in ("TAppDecoder", "TAppEncoder"):
        exe = find_hm_executable(name)
        if exe:
            extra_paths.append(str(exe.parent))

    # Also add MinGW bin if available (for runtime DLLs)
    for mingw_base in [
        paths.THIRD_PARTY_DIR / "HM",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages",
    ]:
        if mingw_base.exists():
            for p in mingw_base.rglob("mingw64/bin"):
                extra_paths.append(str(p))
            for p in mingw_base.rglob("mingw32/bin"):
                extra_paths.append(str(p))

    if extra_paths:
        env["PATH"] = os.pathsep.join(extra_paths) + os.pathsep + env.get("PATH", "")

    return env
