from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent

BUILD_DIR = PROJECT_ROOT / "build"
THIRD_PARTY_DIR = PROJECT_ROOT / "third_party"
TMP_DIR = PROJECT_ROOT / "tmp"
OUTPUT_DIR = PROJECT_ROOT / "output"
TRACE_DIR = PROJECT_ROOT / "traces"
LOG_DIR = PROJECT_ROOT / "logs"
TEST_OUTPUT_DIR = PROJECT_ROOT / "test_output"
CACHE_DIR = PROJECT_ROOT / ".cache"

for _d in (
    BUILD_DIR,
    THIRD_PARTY_DIR,
    TMP_DIR,
    OUTPUT_DIR,
    TRACE_DIR,
    LOG_DIR,
    TEST_OUTPUT_DIR,
    CACHE_DIR,
):
    _d.mkdir(parents=True, exist_ok=True)
