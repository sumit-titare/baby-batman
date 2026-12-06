"""CLI and packaged entry point for Baby Batman."""

from __future__ import annotations

import logging
import signal
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from baby_batman.app import BabyBatmanApp


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(name)s: %(message)s")
    qt_app = QApplication(sys.argv)
    controller = BabyBatmanApp(qt_app)

    # Allow clean Ctrl+C exit when running from terminal
    def _handle_sigint(_signum, _frame) -> None:
        controller.quit()

    signal.signal(signal.SIGINT, _handle_sigint)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_sigint)

    # Periodic lightweight wakeup so Python signal handlers fire promptly on terminal Ctrl+C
    sig_timer = QTimer()
    sig_timer.setInterval(500)
    sig_timer.timeout.connect(lambda: None)
    sig_timer.start()

    controller.start()
    return qt_app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
