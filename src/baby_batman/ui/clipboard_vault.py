"""Animated Gotham Bat-Vault clipboard history popup."""

from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
    QRect,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QKeyEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from baby_batman.clipboard.history import ClipboardEntry, ClipboardManager

VAULT_WIDTH = 360
VAULT_HEIGHT = 430

_VAULT_STYLESHEET = """
QLineEdit#vaultSearch {
    background-color: rgba(24, 31, 48, 220);
    color: #edf2ff;
    border: 1px solid rgba(240, 196, 56, 90);
    border-radius: 8px;
    padding: 6px 10px;
    font-size: 12px;
    selection-background-color: #f0c438;
    selection-color: #101522;
}
QLineEdit#vaultSearch:focus {
    border: 1px solid #f0c438;
}
QScrollArea#vaultScroll {
    background: transparent;
    border: none;
}
QScrollArea#vaultScroll > QWidget > QWidget {
    background: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 2px 0px 2px 0px;
}
QScrollBar::handle:vertical {
    background: rgba(240, 196, 56, 110);
    border-radius: 3px;
    min-height: 24px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QPushButton#vaultHeaderBtn {
    background-color: rgba(255, 255, 255, 16);
    color: #d6e0f5;
    border: 1px solid rgba(255, 255, 255, 28);
    border-radius: 6px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 600;
}
QPushButton#vaultHeaderBtn:hover {
    background-color: rgba(240, 196, 56, 48);
    border-color: #f0c438;
    color: #fff6d1;
}
QFrame#clipCard {
    background-color: rgba(26, 33, 52, 215);
    border: 1px solid rgba(118, 138, 182, 55);
    border-left: 3px solid rgba(240, 196, 56, 130);
    border-radius: 9px;
}
QFrame#clipCard:hover {
    background-color: rgba(36, 46, 72, 235);
    border: 1px solid rgba(240, 196, 56, 180);
    border-left: 3px solid #f0c438;
}
QFrame#clipCard[copied="true"] {
    background-color: rgba(240, 196, 56, 55);
    border: 1px solid #f0c438;
    border-left: 3px solid #ffe47a;
}
QPushButton#cardIconBtn {
    background: transparent;
    color: #9aa8c7;
    border: none;
    border-radius: 5px;
    padding: 2px 5px;
    font-size: 12px;
}
QPushButton#cardIconBtn:hover {
    background-color: rgba(255, 255, 255, 24);
    color: #f0c438;
}
"""


