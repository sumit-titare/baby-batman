"""Qt widget & controller integration tests using pytest-qt."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication

from baby_batman.app import BabyBatmanApp
from baby_batman.assets.loader import SpriteLibrary
from baby_batman.audio.sfx import SoundManager
from baby_batman.behavior.fsm import PetState
from baby_batman.settings.models import PetSettings
from baby_batman.ui.overlay import PetOverlayWindow
from baby_batman.ui.settings_dialog import SettingsDialog


def test_overlay_flags_prevent_focus_theft(qtbot) -> None:
    import sys

    sprites = SpriteLibrary()
    sound = SoundManager(sprites.assets_root / "sfx", muted=True)
    overlay = PetOverlayWindow(PetSettings(muted=True), sprites, sound)
    qtbot.addWidget(overlay)

    assert overlay.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert bool(overlay.windowFlags() & Qt.WindowType.FramelessWindowHint)
    assert bool(overlay.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus)
    assert bool(overlay.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
    assert overlay.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    if sys.platform == "darwin":
        # macOS Tool windows auto-hide when another app activates
        assert (overlay.windowFlags() & Qt.WindowType.WindowType_Mask) != Qt.WindowType.Tool
        assert overlay.testAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
    overlay.shutdown()


def test_overlay_click_triggers_happy_or_surprised(qtbot) -> None:
    sprites = SpriteLibrary()
    sound = SoundManager(sprites.assets_root / "sfx", muted=True)
    overlay = PetOverlayWindow(PetSettings(muted=True), sprites, sound)
    qtbot.addWidget(overlay)
    overlay.show()
    overlay.fsm._transition(PetState.IDLE)

    center = QPoint(overlay.width() // 2, overlay.height() // 2)
    qtbot.mouseClick(overlay, Qt.MouseButton.LeftButton, pos=center)

    assert overlay.fsm.state in (PetState.HAPPY, PetState.SURPRISED)
    overlay.shutdown()


def test_settings_dialog_live_preview_apply_and_reset(qtbot) -> None:
    sprites = SpriteLibrary()
    initial = PetSettings(name="Batbaby", suit_palette="classic", scale_percent=100)
    dialog = SettingsDialog(sprites, initial)
    qtbot.addWidget(dialog)

    received: list[PetSettings] = []
    dialog.settings_applied.connect(received.append)

    dialog.name_edit.setText("Tiny Knight")
    dialog.scale_slider.setValue(120)
    dialog.muted_check.setChecked(True)
    dialog.palette_combo.setCurrentIndex(dialog.palette_combo.findData("stealth"))

    draft = dialog.current_draft()
    assert draft.name == "Tiny Knight"
    assert draft.scale_percent == 120
    assert draft.suit_palette == "stealth"
    assert draft.muted is True

    # Reset restores defaults immediately
    dialog.reset_button.click()
    assert dialog.current_draft() == PetSettings()

    # Apply emits normalized settings
    dialog.name_edit.setText("Shadow Tot")
    dialog.apply_button.click()
    assert len(received) == 1
    assert received[0].name == "Shadow Tot"
    dialog.preview_widget.stop()


def test_app_controller_tray_pause_hide_and_persist(qtbot, tmp_path: Path) -> None:
    qt_app = QApplication.instance()
    assert isinstance(qt_app, QApplication)

    controller = BabyBatmanApp(
        qt_app,
        settings_path=tmp_path / "settings.json",
        clipboard_path=tmp_path / "clipboard.json",
    )
    controller.overlay.fsm._transition(PetState.IDLE)

    controller.toggle_pause()
    assert controller.overlay.fsm.is_paused
    assert controller.tray.pause_action.text() == "Resume"

    controller.toggle_pause()
    assert not controller.overlay.fsm.is_paused
    assert controller.tray.pause_action.text() == "Pause"

    controller.toggle_visibility()
    assert controller.overlay.fsm.is_hidden
    assert controller.tray.hide_action.text() == "Show"

    controller.toggle_visibility()
    assert not controller.overlay.fsm.is_hidden
    assert controller.tray.hide_action.text() == "Hide"

    # Applying settings persists cleanly
    controller._on_settings_applied(PetSettings(name="Batty", scale_percent=85, muted=True))
    reloaded = controller.store.load()
    assert reloaded.name == "Batty"
    assert reloaded.scale_percent == 85
    assert reloaded.muted is True

    controller._cleanup()
