"""Settings and appearance customization dialog with live animated preview."""

from __future__ import annotations

from typing import Optional, Sequence, Tuple

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from baby_batman.assets.loader import CompiledCharacterSet, SpriteLibrary
from baby_batman.settings.models import (
    MAX_NAME_LENGTH,
    MAX_SCALE_PERCENT,
    MAX_SLEEP_TIMEOUT_SEC,
    MIN_SCALE_PERCENT,
    MIN_SLEEP_TIMEOUT_SEC,
    PetSettings,
)

PALETTE_LABELS: Sequence[Tuple[str, str]] = (
    ("classic", "Classic Black & Gray"),
    ("blue_gray", "Retro Blue & Gray"),
    ("stealth", "Stealth All-Black"),
)

CAPE_VARIANT_LABELS: Sequence[Tuple[str, str]] = (
    ("classic", "Classic Scalloped"),
    ("long", "Long Heroic"),
    ("short", "Short Chibi"),
)

CAPE_COLOR_LABELS: Sequence[Tuple[str, str]] = (
    ("midnight", "Midnight Black"),
    ("royal_blue", "Royal Blue"),
    ("crimson", "Crimson"),
    ("charcoal", "Charcoal Gray"),
)

ACCESSORY_LABELS: Sequence[Tuple[str, str]] = (
    ("utility_belt", "Yellow Utility Belt"),
    ("teddy_bear", "Bat-Teddy Bear"),
    ("both", "Utility Belt + Teddy Bear"),
    ("none", "None"),
)

PERSONALITY_LABELS: Sequence[Tuple[str, str]] = (
    ("curious", "Curious (balanced explorer)"),
    ("playful", "Playful (energetic hops & flips)"),
    ("protective", "Protective (frequent patrols & Batarangs)"),
    ("lazy", "Lazy (chill & naps sooner)"),
)

PREVIEW_STATES: Sequence[Tuple[str, str]] = (
    ("idle", "Idle"),
    ("walk", "Walk"),
    ("run", "Run"),
    ("jump", "Jump"),
    ("happy", "Happy"),
    ("batarang", "Batarang Toss"),
    ("sleep", "Sleep"),
    ("drag", "Dragged"),
)


class PetPreviewWidget(QWidget):
    """Animated live preview card rendered with the exact same sprite compositor."""

    def __init__(
        self,
        sprites: SpriteLibrary,
        settings: PetSettings,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._sprites = sprites
        self._settings = settings.normalized()
        self._preview_state = "idle"
        self._frame_idx = 0
        self._compiled: CompiledCharacterSet = self._compile(self._settings)

        self.setMinimumSize(210, 210)
        self.setMaximumWidth(230)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._advance_frame)
        self._restart_timer()

    def _compile(self, settings: PetSettings) -> CompiledCharacterSet:
        return self._sprites.build_character_set(
            suit_palette=settings.suit_palette,
            cape_variant=settings.cape_variant,
            cape_color=settings.cape_color,
            accessory=settings.accessory,
            scale_percent=settings.scale_percent,
        )

    def update_preview(self, settings: PetSettings) -> None:
        normalized = settings.normalized()
        if normalized.appearance_key() != self._settings.appearance_key():
            self._compiled = self._compile(normalized)
        self._settings = normalized
        self.update()

    def set_preview_state(self, state_name: str) -> None:
        self._preview_state = state_name
        self._frame_idx = 0
        self._restart_timer()
        self.update()

    def _restart_timer(self) -> None:
        spec = self._compiled.get_spec(self._preview_state)
        interval_ms = max(60, int(1000 / max(1, spec.fps)))
        self._timer.start(interval_ms)

    def _advance_frame(self) -> None:
        spec = self._compiled.get_spec(self._preview_state)
        self._frame_idx = (self._frame_idx + 1) % max(1, spec.frames)
        self.update()

    def stop(self) -> None:
        self._timer.stop()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        # Gotham twilight card backdrop
        rect = self.rect().adjusted(4, 4, -4, -4)
        grad = QLinearGradient(0, rect.top(), 0, rect.bottom())
        grad.setColorAt(0.0, QColor(24, 30, 48))
        grad.setColorAt(1.0, QColor(42, 50, 74))
        painter.setBrush(grad)
        painter.setPen(QPen(QColor(248, 206, 56, 150), 1.5))
        painter.drawRoundedRect(rect, 14, 14)

        # Subtle moon glow
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(248, 214, 96, 36))
        moon_d = min(rect.width(), rect.height()) * 0.56
        painter.drawEllipse(
            int(rect.center().x() - moon_d / 2),
            int(rect.top() + 18),
            int(moon_d),
            int(moon_d),
        )

        # Draw live sprite frame centered inside preview card
        frame = self._compiled.get_frame(self._preview_state, self._frame_idx, facing_right=True)
        px = frame.pixmap
        draw_x = int(rect.center().x() - px.width() / 2)
        draw_y = int(rect.center().y() - px.height() / 2 - 4)
        painter.drawPixmap(draw_x, draw_y, px)

        # Pet name badge along bottom
        painter.setPen(QColor(238, 242, 250))
        painter.drawText(
            rect.adjusted(8, rect.height() - 28, -8, -4),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            f"{self._settings.name} ({self._settings.scale_percent}%)",
        )
        painter.end()


