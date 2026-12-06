"""Unit and UI tests for Baby Batman's offline Clipboard Vault."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication

from baby_batman.app import BabyBatmanApp
from baby_batman.clipboard.history import ClipboardHistoryStore, ClipboardManager
from baby_batman.ui.clipboard_vault import ClipboardVaultPopup


def test_clipboard_manager_records_deduplicates_pins_and_persists(qapp, tmp_path: Path) -> None:
    path = tmp_path / "clipboard_history.json"
    mgr = ClipboardManager(path=path, enabled=True, max_items=5)
    mgr.clear_all()

    e1 = mgr.record_text("https://gotham.example/batcomputer")
    e2 = mgr.record_text("def summon_batmobile():\n    return True")
    e3 = mgr.record_text("Buy milk and batarangs")
    assert e1 and e2 and e3
    assert mgr.count() == 3
    assert [e.kind_label() for e in mgr.entries()] == ["TEXT", "CODE", "URL"]

    # Deduplicating moves an existing entry cleanly back to top
    mgr.record_text("https://gotham.example/batcomputer")
    assert mgr.count() == 3
    assert mgr.entries()[0].text == "https://gotham.example/batcomputer"

    # Pinning keeps entry at top and protects it from clear_unpinned
    mgr.toggle_pin(e2.id)
    assert mgr.entries()[0].id == e2.id
    assert mgr.entries()[0].pinned is True

    mgr.clear_unpinned()
    assert mgr.count() == 1
    assert mgr.entries()[0].id == e2.id

    # Reload from disk confirms atomic persistence
    reloaded = ClipboardHistoryStore(path=path).load()
    assert len(reloaded) == 1
    assert reloaded[0].text == e2.text
    assert reloaded[0].pinned is True
    mgr.stop()


def test_clipboard_manager_respects_max_items_and_corrupt_recovery(qapp, tmp_path: Path) -> None:
    path = tmp_path / "clipboard_history.json"
    path.write_text("{{not valid json", encoding="utf-8")

    mgr = ClipboardManager(path=path, enabled=True, max_items=5)
    assert (tmp_path / "clipboard_history.json.corrupt").exists()
    mgr.clear_all()

    for i in range(8):
        mgr.record_text(f"snippet #{i}")

    assert mgr.count() == 5
    assert mgr.entries()[0].text == "snippet #7"
    mgr.stop()


def test_clipboard_vault_popup_opens_filters_and_copies(qtbot, tmp_path: Path) -> None:
    mgr = ClipboardManager(path=tmp_path / "clipboard.json", enabled=True, max_items=10)
    mgr.clear_all()
    mgr.record_text("First Gotham note")
    mgr.record_text("https://wayne.enterprises")

    vault = ClipboardVaultPopup(mgr, pet_name="Batbaby")
    qtbot.addWidget(vault)

    copied_ids: list[str] = []
    vault.item_copied.connect(copied_ids.append)

    vault.open_near(QRect(400, 500, 128, 128), QRect(0, 0, 1280, 720))
    assert vault.isVisible()
    assert len(vault._cards) == 2

    # Search narrows visible cards immediately
    vault.search_input.setText("wayne")
    assert len(vault._cards) == 1
    assert "wayne.enterprises" in vault._cards[0].entry.text

    # Clicking card copies text to clipboard and emits item_copied
    vault._cards[0].clicked.emit(vault._cards[0].entry.id)
    assert len(copied_ids) == 1
    assert QApplication.clipboard().text() == "https://wayne.enterprises"

    vault.close()
    mgr.stop()


def test_app_controller_opens_vault_and_updates_tray_count(qtbot, tmp_path: Path) -> None:
    qt_app = QApplication.instance()
    assert isinstance(qt_app, QApplication)

    controller = BabyBatmanApp(
        qt_app,
        settings_path=tmp_path / "settings.json",
        clipboard_path=tmp_path / "clipboard.json",
    )
    controller.clipboard.clear_all()
    controller.clipboard.record_text("Bat-Signal coordinates")
    assert "1" in controller.tray.clipboard_action.text()

    controller.open_clipboard_vault()
    assert controller.clipboard_vault.isVisible()

    controller._cleanup()
