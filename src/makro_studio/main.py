"""Application entry point for Makro Studio."""

from __future__ import annotations

import contextlib
import ctypes
import sys

from PySide6.QtWidgets import QApplication

from makro_studio.ui.main_window import MainWindow
from makro_studio.ui.theme import build_stylesheet


def _enable_windows_dpi_awareness() -> None:
    """Ensure coordinate spaces match physical pixels across monitors/DPI scaling."""
    if sys.platform != "win32":
        return
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        with contextlib.suppress(Exception):
            ctypes.windll.user32.SetProcessDPIAware()


def main() -> int:
    _enable_windows_dpi_awareness()
    app = QApplication(sys.argv)
    app.setApplicationName("Makro Studio")
    app.setStyle("Fusion")
    app.setStyleSheet(build_stylesheet())

    window = MainWindow()
    window.show()
    rc = int(app.exec())
    del window
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
