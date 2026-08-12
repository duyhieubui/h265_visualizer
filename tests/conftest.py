"""Pytest configuration for headless Qt testing."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
