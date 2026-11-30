"""Shared test setup: headless Qt, and settings/logs in a temp folder so tests
never touch the real Apollo LED config."""
import os
import tempfile

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_HOME = tempfile.mkdtemp(prefix="apollo-led-tests-")
for var in ("APPDATA", "HOME", "XDG_CONFIG_HOME"):
    os.environ[var] = _HOME


@pytest.fixture
def config_dir():
    return _HOME


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])
