"""Offline local clipboard history store and Qt clipboard monitor."""

from __future__ import annotations

import json
import logging
import os
import tempfile
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QGuiApplication

from baby_batman.platform.paths import get_clipboard_history_path

logger = logging.getLogger(__name__)

HISTORY_SCHEMA_VERSION = 1
MAX_ENTRY_CHARS = 50_000
POLL_INTERVAL_MS = 750


@dataclass
class ClipboardEntry:
    id: str
    text: str
    timestamp: float
    pinned: bool = False

    def kind_label(self) -> str:
        stripped = self.text.strip()
        if stripped.startswith(("http://", "https://", "www.")):
            return "URL"
        if "\n" in stripped or any(tok in stripped for tok in ("def ", "class ", "function ", "=>", "{", "import ", "SELECT ")):
            return "CODE"
        return "TEXT"

    def preview_text(self, max_chars: int = 120) -> str:
        collapsed = " ".join(self.text.split())
        if len(collapsed) <= max_chars:
            return collapsed
        return collapsed[: max_chars - 1].rstrip() + "…"

    def relative_time(self, now: Optional[float] = None) -> str:
        cur = time.time() if now is None else now
        delta = max(0, int(cur - self.timestamp))
        if delta < 10:
            return "just now"
        if delta < 60:
            return f"{delta}s ago"
        if delta < 3600:
            return f"{delta // 60}m ago"
        if delta < 86400:
            return f"{delta // 3600}h ago"
        return f"{delta // 86400}d ago"


