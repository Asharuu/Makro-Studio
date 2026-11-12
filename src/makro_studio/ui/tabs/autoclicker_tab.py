"""Auto Clicker tab modeled after OP Auto Clicker with modern HIG layout."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from makro_studio.core.models import (
    AutoClickConfig,
    ClickType,
    CursorMode,
    MouseButton,
    RepeatMode,
)


class AutoClickerTab(QWidget):
    """Auto Clicker configuration and execution tab."""

    start_requested = Signal()
    stop_requested = Signal()
    pick_location_requested = Signal()
    config_changed = Signal()

    def __init__(self, initial_config: AutoClickConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._is_running = False
        self._hotkey_label = "F6"

        root = QVBoxLayout(self)
        root.setSpacing(12)
        root.setContentsMargins(8, 8, 8, 8)

        # Interval group
        interval_group = QGroupBox("Interval Klik")
        interval_layout = QGridLayout(interval_group)
        interval_layout.setSpacing(10)

        self.hours_spin = self._make_spin(0, 24, " jam")
        self.mins_spin = self._make_spin(0, 59, " mnt")
        self.secs_spin = self._make_spin(0, 59, " dtk")
        self.ms_spin = self._make_spin(0, 999, " ms")
        self.offset_spin = self._make_spin(0, 10_000, " ms")

        interval_layout.addWidget(QLabel("Jam"), 0, 0)
        interval_layout.addWidget(self.hours_spin, 1, 0)
        interval_layout.addWidget(QLabel("Menit"), 0, 1)
        interval_layout.addWidget(self.mins_spin, 1, 1)
        interval_layout.addWidget(QLabel("Detik"), 0, 2)
        interval_layout.addWidget(self.secs_spin, 1, 2)
        interval_layout.addWidget(QLabel("Milidetik"), 0, 3)
        interval_layout.addWidget(self.ms_spin, 1, 3)
        interval_layout.addWidget(QLabel("Random Offset (±)"), 0, 4)
        interval_layout.addWidget(self.offset_spin, 1, 4)
        root.addWidget(interval_group)

        # Middle row: Click Options + Click Repeat
        mid_row = QHBoxLayout()
        mid_row.setSpacing(12)

        options_group = QGroupBox("Opsi Klik")
        options_form = QFormLayout(options_group)
        options_form.setSpacing(10)

        self.button_combo = QComboBox()
        self.button_combo.addItem("Left", MouseButton.LEFT)
        self.button_combo.addItem("Right", MouseButton.RIGHT)
        self.button_combo.addItem("Middle", MouseButton.MIDDLE)

        self.click_type_combo = QComboBox()
        self.click_type_combo.addItem("Single", ClickType.SINGLE)
        self.click_type_combo.addItem("Double", ClickType.DOUBLE)

        options_form.addRow("Tombol Mouse:", self.button_combo)
        options_form.addRow("Tipe Klik:", self.click_type_combo)
        mid_row.addWidget(options_group, 1)

        repeat_group = QGroupBox("Pengulangan (Repeat)")
        repeat_layout = QVBoxLayout(repeat_group)
        repeat_layout.setSpacing(10)

        self._repeat_btn_group = QButtonGroup(self)
        repeat_count_row = QHBoxLayout()
        self.repeat_count_radio = QRadioButton("Ulang sebanyak:")
        self.repeat_count_spin = self._make_spin(1, 1_000_000, " kali")
        repeat_count_row.addWidget(self.repeat_count_radio)
        repeat_count_row.addWidget(self.repeat_count_spin, 1)

        self.repeat_until_radio = QRadioButton("Ulang terus sampai Stop")
        self._repeat_btn_group.addButton(self.repeat_count_radio)
        self._repeat_btn_group.addButton(self.repeat_until_radio)

        repeat_layout.addLayout(repeat_count_row)
        repeat_layout.addWidget(self.repeat_until_radio)
        repeat_layout.addStretch(1)
        mid_row.addWidget(repeat_group, 1)
        root.addLayout(mid_row)

        # Cursor Position
        cursor_group = QGroupBox("Posisi Kursor Target")
        cursor_layout = QVBoxLayout(cursor_group)
        cursor_layout.setSpacing(10)

        self._cursor_btn_group = QButtonGroup(self)
        self.cursor_current_radio = QRadioButton("Ikuti posisi kursor saat ini (Current location)")

        fixed_row = QHBoxLayout()
        self.cursor_fixed_radio = QRadioButton("Lokasi tetap (Pick location):")
        self.x_spin = self._make_spin(-20_000, 20_000)
        self.x_spin.setPrefix("X: ")
        self.y_spin = self._make_spin(-20_000, 20_000)
        self.y_spin.setPrefix("Y: ")
        self.pick_btn = QPushButton("Pick Location")
        self.pick_btn.clicked.connect(self.pick_location_requested.emit)
        fixed_row.addWidget(self.cursor_fixed_radio)
        fixed_row.addWidget(self.x_spin)
        fixed_row.addWidget(self.y_spin)
        fixed_row.addWidget(self.pick_btn)

        self._cursor_btn_group.addButton(self.cursor_current_radio)
        self._cursor_btn_group.addButton(self.cursor_fixed_radio)

        cursor_layout.addWidget(self.cursor_current_radio)
        cursor_layout.addLayout(fixed_row)
        root.addWidget(cursor_group)

        # Bottom CTA Bar
        action_row = QHBoxLayout()
        action_row.setSpacing(12)

        self.counter_label = QLabel("Total Klik: 0")
        self.counter_label.setObjectName("PageSubtitle")

        self.start_btn = QPushButton("Start (F6)")
        self.start_btn.setObjectName("PrimaryButton")
        self.start_btn.setMinimumHeight(40)
        self.start_btn.setMinimumWidth(160)
        self.start_btn.clicked.connect(self.start_requested.emit)

        self.stop_btn = QPushButton("Stop (F6)")
        self.stop_btn.setObjectName("DangerButton")
        self.stop_btn.setMinimumHeight(40)
        self.stop_btn.setMinimumWidth(140)
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_requested.emit)

        action_row.addWidget(self.counter_label)
        action_row.addStretch(1)
        action_row.addWidget(self.start_btn)
        action_row.addWidget(self.stop_btn)
        root.addLayout(action_row)
        root.addStretch(1)

        self.load_config(initial_config)
        self._connect_change_signals()

    @staticmethod
    def _make_spin(minimum: int, maximum: int, suffix: str = "") -> QSpinBox:
        spin = QSpinBox()
        spin.setRange(minimum, maximum)
        if suffix:
            spin.setSuffix(suffix)
        return spin

    def _connect_change_signals(self) -> None:
        for spin in (
            self.hours_spin,
            self.mins_spin,
            self.secs_spin,
            self.ms_spin,
            self.offset_spin,
            self.repeat_count_spin,
            self.x_spin,
            self.y_spin,
        ):
            spin.valueChanged.connect(lambda _: self.config_changed.emit())

        self.button_combo.currentIndexChanged.connect(lambda _: self.config_changed.emit())
        self.click_type_combo.currentIndexChanged.connect(lambda _: self.config_changed.emit())
        self.repeat_count_radio.toggled.connect(self._sync_enabled_fields)
        self.cursor_fixed_radio.toggled.connect(self._sync_enabled_fields)

    def _sync_enabled_fields(self) -> None:
        self.repeat_count_spin.setEnabled(
            self.repeat_count_radio.isChecked() and not self._is_running
        )
        fixed = self.cursor_fixed_radio.isChecked() and not self._is_running
        self.x_spin.setEnabled(fixed)
        self.y_spin.setEnabled(fixed)
        self.config_changed.emit()

    def load_config(self, cfg: AutoClickConfig) -> None:
        self.hours_spin.setValue(cfg.hours)
        self.mins_spin.setValue(cfg.minutes)
        self.secs_spin.setValue(cfg.seconds)
        self.ms_spin.setValue(cfg.milliseconds)
        self.offset_spin.setValue(cfg.random_offset_ms)

        b_idx = self.button_combo.findData(cfg.button)
        if b_idx >= 0:
            self.button_combo.setCurrentIndex(b_idx)
        c_idx = self.click_type_combo.findData(cfg.click_type)
        if c_idx >= 0:
            self.click_type_combo.setCurrentIndex(c_idx)

        self.repeat_count_spin.setValue(cfg.repeat_count)
        if cfg.repeat_mode == RepeatMode.COUNT:
            self.repeat_count_radio.setChecked(True)
        else:
            self.repeat_until_radio.setChecked(True)

        self.x_spin.setValue(cfg.fixed_x)
        self.y_spin.setValue(cfg.fixed_y)
        if cfg.cursor_mode == CursorMode.FIXED:
            self.cursor_fixed_radio.setChecked(True)
        else:
            self.cursor_current_radio.setChecked(True)
        self._sync_enabled_fields()

    def build_config(self) -> AutoClickConfig:
        return AutoClickConfig(
            hours=int(self.hours_spin.value()),
            minutes=int(self.mins_spin.value()),
            seconds=int(self.secs_spin.value()),
            milliseconds=int(self.ms_spin.value()),
            random_offset_ms=int(self.offset_spin.value()),
            button=self.button_combo.currentData(),
            click_type=self.click_type_combo.currentData(),
            repeat_mode=(
                RepeatMode.COUNT
                if self.repeat_count_radio.isChecked()
                else RepeatMode.UNTIL_STOPPED
            ),
            repeat_count=int(self.repeat_count_spin.value()),
            cursor_mode=(
                CursorMode.FIXED if self.cursor_fixed_radio.isChecked() else CursorMode.CURRENT
            ),
            fixed_x=int(self.x_spin.value()),
            fixed_y=int(self.y_spin.value()),
        )

    def set_picked_coords(self, x: int, y: int) -> None:
        self.cursor_fixed_radio.setChecked(True)
        self.x_spin.setValue(x)
        self.y_spin.setValue(y)

    def set_hotkey_label(self, hotkey_text: str) -> None:
        self._hotkey_label = hotkey_text
        self.start_btn.setText(f"Start ({hotkey_text})")
        self.stop_btn.setText(f"Stop ({hotkey_text})")

    def set_click_count(self, count: int) -> None:
        self.counter_label.setText(f"Total Klik: {count:,}")

    def set_running_state(self, running: bool, busy_other: bool = False) -> None:
        self._is_running = running
        controls_enabled = not running and not busy_other
        for w in (
            self.hours_spin,
            self.mins_spin,
            self.secs_spin,
            self.ms_spin,
            self.offset_spin,
            self.button_combo,
            self.click_type_combo,
            self.repeat_count_radio,
            self.repeat_until_radio,
            self.cursor_current_radio,
            self.cursor_fixed_radio,
            self.pick_btn,
        ):
            w.setEnabled(controls_enabled)

        self.repeat_count_spin.setEnabled(controls_enabled and self.repeat_count_radio.isChecked())
        self.x_spin.setEnabled(controls_enabled and self.cursor_fixed_radio.isChecked())
        self.y_spin.setEnabled(controls_enabled and self.cursor_fixed_radio.isChecked())

        self.start_btn.setEnabled(not running and not busy_other)
        self.stop_btn.setEnabled(running)
