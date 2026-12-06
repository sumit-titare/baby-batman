"""Transient click-through spinning Batarang boomerang overlay (FR-09)."""

from __future__ import annotations

import math
from typing import List, Optional

from PySide6.QtCore import QPoint, QRect, QTimer
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QWidget

from baby_batman.platform.window import apply_native_overlay_behavior, configure_clickthrough_fx_widget


class BatarangOverlay(QWidget):
    """Spins a mini Batarang in a curved boomerang arc without intercepting clicks."""

    DURATION_SEC = 0.90
    TICK_MS = 25

    def __init__(
        self,
        frames: List[QPixmap],
        fps: int = 24,
        always_on_top: bool = True,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._frames = frames
        self._fps = max(1, fps)
        self._always_on_top = always_on_top

        self._origin = QPoint(0, 0)
        self._bounds = QRect(0, 0, 800, 600)
        self._facing_right = True
        self._elapsed = 0.0
        self._frame_idx = 0

        configure_clickthrough_fx_widget(self, always_on_top=always_on_top)
        if self._frames:
            self.setFixedSize(self._frames[0].size())

        self._timer = QTimer(self)
        self._timer.setInterval(self.TICK_MS)
        self._timer.timeout.connect(self._on_tick)

    def update_assets(self, frames: List[QPixmap], fps: int, always_on_top: bool) -> None:
        self._frames = frames
        self._fps = max(1, fps)
        if self._frames:
            self.setFixedSize(self._frames[0].size())
        if always_on_top != self._always_on_top:
            self._always_on_top = always_on_top
            was_visible = self.isVisible()
            configure_clickthrough_fx_widget(self, always_on_top=always_on_top)
            if was_visible:
                self.show()

    def launch(self, origin: QPoint, facing_right: bool, bounds: QRect) -> None:
        if not self._frames:
            return
        self._origin = origin
        self._facing_right = facing_right
        self._bounds = bounds
        self._elapsed = 0.0
        self._frame_idx = 0
        self._move_for_progress(0.0)
        self.show()
        apply_native_overlay_behavior(self, always_on_top=self._always_on_top)
        self._timer.start()

    def cancel(self) -> None:
        self._timer.stop()
        self.hide()

    def _move_for_progress(self, t: float) -> None:
        direction = 1.0 if self._facing_right else -1.0
        # Smooth boomerang out-and-back curve
        reach_x = min(220.0, max(90.0, self._bounds.width() * 0.16))
        arc_y = 64.0
        dx = direction * reach_x * math.sin(math.pi * t)
        dy = -arc_y * math.sin(math.pi * t) + 18.0 * math.sin(math.tau * t)

        px = int(round(self._origin.x() + dx - self.width() / 2))
        py = int(round(self._origin.y() + dy - self.height() / 2))
        px = max(self._bounds.left(), min(self._bounds.right() - self.width(), px))
        py = max(self._bounds.top(), min(self._bounds.bottom() - self.height(), py))
        self.move(px, py)

    def _on_tick(self) -> None:
        self._elapsed += self.TICK_MS / 1000.0
        if self._elapsed >= self.DURATION_SEC:
            self.cancel()
            return
        progress = self._elapsed / self.DURATION_SEC
        self._frame_idx = int(self._elapsed * self._fps) % len(self._frames)
        self._move_for_progress(progress)
        self.update()

    def paintEvent(self, _event) -> None:
        if not self._frames:
            return
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._frames[self._frame_idx])
        painter.end()
