"""Application coordinator wiring persistence, sprites, clipboard, overlay, tray, and settings."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QPoint, QRect
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from baby_batman.assets.loader import SpriteLibrary, resolve_assets_root
from baby_batman.audio.sfx import SoundManager
from baby_batman.clipboard.history import ClipboardManager
from baby_batman.platform.startup import set_launch_at_startup
from baby_batman.settings.models import PetSettings
from baby_batman.settings.store import SettingsStore
from baby_batman.ui.clipboard_vault import ClipboardVaultPopup
from baby_batman.ui.overlay import PetOverlayWindow
from baby_batman.ui.settings_dialog import SettingsDialog
from baby_batman.ui.tray import PetTrayController

logger = logging.getLogger(__name__)


class BabyBatmanApp(QObject):
    """Top-level offline desktop companion controller."""

    def __init__(
        self,
        qt_app: QApplication,
        settings_path: Optional[Path] = None,
        assets_root: Optional[Path] = None,
        clipboard_path: Optional[Path] = None,
    ) -> None:
        super().__init__()
        self.qt_app = qt_app
        self.qt_app.setApplicationName("Baby Batman")
        self.qt_app.setOrganizationName("Personal")
        self.qt_app.setQuitOnLastWindowClosed(False)

        self.assets_root = assets_root or resolve_assets_root()
        app_icon_path = self.assets_root / "icons" / "app_icon.png"
        if app_icon_path.exists():
            self.qt_app.setWindowIcon(QIcon(str(app_icon_path)))

        self.store = SettingsStore(path=settings_path)
        self.settings: PetSettings = self.store.load()
        self.sprites = SpriteLibrary(assets_root=self.assets_root)
        self.sound = SoundManager(
            sfx_dir=self.assets_root / "sfx",
            muted=self.settings.muted,
            parent=self,
        )
        self.clipboard = ClipboardManager(
            path=clipboard_path,
            enabled=self.settings.clipboard_enabled,
            max_items=self.settings.clipboard_max_items,
            parent=self,
        )

        self.overlay = PetOverlayWindow(
            settings=self.settings,
            sprites=self.sprites,
            sound=self.sound,
        )
        self.clipboard_vault = ClipboardVaultPopup(
            manager=self.clipboard,
            pet_name=self.settings.name,
        )
        self.tray = PetTrayController(
            icons_dir=self.assets_root / "icons",
            pet_name=self.settings.name,
            parent=self,
        )
        self.tray.update_clipboard_count(self.clipboard.count())
        self._settings_dialog: Optional[SettingsDialog] = None

        self._connect_signals()

    def _connect_signals(self) -> None:
        self.overlay.state_changed.connect(self.tray.update_state)
        self.overlay.context_menu_requested.connect(self._on_context_menu)
        self.overlay.clipboard_vault_requested.connect(self.toggle_clipboard_vault)

        self.clipboard.history_changed.connect(self._on_clipboard_history_changed)
        self.clipboard_vault.item_copied.connect(self._on_vault_item_copied)

        self.tray.clipboard_requested.connect(self.open_clipboard_vault)
        self.tray.pause_toggled.connect(self.toggle_pause)
        self.tray.hide_toggled.connect(self.toggle_visibility)
        self.tray.wake_requested.connect(self.overlay.wake_pet)
        self.tray.settings_requested.connect(self.open_settings)
        self.tray.quit_requested.connect(self.quit)

        self.qt_app.aboutToQuit.connect(self._cleanup)

    def start(self) -> None:
        self.tray.show()
        self.overlay.start_launch_sequence()

    def toggle_pause(self) -> None:
        if self.overlay.fsm.is_paused:
            self.overlay.resume_pet()
        else:
            self.overlay.pause_pet()

    def toggle_visibility(self) -> None:
        if self.overlay.fsm.is_hidden:
            self.overlay.show_pet()
        else:
            self.clipboard_vault.hide()
            self.overlay.hide_pet()

    def toggle_clipboard_vault(self) -> None:
        if self.clipboard_vault.isVisible():
            self.clipboard_vault.close_animated()
        else:
            self.open_clipboard_vault()

    def open_clipboard_vault(self) -> None:
        screen_rect = self.overlay.active_screen_geometry()
        if self.overlay.isVisible() and not self.overlay.fsm.is_hidden:
            anchor = self.overlay.frameGeometry()
        else:
            # Anchor neatly near bottom-center when pet is hidden
            anchor = QRect(screen_rect.center().x() - 64, screen_rect.bottom() - 128, 128, 128)
        self.clipboard_vault.open_near(anchor, screen_rect)

    def open_settings(self) -> None:
        if self._settings_dialog is not None and self._settings_dialog.isVisible():
            self._settings_dialog.raise_()
            self._settings_dialog.activateWindow()
            return

        dialog = SettingsDialog(self.sprites, self.settings)
        dialog.settings_applied.connect(self._on_settings_applied)
        dialog.finished.connect(self._on_settings_dialog_closed)
        self._settings_dialog = dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _on_clipboard_history_changed(self) -> None:
        self.tray.update_clipboard_count(self.clipboard.count())

    def _on_vault_item_copied(self, _entry_id: str) -> None:
        self.overlay.celebrate_copy()

    def _on_settings_dialog_closed(self, _result: int) -> None:
        if self._settings_dialog is not None:
            self._settings_dialog.preview_widget.stop()
            self._settings_dialog.deleteLater()
            self._settings_dialog = None

    def _on_settings_applied(self, new_settings: PetSettings) -> None:
        prev_startup = self.settings.launch_at_startup
        saved = self.store.save(new_settings)
        self.settings = saved
        self.overlay.apply_settings(saved)
        self.tray.update_pet_name(saved.name)
        self.clipboard_vault.update_pet_name(saved.name)
        self.clipboard.configure(saved.clipboard_enabled, saved.clipboard_max_items)
        if saved.launch_at_startup != prev_startup:
            set_launch_at_startup(saved.launch_at_startup)

    def _on_context_menu(self, global_pos: QPoint) -> None:
        self.tray.popup_at(global_pos)

    def _cleanup(self) -> None:
        self.clipboard.stop()
        self.clipboard_vault.close()
        if self._settings_dialog is not None:
            self._settings_dialog.close()
        self.overlay.shutdown()
        self.tray.hide()

    def quit(self) -> None:
        self._cleanup()
        self.qt_app.quit()
