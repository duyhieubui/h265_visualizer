#!/usr/bin/env python3
"""Setup script: clone and build HM-18.0 reference software.

Usage:
    python hm/setup_hm.py clone    # Clone HM-18.0 into third_party/HM
    python hm/setup_hm.py build    # Build HM into build/hm
    python hm/setup_hm.py all      # Clone + build

All paths stay inside the project root (spec §47).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
HM_REPO = "https://vcgit.hhi.fraunhofer.de/jvet/HM.git"
HM_TAG = "HM-18.0"
HM_SOURCE = PROJECT_ROOT / "third_party" / "HM"
HM_BUILD = PROJECT_ROOT / "build" / "hm"


def clone() -> None:
    if HM_SOURCE.exists() and (HM_SOURCE / ".git").exists():
        print(f"HM already cloned at {HM_SOURCE}")
        return

    HM_SOURCE.parent.mkdir(parents=True, exist_ok=True)

    print(f"Cloning HM ({HM_TAG}) from {HM_REPO} ...")
    subprocess.run(
        [
            "git", "clone",
            "--branch", HM_TAG,
            "--depth", "1",
            HM_REPO,
            str(HM_SOURCE),
        ],
        cwd=str(PROJECT_ROOT),
        check=True,
    )
    print(f"HM cloned to {HM_SOURCE}")

    apply_patches()


def apply_patches() -> None:
    patches = [
        "gcc16_compat.patch",
    ]
    for patch_name in patches:
        patch_path = PROJECT_ROOT / "hm" / "patches" / patch_name
        if patch_path.exists():
            print(f"Applying patch: {patch_name} ...")
            subprocess.run(
                ["git", "apply", str(patch_path)],
                cwd=str(HM_SOURCE),
                check=True,
            )


def build() -> None:
    if not HM_SOURCE.exists():
        print("Error: HM source not found. Run 'clone' first.")
        sys.exit(1)

    HM_BUILD.mkdir(parents=True, exist_ok=True)

    generator = []
    if sys.platform == "win32":
        generator = ["-G", "MinGW Makefiles"]

    print("Configuring HM with CMake ...")
    subprocess.run(
        ["cmake", "-S", str(HM_SOURCE), "-B", str(HM_BUILD)] + generator,
        cwd=str(PROJECT_ROOT),
        check=True,
    )

    print("Building HM ...")
    subprocess.run(
        ["cmake", "--build", str(HM_BUILD)],
        cwd=str(PROJECT_ROOT),
        check=True,
    )

    print(f"HM built in {HM_BUILD}")


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python hm/setup_hm.py [clone|build|all]")
        return 1

    action = sys.argv[1].lower()
    if action == "clone":
        clone()
    elif action == "build":
        build()
    elif action == "all":
        clone()
        build()
    else:
        print(f"Unknown action: {action}")
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
