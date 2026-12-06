"""Measure cold startup latency, resident memory (RSS), and idle CPU usage."""

from __future__ import annotations

import os
import resource
import sys
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from baby_batman.app import BabyBatmanApp
from baby_batman.behavior.fsm import PetState


def main() -> None:
    t0 = time.perf_counter()
    qt_app = QApplication(sys.argv)
    tmp_settings = Path(tempfile.gettempdir()) / "baby_batman_bench_settings.json"
    tmp_clipboard = Path(tempfile.gettempdir()) / "baby_batman_bench_clipboard.json"
    tmp_settings.unlink(missing_ok=True)
    tmp_clipboard.unlink(missing_ok=True)

    controller = BabyBatmanApp(qt_app, settings_path=tmp_settings, clipboard_path=tmp_clipboard)
    controller.overlay.fsm._transition(PetState.IDLE)
    controller.start()
    qt_app.processEvents()
    startup_sec = time.perf_counter() - t0

    # Force calm IDLE state for a 3-second idle CPU measurement
    controller.overlay.fsm._transition(PetState.IDLE, duration=60.0)
    controller.overlay._sync_timer_interval(controller.overlay.fsm.recommended_tick_ms())

    cpu_start = time.process_time()
    wall_start = time.perf_counter()

    def _finish() -> None:
        cpu_elapsed = time.process_time() - cpu_start
        wall_elapsed = max(0.001, time.perf_counter() - wall_start)
        idle_cpu_pct = (cpu_elapsed / wall_elapsed) * 100.0

        # ru_maxrss is bytes on macOS, kilobytes on Linux
        rss_raw = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        rss_mb = rss_raw / (1024 * 1024) if sys.platform == "darwin" else rss_raw / 1024.0

        print(f"startup_sec={startup_sec:.3f}")
        print(f"idle_cpu_pct={idle_cpu_pct:.2f}")
        print(f"peak_rss_mb={rss_mb:.1f}")
        controller.quit()
        tmp_settings.unlink(missing_ok=True)
        tmp_clipboard.unlink(missing_ok=True)

    QTimer.singleShot(3000, _finish)
    qt_app.exec()


if __name__ == "__main__":
    main()