def _populate_combo(combo: QComboBox, entries: Sequence[Tuple[str, str]]) -> None:
    combo.clear()
    for key, label in entries:
        combo.addItem(label, key)


def _select_combo_data(combo: QComboBox, value: str) -> None:
    idx = combo.findData(value)
    if idx >= 0:
        combo.setCurrentIndex(idx)


class SettingsDialog(QDialog):
    """Focusable customization dialog with live preview, Apply, Cancel, and Reset."""

    settings_applied = Signal(object)  # emits PetSettings

    def __init__(
        self,
        sprites: SpriteLibrary,
        initial_settings: PetSettings,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._sprites = sprites
        self._committed = initial_settings.normalized()
        self._loading_controls = False

        self.setWindowTitle("Baby Batman — Settings")
        self.setMinimumWidth(610)

        # Left column: live animated preview + preview pose switcher
        self.preview_widget = PetPreviewWidget(self._sprites, self._committed, self)
        self.preview_state_combo = QComboBox(self)
        _populate_combo(self.preview_state_combo, PREVIEW_STATES)
        self.preview_state_combo.currentIndexChanged.connect(self._on_preview_state_changed)

        left_col = QVBoxLayout()
        left_col.addWidget(self.preview_widget, alignment=Qt.AlignmentFlag.AlignHCenter)
        preview_row = QHBoxLayout()
        preview_row.addWidget(QLabel("Preview Pose:", self))
        preview_row.addWidget(self.preview_state_combo)
        left_col.addLayout(preview_row)
        left_col.addStretch(1)

        # Right column: customization controls
        self.name_edit = QLineEdit(self)
        self.name_edit.setMaxLength(MAX_NAME_LENGTH)
        self.name_edit.setPlaceholderText("Batbaby")

        self.palette_combo = QComboBox(self)
        _populate_combo(self.palette_combo, PALETTE_LABELS)

        self.cape_variant_combo = QComboBox(self)
        _populate_combo(self.cape_variant_combo, CAPE_VARIANT_LABELS)

        self.cape_color_combo = QComboBox(self)
        _populate_combo(self.cape_color_combo, CAPE_COLOR_LABELS)

        self.accessory_combo = QComboBox(self)
        _populate_combo(self.accessory_combo, ACCESSORY_LABELS)

        self.personality_combo = QComboBox(self)
        _populate_combo(self.personality_combo, PERSONALITY_LABELS)

        # Sliders with crisp numeric value labels
        self.scale_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.scale_slider.setRange(MIN_SCALE_PERCENT, MAX_SCALE_PERCENT)
        self.scale_slider.setSingleStep(5)
        self.scale_label = QLabel(self)
        self.scale_label.setMinimumWidth(44)

        self.speed_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.speed_slider.setRange(50, 200)
        self.speed_slider.setSingleStep(10)
        self.speed_label = QLabel(self)
        self.speed_label.setMinimumWidth(44)

        self.freq_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.freq_slider.setRange(25, 200)
        self.freq_slider.setSingleStep(5)
        self.freq_label = QLabel(self)
        self.freq_label.setMinimumWidth(44)

        self.sleep_spin = QSpinBox(self)
        self.sleep_spin.setRange(MIN_SLEEP_TIMEOUT_SEC, MAX_SLEEP_TIMEOUT_SEC)
        self.sleep_spin.setSuffix(" s")
        self.sleep_spin.setSingleStep(15)

        self.always_on_top_check = QCheckBox("Keep Baby Batman always on top", self)
        self.clipboard_check = QCheckBox("Save clipboard history (Bat-Vault)", self)
        self.muted_check = QCheckBox("Mute sound effects", self)
        self.startup_check = QCheckBox("Launch automatically at startup", self)

        form = QFormLayout()
        form.addRow("Name:", self.name_edit)
        form.addRow("Suit Palette:", self.palette_combo)
        form.addRow("Cape Style:", self.cape_variant_combo)
        form.addRow("Cape Color:", self.cape_color_combo)
        form.addRow("Accessory:", self.accessory_combo)
        form.addRow("Size:", self._slider_row(self.scale_slider, self.scale_label))
        form.addRow("Personality:", self.personality_combo)
        form.addRow("Movement Speed:", self._slider_row(self.speed_slider, self.speed_label))
        form.addRow("Activity Level:", self._slider_row(self.freq_slider, self.freq_label))
        form.addRow("Sleep After Idle:", self.sleep_spin)
        form.addRow("", self.always_on_top_check)
        form.addRow("", self.clipboard_check)
        form.addRow("", self.muted_check)
        form.addRow("", self.startup_check)

        # Action buttons
        self.reset_button = QPushButton("Reset to Defaults", self)
        self.cancel_button = QPushButton("Cancel", self)
        self.apply_button = QPushButton("Apply", self)
        self.apply_button.setDefault(True)

        btn_row = QHBoxLayout()
        btn_row.addWidget(self.reset_button)
        btn_row.addStretch(1)
        btn_row.addWidget(self.cancel_button)
        btn_row.addWidget(self.apply_button)

        body_row = QHBoxLayout()
        body_row.setSpacing(18)
        body_row.addLayout(left_col)
        body_row.addLayout(form, 1)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(14)
        root.addLayout(body_row)
        root.addLayout(btn_row)

        # Wire live preview listeners
        self.name_edit.textChanged.connect(self._on_control_changed)
        self.palette_combo.currentIndexChanged.connect(self._on_control_changed)
        self.cape_variant_combo.currentIndexChanged.connect(self._on_control_changed)
        self.cape_color_combo.currentIndexChanged.connect(self._on_control_changed)
        self.accessory_combo.currentIndexChanged.connect(self._on_control_changed)
        self.personality_combo.currentIndexChanged.connect(self._on_control_changed)
        self.scale_slider.valueChanged.connect(self._on_control_changed)
        self.speed_slider.valueChanged.connect(self._on_control_changed)
        self.freq_slider.valueChanged.connect(self._on_control_changed)
        self.sleep_spin.valueChanged.connect(self._on_control_changed)
        self.always_on_top_check.toggled.connect(self._on_control_changed)
        self.clipboard_check.toggled.connect(self._on_control_changed)
        self.muted_check.toggled.connect(self._on_control_changed)
        self.startup_check.toggled.connect(self._on_control_changed)

        self.reset_button.clicked.connect(self._on_reset_clicked)
        self.cancel_button.clicked.connect(self.reject)
        self.apply_button.clicked.connect(self._on_apply_clicked)

        self.load_settings(self._committed)

    @staticmethod
    def _slider_row(slider: QSlider, label: QLabel) -> QWidget:
        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(slider, 1)
        layout.addWidget(label)
        return container

    def load_settings(self, settings: PetSettings) -> None:
        self._committed = settings.normalized()
        self._apply_to_controls(self._committed)

    def _apply_to_controls(self, settings: PetSettings) -> None:
        self._loading_controls = True
        try:
            self.name_edit.setText(settings.name)
            _select_combo_data(self.palette_combo, settings.suit_palette)
            _select_combo_data(self.cape_variant_combo, settings.cape_variant)
            _select_combo_data(self.cape_color_combo, settings.cape_color)
            _select_combo_data(self.accessory_combo, settings.accessory)
            _select_combo_data(self.personality_combo, settings.personality)
            self.scale_slider.setValue(settings.scale_percent)
            self.speed_slider.setValue(int(round(settings.movement_speed * 100)))
            self.freq_slider.setValue(int(round(settings.activity_frequency * 100)))
            self.sleep_spin.setValue(settings.sleep_timeout_sec)
            self.always_on_top_check.setChecked(settings.always_on_top)
            self.clipboard_check.setChecked(settings.clipboard_enabled)
            self.muted_check.setChecked(settings.muted)
            self.startup_check.setChecked(settings.launch_at_startup)
        finally:
            self._loading_controls = False
        self._update_value_labels()
        self.preview_widget.update_preview(self.current_draft())

    def current_draft(self) -> PetSettings:
        return PetSettings(
            name=self.name_edit.text(),
            suit_palette=str(self.palette_combo.currentData()),
            cape_variant=str(self.cape_variant_combo.currentData()),
            cape_color=str(self.cape_color_combo.currentData()),
            accessory=str(self.accessory_combo.currentData()),
            scale_percent=self.scale_slider.value(),
            personality=str(self.personality_combo.currentData()),
            movement_speed=self.speed_slider.value() / 100.0,
            activity_frequency=self.freq_slider.value() / 100.0,
            sleep_timeout_sec=self.sleep_spin.value(),
            always_on_top=self.always_on_top_check.isChecked(),
            clipboard_enabled=self.clipboard_check.isChecked(),
            clipboard_max_items=self._committed.clipboard_max_items,
            muted=self.muted_check.isChecked(),
            launch_at_startup=self.startup_check.isChecked(),
        ).normalized()

    def _update_value_labels(self) -> None:
        self.scale_label.setText(f"{self.scale_slider.value()}%")
        self.speed_label.setText(f"{self.speed_slider.value() / 100.0:.2f}x")
        self.freq_label.setText(f"{self.freq_slider.value() / 100.0:.2f}x")

    def _on_control_changed(self, *_args) -> None:
        if self._loading_controls:
            return
        self._update_value_labels()
        self.preview_widget.update_preview(self.current_draft())

    def _on_preview_state_changed(self, _index: int) -> None:
        state_name = str(self.preview_state_combo.currentData() or "idle")
        self.preview_widget.set_preview_state(state_name)

    def _on_reset_clicked(self) -> None:
        self._apply_to_controls(PetSettings())

    def _on_apply_clicked(self) -> None:
        draft = self.current_draft()
        self._committed = draft
        self.settings_applied.emit(draft)
        self.accept()

    def closeEvent(self, event) -> None:
        self.preview_widget.stop()
        super().closeEvent(event)
