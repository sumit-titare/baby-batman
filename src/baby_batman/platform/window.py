"""OS-specific overlay window flags and transparency helpers."""

from __future__ import annotations

import ctypes
import logging
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

logger = logging.getLogger(__name__)

# AppKit constants (macOS)
_NS_NORMAL_WINDOW_LEVEL = 0
_NS_FLOATING_WINDOW_LEVEL = 3
_NS_STATUS_WINDOW_LEVEL = 25
_NS_STYLE_NONACTIVATING_PANEL = 1 << 7
_NS_COLLECTION_CAN_JOIN_ALL_SPACES = 1 << 0
_NS_COLLECTION_STATIONARY = 1 << 4
_NS_COLLECTION_IGNORES_CYCLE = 1 << 6
_NS_COLLECTION_FULLSCREEN_AUXILIARY = 1 << 8


def build_pet_window_flags(always_on_top: bool = True) -> Qt.WindowType:
    """Return frameless, non-focus-stealing overlay flags safe for macOS and Windows.

    On macOS we use Qt.WindowType.Window paired with native NSWindow configuration
    (hidesOnDeactivate=NO, canHide=NO, CanJoinAllSpaces | FullScreenAuxiliary) so the
    companion never vanishes when clicking outside into another application or Space.
    On Windows we use Qt.WindowType.Tool to keep the pet out of the taskbar.
    """
    base_type = Qt.WindowType.Window if sys.platform == "darwin" else Qt.WindowType.Tool
    flags = (
        base_type
        | Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.WindowDoesNotAcceptFocus
        | Qt.WindowType.NoDropShadowWindowHint
    )
    if always_on_top:
        flags |= Qt.WindowType.WindowStaysOnTopHint
    return flags


def configure_overlay_widget(widget: QWidget, always_on_top: bool = True) -> None:
    """Apply transparent, non-activating attributes and flags to the pet overlay."""
    widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    widget.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
    widget.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
    if sys.platform == "darwin":
        widget.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
    widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    widget.setWindowFlags(build_pet_window_flags(always_on_top=always_on_top))


def configure_clickthrough_fx_widget(widget: QWidget, always_on_top: bool = True) -> None:
    """Configure a transient click-through overlay (e.g., Batarang projectile)."""
    flags = build_pet_window_flags(always_on_top=always_on_top) | Qt.WindowType.WindowTransparentForInput
    widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    widget.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
    widget.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
    widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
    if sys.platform == "darwin":
        widget.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
    widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    widget.setWindowFlags(flags)


def _get_macos_objc_and_window(widget: QWidget):
    if sys.platform != "darwin" or QGuiApplication.platformName() != "cocoa":
        return None, None, None
    ns_view_ptr = int(widget.winId())
    if not ns_view_ptr:
        return None, None, None

    objc = ctypes.cdll.LoadLibrary("/usr/lib/libobjc.A.dylib")
    sel_register = objc.sel_registerName
    sel_register.argtypes = [ctypes.c_char_p]
    sel_register.restype = ctypes.c_void_p

    msg_ptr = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(
        ("objc_msgSend", objc)
    )
    ns_window = msg_ptr(ctypes.c_void_p(ns_view_ptr), sel_register(b"window"))
    if not ns_window:
        return None, None, None
    return objc, sel_register, ctypes.c_void_p(ns_window)


def apply_native_overlay_behavior(widget: QWidget, always_on_top: bool = True) -> None:
    """Apply native macOS NSWindow settings so the pet never vanishes on deactivate.

    Safe no-op on non-macOS platforms or offscreen Qt platform plugins.
    """
    try:
        objc, sel_register, ns_window = _get_macos_objc_and_window(widget)
        if ns_window is None:
            return

        msg_bool = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool)(
            ("objc_msgSend", objc)
        )
        msg_bool_ret_sel = ctypes.CFUNCTYPE(
            ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p
        )(("objc_msgSend", objc))
        msg_ulong_ret = ctypes.CFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p)(
            ("objc_msgSend", objc)
        )
        msg_ulong = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong)(
            ("objc_msgSend", objc)
        )
        msg_long = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long)(
            ("objc_msgSend", objc)
        )
        msg_void = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p)(
            ("objc_msgSend", objc)
        )

        # Prevent AppKit from EVER hiding this window when another app activates
        msg_bool(ns_window, sel_register(b"setHidesOnDeactivate:"), False)
        msg_bool(ns_window, sel_register(b"setCanHide:"), False)
        msg_bool(ns_window, sel_register(b"setHasShadow:"), False)

        # If Qt created an NSPanel, configure it as a non-activating floating panel
        sel_set_floating = sel_register(b"setFloatingPanel:")
        if msg_bool_ret_sel(ns_window, sel_register(b"respondsToSelector:"), sel_set_floating):
            msg_bool(ns_window, sel_set_floating, bool(always_on_top))
            cur_style = msg_ulong_ret(ns_window, sel_register(b"styleMask"))
            msg_ulong(
                ns_window,
                sel_register(b"setStyleMask:"),
                cur_style | _NS_STYLE_NONACTIVATING_PANEL,
            )

        # Stay visible across Spaces and full-screen spaces without entering Cmd+Tab cycle
        behavior = (
            _NS_COLLECTION_CAN_JOIN_ALL_SPACES
            | _NS_COLLECTION_STATIONARY
            | _NS_COLLECTION_IGNORES_CYCLE
            | _NS_COLLECTION_FULLSCREEN_AUXILIARY
        )
        msg_ulong(ns_window, sel_register(b"setCollectionBehavior:"), behavior)

        level = _NS_STATUS_WINDOW_LEVEL if always_on_top else _NS_NORMAL_WINDOW_LEVEL
        msg_long(ns_window, sel_register(b"setLevel:"), level)
        if always_on_top and widget.isVisible():
            msg_void(ns_window, sel_register(b"orderFrontRegardless"))
    except Exception as exc:  # pragma: no cover - defensive macOS runtime guard
        logger.debug("Skipping native macOS NSWindow adjustment: %s", exc)


def keep_overlay_visible_without_focus(widget: QWidget, always_on_top: bool = True) -> None:
    """Re-assert overlay visibility on macOS app deactivation without stealing focus."""
    if not widget.isVisible():
        return
    apply_native_overlay_behavior(widget, always_on_top=always_on_top)
