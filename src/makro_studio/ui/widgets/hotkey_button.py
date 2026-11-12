"""Interactive widget to capture a Windows global hotkey combination."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QPushButton

from makro_studio.core.keys import format_hotkey, is_modifier_vk
from makro_studio.core.models import HotkeyBinding


class HotkeyCaptureButton(QPushButton):
    """Click to listen for the next key or modifier+key combination."""

    binding_changed = Signal(object)  # emits HotkeyBinding
    capture_state_changed = Signal(bool)

    def __init__(self, binding: HotkeyBinding, parent=None) -> None:
        super().__init__(parent)
        self._binding = binding
        self._capturing = False
        self.setCheckable(False)
        self.setMinimumWidth(160)
        self._refresh_text()
        self.clicked.connect(self._begin_capture)

    @property
    def binding(self) -> HotkeyBinding:
        return self._binding

    def set_binding(self, binding: HotkeyBinding) -> None:
        self._binding = binding
        self._capturing = False
        self._refresh_text()

    def _refresh_text(self) -> None:
        if self._capturing:
            self.setText("Tekan tombol hotkey... (Esc batal)")
        else:
            self.setText(format_hotkey(self._binding))

    def _begin_capture(self) -> None:
        if self._capturing:
            self._cancel_capture()
            return
        self._capturing = True
        self._refresh_text()
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self.capture_state_changed.emit(True)

    def _cancel_capture(self) -> None:
        if not self._capturing:
            return
        self._capturing = False
        self._refresh_text()
        self.capture_state_changed.emit(False)

    def event(self, e: QEvent) -> bool:
        if self._capturing and e.type() == QEvent.Type.KeyPress:
            self.keyPressEvent(e)  # type: ignore[arg-type]
            return True
        return super().event(e)

    def focusOutEvent(self, event) -> None:
        self._cancel_capture()
        super().focusOutEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not self._capturing:
            super().keyPressEvent(event)
            return

        if event.key() == Qt.Key.Key_Escape and event.modifiers() == Qt.KeyboardModifier.NoModifier:
            self._cancel_capture()
            event.accept()
            return

        vk = int(event.nativeVirtualKey())
        if vk <= 0 or is_modifier_vk(vk):
            event.accept()
            return

        mods: list[str] = []
        qt_mods = event.modifiers()
        if qt_mods & Qt.KeyboardModifier.ControlModifier:
            mods.append("Ctrl")
        if qt_mods & Qt.KeyboardModifier.ShiftModifier:
            mods.append("Shift")
        if qt_mods & Qt.KeyboardModifier.AltModifier:
            mods.append("Alt")
        if qt_mods & Qt.KeyboardModifier.MetaModifier:
            mods.append("Win")

        self._binding = HotkeyBinding(vk_code=vk, modifiers=tuple(mods))
        self._capturing = False
        self._refresh_text()
        self.capture_state_changed.emit(False)
        self.binding_changed.emit(self._binding)
        event.accept()
