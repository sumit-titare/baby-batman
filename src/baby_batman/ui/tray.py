"""Native macOS menu bar and Windows system tray controller."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QPoint, Signal
from PySide6.QtGui import QAction, QIcon, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from baby_batman.behavior.fsm import PetState


class PetTrayController(QObject):
    """Manages tray/menu-bar icon, tooltip, and shared control menu."""

    clipboard_requested = Signal()
    pause_toggled = Signal()
    hide_toggled = Signal()
    wake_requested = Signal()
    settings_requested = Signal()
    quit_requested = Signal()

    def __init__(
        self,
        icons_dir: Path,
        pet_name: str = "Batbaby",
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._icons_dir = icons_dir
        self._pet_name = pet_name
        self._current_state = PetState.LAUNCH.value
        self._clipboard_count = 0

        self.menu = QMenu()
        self.status_action = QAction(f"{pet_name} — Patrol ready", self.menu)
        self.status_action.setEnabled(False)

        self.clipboard_action = QAction("Clipboard Vault...", self.menu)
        self.pause_action = QAction("Pause", self.menu)
        self.hide_action = QAction("Hide", self.menu)
        self.wake_action = QAction("Wake Up", self.menu)
        self.wake_action.setVisible(False)
        self.settings_action = QAction("Settings...", self.menu)
        self.quit_action = QAction("Quit", self.menu)

        self.menu.addAction(self.status_action)
        self.menu.addSeparator()
        self.menu.addAction(self.clipboard_action)
        self.menu.addSeparator()
        self.menu.addAction(self.pause_action)
        self.menu.addAction(self.hide_action)
        self.menu.addAction(self.wake_action)
        self.menu.addAction(self.settings_action)
        self.menu.addSeparator()
        self.menu.addAction(self.quit_action)

        self.clipboard_action.triggered.connect(self.clipboard_requested.emit)
        self.pause_action.triggered.connect(self.pause_toggled.emit)
        self.hide_action.triggered.connect(self.hide_toggled.emit)
        self.wake_action.triggered.connect(self.wake_requested.emit)
        self.settings_action.triggered.connect(self.settings_requested.emit)
        self.quit_action.triggered.connect(self.quit_requested.emit)

        self.tray_icon = QSystemTrayIcon(self._build_tray_icon(), self)
        self.tray_icon.setToolTip(f"{pet_name} (Baby Batman)")
        self.tray_icon.setContextMenu(self.menu)
        self.tray_icon.activated.connect(self._on_activated)

    def _build_tray_icon(self) -> QIcon:
        icon = QIcon()
        if sys.platform == "darwin":
            base = self._icons_dir / "tray_macos_template.png"
            hi = self._icons_dir / "tray_macos_template@2x.png"
            if base.exists():
                icon.addFile(str(base))
            if hi.exists():
                px = QPixmap(str(hi))
                px.setDevicePixelRatio(2.0)
                icon.addPixmap(px)
            icon.setIsMask(True)
        else:
            win_icon = self._icons_dir / "tray_windows.png"
            app_ico = self._icons_dir / "app_icon.ico"
            if win_icon.exists():
                icon.addFile(str(win_icon))
            elif app_ico.exists():
                icon.addFile(str(app_ico))
        return icon

    def show(self) -> None:
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon.show()

    def hide(self) -> None:
        self.tray_icon.hide()

    def popup_at(self, global_pos: QPoint) -> None:
        self.menu.popup(global_pos)

    def update_pet_name(self, name: str) -> None:
        self._pet_name = name
        self.tray_icon.setToolTip(f"{name} (Baby Batman)")
        self._sync_labels()

    def update_state(self, state_name: str) -> None:
        self._current_state = state_name
        self._sync_labels()

    def update_clipboard_count(self, count: int) -> None:
        self._clipboard_count = max(0, int(count))
        self._sync_labels()

    def _sync_labels(self) -> None:
        is_paused = self._current_state == PetState.PAUSED.value
        is_hidden = self._current_state == PetState.HIDDEN.value
        is_sleeping = self._current_state == PetState.SLEEP.value

        pretty_state = self._current_state.replace("_", " ").capitalize()
        self.status_action.setText(f"{self._pet_name} — {pretty_state}")
        if self._clipboard_count > 0:
            self.clipboard_action.setText(f"Clipboard Vault ({self._clipboard_count})...")
        else:
            self.clipboard_action.setText("Clipboard Vault...")
        self.pause_action.setText("Resume" if is_paused else "Pause")
        self.pause_action.setEnabled(not is_hidden)
        self.hide_action.setText("Show" if is_hidden else "Hide")
        self.wake_action.setVisible(is_sleeping)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        # On Windows double-click opens settings quickly; macOS opens menu automatically
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.settings_requested.emit()
