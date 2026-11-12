"""Dialog for adding or editing a MacroStep."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from makro_studio.core.keys import (
    get_scan_code,
    is_extended_vk,
    name_to_vk,
    selectable_key_names,
    vk_to_name,
)
from makro_studio.core.models import MacroStep, MouseButton, StepType


class _KeyInputCaptureButton(QPushButton):
    """Captures a single key press inside StepDialog and reports (vk, scan, extended)."""

    def __init__(self, on_captured: Callable[[int, int, bool], None], parent=None) -> None:
        super().__init__("Tangkap Tombol", parent)
        self._on_captured = on_captured
        self._listening = False
        self.clicked.connect(self._toggle)

    def _toggle(self) -> None:
        self._listening = not self._listening
        self.setText("Tekan tombol... (Esc batal)" if self._listening else "Tangkap Tombol")
        if self._listening:
            self.setFocus(Qt.FocusReason.MouseFocusReason)

    def event(self, e: QEvent) -> bool:
        if self._listening and e.type() == QEvent.Type.KeyPress:
            self.keyPressEvent(e)  # type: ignore[arg-type]
            return True
        return super().event(e)

    def focusOutEvent(self, event) -> None:
        if self._listening:
            self._listening = False
            self.setText("Tangkap Tombol")
        super().focusOutEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not self._listening:
            super().keyPressEvent(event)
            return
        if event.key() == Qt.Key.Key_Escape and event.modifiers() == Qt.KeyboardModifier.NoModifier:
            self._listening = False
            self.setText("Tangkap Tombol")
            event.accept()
            return

        vk = int(event.nativeVirtualKey())
        scan = int(event.nativeScanCode()) & 0xFF
        if vk > 0:
            self._listening = False
            self.setText("Tangkap Tombol")
            self._on_captured(vk, scan, is_extended_vk(vk))
        event.accept()


class StepEditorDialog(QDialog):
    """Modal dialog for creating or editing a single MacroStep."""

    _STEP_ITEMS: list[tuple[str, StepType]] = [
        ("Mouse Click", StepType.MOUSE_CLICK),
        ("Mouse Move", StepType.MOUSE_MOVE),
        ("Mouse Down", StepType.MOUSE_DOWN),
        ("Mouse Up", StepType.MOUSE_UP),
        ("Mouse Scroll", StepType.MOUSE_SCROLL),
        ("Key Press (Combo)", StepType.KEY_PRESS),
        ("Key Down", StepType.KEY_DOWN),
        ("Key Up", StepType.KEY_UP),
        ("Wait / Delay", StepType.DELAY),
    ]

    def __init__(
        self,
        step: MacroStep | None = None,
        pick_requester: Callable[[Callable[[tuple[int, int] | None], None]], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Step Makro" if step is not None else "Tambah Step Makro")
        self.setMinimumWidth(440)
        self._pick_requester = pick_requester
        self._custom_vk = step.vk_code if step else 0x41
        self._custom_scan = step.scan_code if step else 0
        self._custom_extended = step.extended if step else False

        root = QVBoxLayout(self)
        root.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.type_combo = QComboBox()
        for label, stype in self._STEP_ITEMS:
            self.type_combo.addItem(label, stype)
        form.addRow("Tipe Aksi:", self.type_combo)

        self.delay_spin = QSpinBox()
        self.delay_spin.setRange(0, 3_600_000)
        self.delay_spin.setSuffix(" ms")
        self.delay_spin.setSingleStep(50)
        form.addRow("Delay Sebelum Aksi:", self.delay_spin)

        # Mouse controls
        self.button_combo = QComboBox()
        self.button_combo.addItem("Left", MouseButton.LEFT)
        self.button_combo.addItem("Right", MouseButton.RIGHT)
        self.button_combo.addItem("Middle", MouseButton.MIDDLE)
        self.button_row_label = QLabel("Tombol Mouse:")
        form.addRow(self.button_row_label, self.button_combo)

        self.click_count_spin = QSpinBox()
        self.click_count_spin.setRange(1, 5)
        self.click_count_label = QLabel("Jumlah Klik:")
        form.addRow(self.click_count_label, self.click_count_spin)

        coord_widget = QWidget()
        coord_layout = QHBoxLayout(coord_widget)
        coord_layout.setContentsMargins(0, 0, 0, 0)
        coord_layout.setSpacing(8)
        self.x_spin = QSpinBox()
        self.x_spin.setRange(-20_000, 20_000)
        self.x_spin.setPrefix("X: ")
        self.y_spin = QSpinBox()
        self.y_spin.setRange(-20_000, 20_000)
        self.y_spin.setPrefix("Y: ")
        coord_layout.addWidget(self.x_spin)
        coord_layout.addWidget(self.y_spin)
        self.pick_btn = QPushButton("Pick")
        self.pick_btn.setVisible(pick_requester is not None)
        self.pick_btn.clicked.connect(self._on_pick_clicked)
        coord_layout.addWidget(self.pick_btn)
        self.coord_widget = coord_widget
        self.coord_label = QLabel("Koordinat:")
        form.addRow(self.coord_label, self.coord_widget)

        self.scroll_spin = QSpinBox()
        self.scroll_spin.setRange(-2400, 2400)
        self.scroll_spin.setSingleStep(120)
        self.scroll_spin.setValue(120)
        self.scroll_label = QLabel("Delta Scroll:")
        form.addRow(self.scroll_label, self.scroll_spin)

        # Keyboard controls
        key_row = QWidget()
        key_layout = QHBoxLayout(key_row)
        key_layout.setContentsMargins(0, 0, 0, 0)
        key_layout.setSpacing(8)
        self.key_combo = QComboBox()
        self.key_combo.addItems(selectable_key_names())
        self.key_combo.currentTextChanged.connect(self._on_key_combo_changed)
        self.capture_key_btn = _KeyInputCaptureButton(self._on_key_captured)
        key_layout.addWidget(self.key_combo, 1)
        key_layout.addWidget(self.capture_key_btn)
        self.key_row = key_row
        self.key_label = QLabel("Tombol Keyboard:")
        form.addRow(self.key_label, self.key_row)

        mod_row = QWidget()
        mod_layout = QHBoxLayout(mod_row)
        mod_layout.setContentsMargins(0, 0, 0, 0)
        mod_layout.setSpacing(12)
        self.mod_checks: dict[str, QCheckBox] = {}
        for mod in ("Ctrl", "Shift", "Alt", "Win"):
            cb = QCheckBox(mod)
            self.mod_checks[mod] = cb
            mod_layout.addWidget(cb)
        mod_layout.addStretch(1)
        self.mod_row = mod_row
        self.mod_label = QLabel("Modifier:")
        form.addRow(self.mod_label, self.mod_row)

        root.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Simpan")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Batal")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        self.type_combo.currentIndexChanged.connect(self._update_visibility)

        if step is not None:
            self._load_step(step)
        else:
            self.delay_spin.setValue(50)
            self.key_combo.setCurrentText("A")
        self._update_visibility()

    def _load_step(self, step: MacroStep) -> None:
        idx = self.type_combo.findData(step.type)
        if idx >= 0:
            self.type_combo.setCurrentIndex(idx)
        self.delay_spin.setValue(step.delay_ms)

        b_idx = self.button_combo.findData(step.button)
        if b_idx >= 0:
            self.button_combo.setCurrentIndex(b_idx)
        self.click_count_spin.setValue(step.click_count)
        self.x_spin.setValue(step.x)
        self.y_spin.setValue(step.y)
        self.scroll_spin.setValue(step.scroll_delta if step.scroll_delta != 0 else 120)

        key_name = step.key_name or (vk_to_name(step.vk_code) if step.vk_code > 0 else "A")
        if self.key_combo.findText(key_name) < 0:
            self.key_combo.addItem(key_name)
        self.key_combo.setCurrentText(key_name)
        self._custom_vk = step.vk_code or name_to_vk(key_name)
        self._custom_scan = step.scan_code
        self._custom_extended = step.extended

        for mod, cb in self.mod_checks.items():
            cb.setChecked(mod in step.modifiers)

    def _on_key_combo_changed(self, text: str) -> None:
        vk = name_to_vk(text)
        if vk > 0:
            self._custom_vk = vk
            self._custom_scan = get_scan_code(vk)
            self._custom_extended = is_extended_vk(vk)

    def _on_key_captured(self, vk: int, scan: int, extended: bool) -> None:
        name = vk_to_name(vk)
        if self.key_combo.findText(name) < 0:
            self.key_combo.addItem(name)
        self.key_combo.blockSignals(True)
        self.key_combo.setCurrentText(name)
        self.key_combo.blockSignals(False)
        self._custom_vk = vk
        self._custom_scan = scan or get_scan_code(vk)
        self._custom_extended = extended

    def _on_pick_clicked(self) -> None:
        if self._pick_requester is None:
            return
        self.hide()
        self._pick_requester(self._on_coord_picked)

    def _on_coord_picked(self, coords: tuple[int, int] | None) -> None:
        if coords is not None:
            self.x_spin.setValue(coords[0])
            self.y_spin.setValue(coords[1])
        self.show()
        self.raise_()
        self.activateWindow()

    def _update_visibility(self) -> None:
        stype: StepType = self.type_combo.currentData()
        has_button = stype in {StepType.MOUSE_CLICK, StepType.MOUSE_DOWN, StepType.MOUSE_UP}
        has_click_count = stype == StepType.MOUSE_CLICK
        has_coords = stype in {
            StepType.MOUSE_CLICK,
            StepType.MOUSE_MOVE,
            StepType.MOUSE_DOWN,
            StepType.MOUSE_UP,
            StepType.MOUSE_SCROLL,
        }
        has_scroll = stype == StepType.MOUSE_SCROLL
        has_key = stype in {StepType.KEY_PRESS, StepType.KEY_DOWN, StepType.KEY_UP}
        has_mods = stype == StepType.KEY_PRESS

        self.button_row_label.setVisible(has_button)
        self.button_combo.setVisible(has_button)
        self.click_count_label.setVisible(has_click_count)
        self.click_count_spin.setVisible(has_click_count)
        self.coord_label.setVisible(has_coords)
        self.coord_widget.setVisible(has_coords)
        self.scroll_label.setVisible(has_scroll)
        self.scroll_spin.setVisible(has_scroll)
        self.key_label.setVisible(has_key)
        self.key_row.setVisible(has_key)
        self.mod_label.setVisible(has_mods)
        self.mod_row.setVisible(has_mods)

    def build_step(self) -> MacroStep:
        """Construct a MacroStep from the dialog inputs."""
        stype: StepType = self.type_combo.currentData()
        delay_ms = int(self.delay_spin.value())

        if stype == StepType.DELAY:
            return MacroStep(type=StepType.DELAY, delay_ms=max(1, delay_ms))

        if stype in {
            StepType.MOUSE_MOVE,
            StepType.MOUSE_DOWN,
            StepType.MOUSE_UP,
            StepType.MOUSE_CLICK,
            StepType.MOUSE_SCROLL,
        }:
            return MacroStep(
                type=stype,
                delay_ms=delay_ms,
                x=int(self.x_spin.value()),
                y=int(self.y_spin.value()),
                button=self.button_combo.currentData(),
                click_count=int(self.click_count_spin.value()),
                scroll_delta=int(self.scroll_spin.value()) if stype == StepType.MOUSE_SCROLL else 0,
            )

        key_name = self.key_combo.currentText()
        vk = self._custom_vk if self._custom_vk > 0 else name_to_vk(key_name)
        scan = self._custom_scan if self._custom_scan > 0 else get_scan_code(vk)
        mods = (
            [m for m, cb in self.mod_checks.items() if cb.isChecked()]
            if stype == StepType.KEY_PRESS
            else []
        )
        return MacroStep(
            type=stype,
            delay_ms=delay_ms,
            vk_code=vk,
            scan_code=scan,
            key_name=vk_to_name(vk) if vk > 0 else key_name,
            extended=self._custom_extended or is_extended_vk(vk),
            modifiers=mods,
        )