class ClipboardItemCard(QFrame):
    """Interactive card for a single copied clipboard entry."""

    clicked = Signal(str)
    pin_clicked = Signal(str)
    delete_clicked = Signal(str)

    def __init__(self, entry: ClipboardEntry, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.entry = entry
        self.setObjectName("clipCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(entry.text[:1200])

        kind = entry.kind_label()
        kind_colors = {
            "URL": ("rgba(72, 168, 255, 55)", "#82c6ff"),
            "CODE": ("rgba(156, 118, 255, 55)", "#c7a8ff"),
            "TEXT": ("rgba(240, 196, 56, 42)", "#f6d76c"),
        }
        bg_col, fg_col = kind_colors.get(kind, kind_colors["TEXT"])

        self.kind_badge = QLabel(kind, self)
        self.kind_badge.setStyleSheet(
            f"background:{bg_col}; color:{fg_col}; border-radius:4px; "
            f"padding:1px 5px; font-size:9px; font-weight:700;"
        )

        time_text = f"★ Pinned · {entry.relative_time()}" if entry.pinned else entry.relative_time()
        self.meta_label = QLabel(time_text, self)
        self.meta_label.setStyleSheet("color:#8b99b8; font-size:10px; background:transparent;")

        self.status_badge = QLabel("COPIED!", self)
        self.status_badge.setStyleSheet(
            "background:#f0c438; color:#101522; border-radius:4px; "
            "padding:1px 6px; font-size:9px; font-weight:800;"
        )
        self.status_badge.setVisible(False)

        self.pin_btn = QPushButton("★" if entry.pinned else "☆", self)
        self.pin_btn.setObjectName("cardIconBtn")
        self.pin_btn.setToolTip("Unpin item" if entry.pinned else "Pin item")
        self.pin_btn.clicked.connect(lambda: self.pin_clicked.emit(self.entry.id))

        self.delete_btn = QPushButton("×", self)
        self.delete_btn.setObjectName("cardIconBtn")
        self.delete_btn.setToolTip("Remove from Bat-Vault")
        self.delete_btn.clicked.connect(lambda: self.delete_clicked.emit(self.entry.id))

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(6)
        top_row.addWidget(self.kind_badge)
        top_row.addWidget(self.meta_label)
        top_row.addStretch(1)
        top_row.addWidget(self.status_badge)
        top_row.addWidget(self.pin_btn)
        top_row.addWidget(self.delete_btn)

        self.preview_label = QLabel(entry.preview_text(135), self)
        self.preview_label.setWordWrap(True)
        self.preview_label.setMaximumHeight(40)
        self.preview_label.setStyleSheet(
            "color:#eef3ff; font-size:12px; background:transparent; padding-top:2px;"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 7, 8, 8)
        layout.setSpacing(4)
        layout.addLayout(top_row)
        layout.addWidget(self.preview_label)

    def flash_copied(self) -> None:
        self.setProperty("copied", True)
        self.status_badge.setVisible(True)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.entry.id)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class ClipboardVaultPopup(QWidget):
    """Animated dark-knight HUD popup showing Baby Batman's saved clipboard history."""

    item_copied = Signal(str)

    def __init__(
        self,
        manager: ClipboardManager,
        pet_name: str = "Batbaby",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._manager = manager
        self._pet_name = pet_name
        self._cards: List[ClipboardItemCard] = []
        self._open_anim: Optional[QParallelAnimationGroup] = None
        self._close_anim: Optional[QParallelAnimationGroup] = None
        self._card_anims: List[QPropertyAnimation] = []
        self._closing = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Window
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(VAULT_WIDTH, VAULT_HEIGHT)
        self.setStyleSheet(_VAULT_STYLESHEET)

        # Header bar
        self.title_label = QLabel("BAT VAULT", self)
        self.title_label.setStyleSheet(
            "color:#f0c438; font-size:12px; font-weight:800; letter-spacing:0.6px; background:transparent;"
        )
        self.count_label = QLabel("0", self)
        self.count_label.setStyleSheet(
            "background:rgba(240,196,56,42); color:#ffe48a; border-radius:8px; "
            "padding:1px 7px; font-size:10px; font-weight:700;"
        )

        self.clear_btn = QPushButton("Clear", self)
        self.clear_btn.setObjectName("vaultHeaderBtn")
        self.clear_btn.setToolTip("Clear unpinned clipboard entries")
        self.clear_btn.clicked.connect(self._manager.clear_unpinned)

        self.close_btn = QPushButton("×", self)
        self.close_btn.setObjectName("vaultHeaderBtn")
        self.close_btn.setToolTip("Close Bat-Vault (Esc)")
        self.close_btn.clicked.connect(self.close_animated)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(6)
        header.addWidget(self.title_label)
        header.addWidget(self.count_label)
        header.addStretch(1)
        header.addWidget(self.clear_btn)
        header.addWidget(self.close_btn)

        # Search bar
        self.search_input = QLineEdit(self)
        self.search_input.setObjectName("vaultSearch")
        self.search_input.setPlaceholderText("Search copied items…")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._on_search_changed)
        self.search_input.returnPressed.connect(self._copy_first_visible)

        # Scrollable cards area
        self.scroll_area = QScrollArea(self)
        self.scroll_area.setObjectName("vaultScroll")
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.list_container = QWidget(self.scroll_area)
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(2, 2, 4, 4)
        self.list_layout.setSpacing(7)
        self.list_layout.addStretch(1)
        self.scroll_area.setWidget(self.list_container)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 12)
        root.setSpacing(9)
        root.addLayout(header)
        root.addWidget(self.search_input)
        root.addWidget(self.scroll_area, 1)

        self._manager.history_changed.connect(self._on_history_changed)
        self.rebuild_list(animate_cards=False)

    def update_pet_name(self, name: str) -> None:
        self._pet_name = name

    def open_near(self, anchor_rect: QRect, screen_rect: QRect) -> None:
        """Open the Bat-Vault with a spring slide-up + fade-in animation near Baby Batman."""
        self._closing = False
        if self._close_anim is not None:
            self._close_anim.stop()

        self.search_input.clear()
        self.rebuild_list(animate_cards=True)

        # Prefer placing directly above Baby Batman; flip below if near top edge
        margin = 12
        target_x = anchor_rect.center().x() - self.width() // 2
        target_y = anchor_rect.top() - self.height() - margin
        if target_y < screen_rect.top() + 8:
            target_y = anchor_rect.bottom() + margin

        # Clamp strictly within usable screen bounds
        target_x = max(screen_rect.left() + 8, min(screen_rect.right() - self.width() - 8, target_x))
        target_y = max(screen_rect.top() + 8, min(screen_rect.bottom() - self.height() - 8, target_y))
        target_pos = QPoint(target_x, target_y)
        start_pos = QPoint(target_x, min(screen_rect.bottom() - self.height(), target_y + 26))

        self.move(start_pos)
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.activateWindow()
        self.search_input.setFocus()

        group = QParallelAnimationGroup(self)
        pos_anim = QPropertyAnimation(self, b"pos", group)
        pos_anim.setDuration(240)
        pos_anim.setStartValue(start_pos)
        pos_anim.setEndValue(target_pos)
        pos_anim.setEasingCurve(QEasingCurve.Type.OutBack)

        op_anim = QPropertyAnimation(self, b"windowOpacity", group)
        op_anim.setDuration(190)
        op_anim.setStartValue(0.0)
        op_anim.setEndValue(1.0)
        op_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        group.addAnimation(pos_anim)
        group.addAnimation(op_anim)
        self._open_anim = group
        group.start()

    def close_animated(self) -> None:
        if not self.isVisible() or self._closing:
            return
        self._closing = True
        if self._open_anim is not None:
            self._open_anim.stop()

        cur_pos = self.pos()
        end_pos = QPoint(cur_pos.x(), cur_pos.y() + 18)

        group = QParallelAnimationGroup(self)
        pos_anim = QPropertyAnimation(self, b"pos", group)
        pos_anim.setDuration(150)
        pos_anim.setStartValue(cur_pos)
        pos_anim.setEndValue(end_pos)
        pos_anim.setEasingCurve(QEasingCurve.Type.InCubic)

        op_anim = QPropertyAnimation(self, b"windowOpacity", group)
        op_anim.setDuration(150)
        op_anim.setStartValue(self.windowOpacity())
        op_anim.setEndValue(0.0)
        op_anim.setEasingCurve(QEasingCurve.Type.InCubic)

        group.addAnimation(pos_anim)
        group.addAnimation(op_anim)
        group.finished.connect(self._finish_close)
        self._close_anim = group
        group.start()

    def _finish_close(self) -> None:
        self._closing = False
        self.hide()
        self.setWindowOpacity(1.0)

    def rebuild_list(self, animate_cards: bool = False) -> None:
        self._card_anims.clear()
        self._cards.clear()

        while self.list_layout.count() > 0:
            item = self.list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

        entries = self._manager.entries(self.search_input.text())
        self.count_label.setText(str(self._manager.count()))
        self.clear_btn.setEnabled(any(not e.pinned for e in self._manager.entries()))

        if not entries:
            msg = (
                "No matching items found."
                if self.search_input.text().strip()
                else "Your Bat-Vault is empty.\nCopy any text (Cmd/Ctrl+C) and Batman will save it here."
            )
            empty = QLabel(msg, self.list_container)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setWordWrap(True)
            empty.setStyleSheet(
                "color:#8696b8; font-size:12px; padding:42px 18px; background:transparent;"
            )
            self.list_layout.addWidget(empty)
            self.list_layout.addStretch(1)
            return

        for idx, entry in enumerate(entries):
            card = ClipboardItemCard(entry, self.list_container)
            card.clicked.connect(self._on_card_clicked)
            card.pin_clicked.connect(self._manager.toggle_pin)
            card.delete_clicked.connect(self._manager.delete_entry)
            self.list_layout.addWidget(card)
            self._cards.append(card)

            if animate_cards and idx < 8:
                effect = QGraphicsOpacityEffect(card)
                effect.setOpacity(0.0)
                card.setGraphicsEffect(effect)
                anim = QPropertyAnimation(effect, b"opacity", self)
                anim.setDuration(190)
                anim.setStartValue(0.0)
                anim.setEndValue(1.0)
                anim.setEasingCurve(QEasingCurve.Type.OutCubic)
                self._card_anims.append(anim)
                QTimer.singleShot(35 + idx * 28, anim.start)

        self.list_layout.addStretch(1)

    def _on_history_changed(self) -> None:
        if self.isVisible():
            self.rebuild_list(animate_cards=False)
        else:
            self.count_label.setText(str(self._manager.count()))

    def _on_search_changed(self, _text: str) -> None:
        self.rebuild_list(animate_cards=False)

    def _on_card_clicked(self, entry_id: str) -> None:
        copied = self._manager.copy_entry(entry_id)
        if copied is None:
            return
        for card in self._cards:
            if card.entry.id == entry_id:
                card.flash_copied()
                break
        self.item_copied.emit(entry_id)
        QTimer.singleShot(160, self.close_animated)

    def _copy_first_visible(self) -> None:
        if self._cards:
            self._on_card_clicked(self._cards[0].entry.id)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close_animated()
            event.accept()
            return
        super().keyPressEvent(event)

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            if self.isVisible() and not self._closing:
                self.close_animated()
        super().changeEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self.rect().adjusted(2, 2, -2, -2)

        path = QPainterPath()
        path.addRoundedRect(rect, 14, 14)

        # Deep Gotham glass backdrop
        painter.fillPath(path, QColor(15, 20, 34, 242))

        # Subtle top header highlight band
        header_rect = QRect(rect.left(), rect.top(), rect.width(), 42)
        painter.save()
        painter.setClipPath(path)
        painter.fillRect(header_rect, QColor(240, 196, 56, 18))
        painter.restore()

        # Gleaming golden Bat-border
        painter.setPen(QPen(QColor(240, 196, 56, 175), 1.5))
        painter.drawPath(path)
        painter.end()