class ClipboardHistoryStore:
    """Atomic JSON persistence for clipboard entries with resilient recovery."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path or get_clipboard_history_path()

    def load(self) -> List[ClipboardEntry]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            items = raw.get("items", []) if isinstance(raw, dict) else []
            entries: List[ClipboardEntry] = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                text = item.get("text")
                if not isinstance(text, str) or not text.strip():
                    continue
                entries.append(
                    ClipboardEntry(
                        id=str(item.get("id") or uuid.uuid4().hex[:12]),
                        text=text[:MAX_ENTRY_CHARS],
                        timestamp=float(item.get("timestamp", time.time())),
                        pinned=bool(item.get("pinned", False)),
                    )
                )
            return entries
        except Exception as exc:
            logger.warning("Corrupt clipboard history at %s (%s); starting fresh.", self.path, exc)
            try:
                os.replace(self.path, self.path.with_suffix(self.path.suffix + ".corrupt"))
            except OSError:
                pass
            return []

    def save(self, entries: List[ClipboardEntry]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(
            {
                "schema_version": HISTORY_SCHEMA_VERSION,
                "items": [asdict(e) for e in entries],
            },
            indent=2,
        ) + "\n"
        fd, tmp_name = tempfile.mkstemp(
            prefix=".clipboard-",
            suffix=".tmp",
            dir=str(self.path.parent),
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, self.path)
        except Exception:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise


class ClipboardManager(QObject):
    """Tracks copied text locally, deduplicates, supports pinning, and restores items."""

    history_changed = Signal()
    item_captured = Signal(str)

    def __init__(
        self,
        path: Optional[Path] = None,
        enabled: bool = True,
        max_items: int = 25,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self.store = ClipboardHistoryStore(path=path)
        self._enabled = bool(enabled)
        self._max_items = max(5, min(100, int(max_items)))
        self._entries: List[ClipboardEntry] = self.store.load()
        self._sort_and_trim()

        self._last_seen_text: Optional[str] = None
        self._ignore_next_text: Optional[str] = None

        self._clipboard = QGuiApplication.clipboard()
        if self._clipboard is not None:
            self._clipboard.dataChanged.connect(self._on_clipboard_changed)
            initial_text = self._clipboard.text() or ""
            if initial_text.strip():
                self._last_seen_text = initial_text
                if self._enabled and not self._entries:
                    self.record_text(initial_text, emit_captured=False)

        # Lightweight background poll so macOS copies made while app is inactive are caught reliably
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(POLL_INTERVAL_MS)
        self._poll_timer.timeout.connect(self._poll_clipboard)
        if self._enabled:
            self._poll_timer.start()

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def max_items(self) -> int:
        return self._max_items

    def entries(self, query: str = "") -> List[ClipboardEntry]:
        q = query.strip().lower()
        if not q:
            return list(self._entries)
        return [e for e in self._entries if q in e.text.lower()]

    def count(self) -> int:
        return len(self._entries)

    def configure(self, enabled: bool, max_items: int) -> None:
        self._enabled = bool(enabled)
        self._max_items = max(5, min(100, int(max_items)))
        self._sort_and_trim()
        self._persist()
        if self._enabled:
            if not self._poll_timer.isActive():
                self._poll_timer.start()
        else:
            self._poll_timer.stop()
        self.history_changed.emit()

    def stop(self) -> None:
        self._poll_timer.stop()

    def record_text(self, text: str, emit_captured: bool = True) -> Optional[ClipboardEntry]:
        if not self._enabled or not isinstance(text, str):
            return None
        if not text.strip():
            return None
        clipped = text[:MAX_ENTRY_CHARS]
        if clipped == self._ignore_next_text:
            self._ignore_next_text = None
            self._last_seen_text = clipped
            return None

        self._last_seen_text = clipped
        now = time.time()

        # Deduplicate: preserve pin status and bump to top of its section
        existing_pinned = False
        existing_id: Optional[str] = None
        for idx, entry in enumerate(self._entries):
            if entry.text == clipped:
                existing_pinned = entry.pinned
                existing_id = entry.id
                self._entries.pop(idx)
                break

        new_entry = ClipboardEntry(
            id=existing_id or uuid.uuid4().hex[:12],
            text=clipped,
            timestamp=now,
            pinned=existing_pinned,
        )
        self._entries.insert(0, new_entry)
        self._sort_and_trim()
        self._persist()
        self.history_changed.emit()
        if emit_captured:
            self.item_captured.emit(clipped)
        return new_entry

    def copy_entry(self, entry_id: str) -> Optional[ClipboardEntry]:
        for entry in self._entries:
            if entry.id == entry_id:
                self._ignore_next_text = entry.text
                self._last_seen_text = entry.text
                if self._clipboard is not None:
                    self._clipboard.setText(entry.text)
                entry.timestamp = time.time()
                self._sort_and_trim()
                self._persist()
                self.history_changed.emit()
                return entry
        return None

    def toggle_pin(self, entry_id: str) -> bool:
        for entry in self._entries:
            if entry.id == entry_id:
                entry.pinned = not entry.pinned
                self._sort_and_trim()
                self._persist()
                self.history_changed.emit()
                return entry.pinned
        return False

    def delete_entry(self, entry_id: str) -> bool:
        before = len(self._entries)
        self._entries = [e for e in self._entries if e.id != entry_id]
        if len(self._entries) != before:
            self._persist()
            self.history_changed.emit()
            return True
        return False

    def clear_unpinned(self) -> None:
        self._entries = [e for e in self._entries if e.pinned]
        self._persist()
        self.history_changed.emit()

    def clear_all(self) -> None:
        self._entries.clear()
        self._persist()
        self.history_changed.emit()

    def _sort_and_trim(self) -> None:
        # Pinned items stay on top (newest first), followed by unpinned (newest first)
        pinned = sorted((e for e in self._entries if e.pinned), key=lambda e: e.timestamp, reverse=True)
        unpinned = sorted((e for e in self._entries if not e.pinned), key=lambda e: e.timestamp, reverse=True)
        combined = pinned + unpinned
        if len(combined) > self._max_items:
            combined = combined[: self._max_items]
        self._entries = combined

    def _persist(self) -> None:
        try:
            self.store.save(self._entries)
        except OSError as exc:
            logger.warning("Failed to save clipboard history: %s", exc)

    def _on_clipboard_changed(self) -> None:
        self._check_system_clipboard()

    def _poll_clipboard(self) -> None:
        self._check_system_clipboard()

    def _check_system_clipboard(self) -> None:
        if not self._enabled or self._clipboard is None:
            return
        text = self._clipboard.text() or ""
        if not text.strip() or text == self._last_seen_text:
            return
        self.record_text(text, emit_captured=True)
