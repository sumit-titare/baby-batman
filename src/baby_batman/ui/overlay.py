"""Transparent, frameless, non-focus-stealing Baby Batman desktop overlay window."""

from __future__ import annotations

import time
from typing import Optional

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QMouseEvent, QPainter, QScreen
from PySide6.QtWidgets import QApplication, QWidget

from baby_batman.assets.loader import CompiledCharacterSet, CompiledFrame, SpriteLibrary
from baby_batman.audio.sfx import SoundManager
from baby_batman.behavior.fsm import Bounds, PetState, PetStateMachine, TickResult
from baby_batman.platform.window import (
    apply_native_overlay_behavior,
    configure_overlay_widget,
    keep_overlay_visible_without_focus,
)
from baby_batman.settings.models import PetSettings
from baby_batman.ui.batarang import BatarangOverlay


def _qrect_to_bounds(rect: QRect) -> Bounds:
    return Bounds(x=rect.x(), y=rect.y(), width=max(160, rect.width()), height=max(160, rect.height()))


class PetOverlayWindow(QWidget):
    """Desktop companion overlay driving rendering, interaction, and display recovery."""

    state_changed = Signal(str)
    context_menu_requested = Signal(QPoint)
    clipboard_vault_requested = Signal()

    def __init__(
        self,
        settings: PetSettings,
        sprites: SpriteLibrary,
        sound: SoundManager,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._settings = settings.normalized()
        self._sprites = sprites
        self._sound = sound

        self._compiled: CompiledCharacterSet = self._compile_sprites(self._settings)
        self._appearance_key = self._settings.appearance_key()

        self._connected_screen: Optional[QScreen] = None
        initial_screen = QGuiApplication.primaryScreen()
        initial_rect = initial_screen.availableGeometry() if initial_screen else QRect(0, 0, 1280, 720)

        self.fsm = PetStateMachine(
            settings=self._settings,
            bounds=_qrect_to_bounds(initial_rect),
            pet_width=self._compiled.cell_width,
            pet_height=self._compiled.cell_height,
        )

        configure_overlay_widget(self, always_on_top=self._settings.always_on_top)
        self.setFixedSize(self._compiled.cell_width, self._compiled.cell_height)
        self.setToolTip(self._settings.name)
        self.move(int(round(self.fsm.x)), int(round(self.fsm.y)))

        b_frames, b_fps = self._sprites.get_batarang_frames(self._settings.scale_percent)
        self._batarang = BatarangOverlay(
            frames=b_frames,
            fps=b_fps,
            always_on_top=self._settings.always_on_top,
        )

        # Animation playback tracking
        self._anim_elapsed = 0.0
        self._frame_idx = 0
        self._current_frame: CompiledFrame = self._compiled.get_frame(
            self.fsm.state.value, 0, self.fsm.facing_right
        )
        self._apply_current_mask()

        # Pointer interaction state
        self._press_global: Optional[QPoint] = None
        self._drag_offset: QPoint = QPoint(0, 0)
        self._dragging = False

        # Dynamic tick timer (throttles down during IDLE/SLEEP and stops in PAUSED/HIDDEN)
        self._last_tick_mono = time.monotonic()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._on_tick)

        self._connect_display_signals()
        self._connect_app_state_signals()
        self._attach_screen(initial_screen)
        self._sync_timer_interval(self.fsm.recommended_tick_ms())

    def _compile_sprites(self, settings: PetSettings) -> CompiledCharacterSet:
        return self._sprites.build_character_set(
            suit_palette=settings.suit_palette,
            cape_variant=settings.cape_variant,
            cape_color=settings.cape_color,
            accessory=settings.accessory,
            scale_percent=settings.scale_percent,
        )

    def start_launch_sequence(self) -> None:
        self.show()
        apply_native_overlay_behavior(self, always_on_top=self._settings.always_on_top)
        self._sound.play("landing")
        self._last_tick_mono = time.monotonic()
        self._sync_timer_interval(self.fsm.recommended_tick_ms())
        self.state_changed.emit(self.fsm.state.value)

    # --- Settings & Controls ---

    def apply_settings(self, settings: PetSettings) -> None:
        normalized = settings.normalized()
        top_changed = normalized.always_on_top != self._settings.always_on_top
        appearance_changed = normalized.appearance_key() != self._appearance_key
        self._settings = normalized
        self.setToolTip(self._settings.name)
        self._sound.set_muted(self._settings.muted)

        if appearance_changed:
            self._compiled = self._compile_sprites(self._settings)
            self._appearance_key = self._settings.appearance_key()
            self.setFixedSize(self._compiled.cell_width, self._compiled.cell_height)
            b_frames, b_fps = self._sprites.get_batarang_frames(self._settings.scale_percent)
            self._batarang.update_assets(b_frames, b_fps, self._settings.always_on_top)
        elif top_changed:
            b_frames, b_fps = self._sprites.get_batarang_frames(self._settings.scale_percent)
            self._batarang.update_assets(b_frames, b_fps, self._settings.always_on_top)

        self.fsm.apply_settings(
            self._settings,
            pet_width=self._compiled.cell_width,
            pet_height=self._compiled.cell_height,
        )
        self.move(int(round(self.fsm.x)), int(round(self.fsm.y)))

        if top_changed:
            was_visible = self.isVisible()
            configure_overlay_widget(self, always_on_top=self._settings.always_on_top)
            if was_visible and not self.fsm.is_hidden:
                self.show()
                apply_native_overlay_behavior(self, always_on_top=self._settings.always_on_top)

        self._refresh_frame(reset_anim=False)
        self._sync_timer_interval(self.fsm.recommended_tick_ms())

    def pause_pet(self) -> None:
        self._batarang.cancel()
        result = self.fsm.pause()
        self._handle_tick_result(result)

    def resume_pet(self) -> None:
        result = self.fsm.resume()
        self._last_tick_mono = time.monotonic()
        self._handle_tick_result(result)

    def hide_pet(self) -> None:
        self._batarang.cancel()
        result = self.fsm.hide()
        self.hide()
        self._handle_tick_result(result)

    def show_pet(self) -> None:
        self._sync_bounds_from_screen()
        result = self.fsm.show()
        self.move(int(round(self.fsm.x)), int(round(self.fsm.y)))
        self.show()
        apply_native_overlay_behavior(self, always_on_top=self._settings.always_on_top)
        self._last_tick_mono = time.monotonic()
        self._handle_tick_result(result)

    def wake_pet(self) -> None:
        result = self.fsm.wake()
        self._last_tick_mono = time.monotonic()
        self._handle_tick_result(result)

    def shutdown(self) -> None:
        self._timer.stop()
        self._batarang.cancel()
        self._sound.stop_all()
        self.close()

    # --- Display Geometry & High-DPI Recovery ---

    def _connect_display_signals(self) -> None:
        app = QGuiApplication.instance()
        if app is None:
            return
        app.screenAdded.connect(self._on_screens_changed)
        app.screenRemoved.connect(self._on_screens_changed)
        app.primaryScreenChanged.connect(self._on_screens_changed)

    def _connect_app_state_signals(self) -> None:
        app = QGuiApplication.instance()
        if app is None:
            return
        app.applicationStateChanged.connect(self._on_app_state_changed)

    def _on_app_state_changed(self, state: Qt.ApplicationState) -> None:
        if state == Qt.ApplicationState.ApplicationInactive and not self.fsm.is_hidden:
            # Re-assert native macOS floating persistence after clicking outside Baby Batman
            QTimer.singleShot(
                0,
                lambda: keep_overlay_visible_without_focus(
                    self, always_on_top=self._settings.always_on_top
                ),
            )

    def celebrate_copy(self) -> None:
        """Play a cheerful confirmation reaction when the user copies from Bat-Vault."""
        if self.fsm.is_hidden or self.fsm.is_paused:
            return
        result = self.fsm.on_click()
        self._last_tick_mono = time.monotonic()
        self._handle_tick_result(result)

    def active_screen_geometry(self) -> QRect:
        screen = self._active_screen()
        return screen.availableGeometry() if screen else QRect(0, 0, 1280, 720)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        apply_native_overlay_behavior(self, always_on_top=self._settings.always_on_top)

    def _attach_screen(self, screen: Optional[QScreen]) -> None:
        if screen is self._connected_screen:
            return
        if self._connected_screen is not None:
            try:
                self._connected_screen.availableGeometryChanged.disconnect(self._on_screen_geometry_changed)
                self._connected_screen.logicalDotsPerInchChanged.disconnect(self._on_dpi_changed)
            except (RuntimeError, TypeError):
                pass
        self._connected_screen = screen
        if screen is not None:
            screen.availableGeometryChanged.connect(self._on_screen_geometry_changed)
            screen.logicalDotsPerInchChanged.connect(self._on_dpi_changed)

    def _active_screen(self) -> Optional[QScreen]:
        current = self.screen()
        if current is not None and current in QGuiApplication.screens():
            return current
        return QGuiApplication.primaryScreen()

    def _sync_bounds_from_screen(self) -> None:
        screen = self._active_screen()
        self._attach_screen(screen)
        if screen is None:
            return
        rect = screen.availableGeometry()
        self.fsm.update_bounds(
            _qrect_to_bounds(rect),
            pet_width=self._compiled.cell_width,
            pet_height=self._compiled.cell_height,
        )
        self.move(int(round(self.fsm.x)), int(round(self.fsm.y)))

    def _on_screens_changed(self, *_args) -> None:
        self._sync_bounds_from_screen()

    def _on_screen_geometry_changed(self, _rect: QRect) -> None:
        self._sync_bounds_from_screen()

    def _on_dpi_changed(self, _dpi: float) -> None:
        self._sync_bounds_from_screen()
        self.update()

    # --- Tick & Animation Loop ---

    def _sync_timer_interval(self, interval_ms: int) -> None:
        if interval_ms <= 0:
            if self._timer.isActive():
                self._timer.stop()
            return
        if not self._timer.isActive() or self._timer.interval() != interval_ms:
            self._timer.start(interval_ms)

    def _on_tick(self) -> None:
        now = time.monotonic()
        dt = max(0.005, min(0.25, now - self._last_tick_mono))
        self._last_tick_mono = now

        result = self.fsm.tick(dt)
        self._anim_elapsed = 0.0 if result.state_changed else self._anim_elapsed + dt
        self._handle_tick_result(result, advance_anim=not result.state_changed)

    def _handle_tick_result(self, result: TickResult, advance_anim: bool = False) -> None:
        if result.sfx_event:
            self._sound.play(result.sfx_event)

        if result.launch_batarang:
            self._launch_batarang_effect()

        if not self.fsm.is_hidden:
            self.move(int(round(self.fsm.x)), int(round(self.fsm.y)))
            self._refresh_frame(reset_anim=result.state_changed and not advance_anim)

        self._sync_timer_interval(result.recommended_tick_ms)
        if result.state_changed:
            self.state_changed.emit(result.new_state.value)

    def _launch_batarang_effect(self) -> None:
        screen = self._active_screen()
        rect = screen.availableGeometry() if screen else QRect(0, 0, 1280, 720)
        hand_x = int(round(self.fsm.x + (self.width() * 0.72 if self.fsm.facing_right else self.width() * 0.28)))
        hand_y = int(round(self.fsm.y + self.height() * 0.56))
        self._batarang.launch(QPoint(hand_x, hand_y), self.fsm.facing_right, rect)

    def _refresh_frame(self, reset_anim: bool = False) -> None:
        if reset_anim:
            self._anim_elapsed = 0.0
        state_key = self.fsm.state.value
        spec = self._compiled.get_spec(state_key)
        raw_idx = int(self._anim_elapsed * spec.fps)
        if spec.loop:
            idx = raw_idx % spec.frames
        else:
            idx = min(spec.frames - 1, raw_idx)
        self._frame_idx = idx
        new_frame = self._compiled.get_frame(state_key, idx, self.fsm.facing_right)
        if new_frame is not self._current_frame:
            self._current_frame = new_frame
            self._apply_current_mask()
            self.update()

    def _apply_current_mask(self) -> None:
        # Restrict input hit-testing to non-transparent sprite pixels
        if not self._current_frame.hit_region.isEmpty():
            self.setMask(self._current_frame.hit_region)

    # --- Pointer Interaction (Click vs. Drag + Context Menu) ---

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self.context_menu_requested.emit(event.globalPosition().toPoint())
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_global = event.globalPosition().toPoint()
            self._drag_offset = self._press_global - self.frameGeometry().topLeft()
            self._dragging = False
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._press_global is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            super().mouseMoveEvent(event)
            return

        current_global = event.globalPosition().toPoint()
        if not self._dragging:
            dist = (current_global - self._press_global).manhattanLength()
            if dist >= QApplication.startDragDistance():
                self._dragging = True
                self._batarang.cancel()
                result = self.fsm.on_drag_start()
                self._last_tick_mono = time.monotonic()
                self._handle_tick_result(result)

        if self._dragging:
            top_left = current_global - self._drag_offset
            # Track screen if user drags near edges on current display
            self._sync_bounds_from_screen()
            self.fsm.on_drag_move(float(top_left.x()), float(top_left.y()))
            self.move(int(round(self.fsm.x)), int(round(self.fsm.y)))
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self._press_global is None:
            super().mouseReleaseEvent(event)
            return

        was_dragging = self._dragging
        self._press_global = None
        self._dragging = False
        self._last_tick_mono = time.monotonic()

        if was_dragging:
            result = self.fsm.on_drag_end()
        else:
            result = self.fsm.on_click()
        self._handle_tick_result(result)
        event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clipboard_vault_requested.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.drawPixmap(0, 0, self._current_frame.pixmap)
        painter.end()
