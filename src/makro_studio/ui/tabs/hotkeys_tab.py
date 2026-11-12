"""Global Hotkey & Application Preferences tab."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from makro_studio.core.models import AppConfig, HotkeyBinding, HotkeyConfig
from makro_studio.ui.widgets.hotkey_button import HotkeyCaptureButton


class HotkeysTab(QWidget):
    """Configures global hotkeys, window preferences, and mouse-move sampling."""

    hotkeys_changed = Signal(object)  # emits HotkeyConfig
    hotkey_capture_active = Signal(bool)
    always_on_top_toggled = Signal(bool)
    minimize_to_tray_toggled = Signal(bool)
    sampling_changed = Signal(int, int)

    def __init__(self, config: AppConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setSpacing(12)
        root.setContentsMargins(8, 8, 8, 8)

        hk_group = QGroupBox("Pengaturan Global Hotkey")
        hk_vbox = QVBoxLayout(hk_group)
        hk_vbox.setSpacing(10)

        hk_hint = QLabel(
            "Klik tombol di bawah lalu tekan tombol/kombinasi baru (contoh: F6, \\, Ctrl+Shift+R). "
            "Hotkey tetap aktif walaupun aplikasi di-minimize."
        )
        hk_hint.setWordWrap(True)
        hk_hint.setObjectName("PageSubtitle")
        hk_vbox.addWidget(hk_hint)

        form = QFormLayout()
        form.setSpacing(10)

        self.ac_btn = HotkeyCaptureButton(config.hotkeys.autoclicker_toggle)
        self.rec_btn = HotkeyCaptureButton(config.hotkeys.record_toggle)
        self.play_btn = HotkeyCaptureButton(config.hotkeys.playback_toggle)
        self.stop_btn = HotkeyCaptureButton(config.hotkeys.emergency_stop)

        for btn in (self.ac_btn, self.rec_btn, self.play_btn, self.stop_btn):
            btn.binding_changed.connect(lambda _: self._emit_hotkeys())
            btn.capture_state_changed.connect(self.hotkey_capture_active.emit)

        form.addRow("Auto Clicker Start / Stop:", self.ac_btn)
        form.addRow("Macro Record Start / Stop:", self.rec_btn)
        form.addRow("Macro Play / Stop:", self.play_btn)
        form.addRow("Emergency Stop Semua:", self.stop_btn)
        hk_vbox.addLayout(form)

        self.conflict_label = QLabel("")
        self.conflict_label.setStyleSheet("color: #F59E0B; font-weight: 600;")
        self.conflict_label.setVisible(False)
        hk_vbox.addWidget(self.conflict_label)

        reset_row = QHBoxLayout()
        reset_row.addStretch(1)
        self.reset_btn = QPushButton("Reset Hotkey Default (F6–F9)")
        self.reset_btn.clicked.connect(self._on_reset_defaults)
        reset_row.addWidget(self.reset_btn)
        hk_vbox.addLayout(reset_row)
        root.addWidget(hk_group)

        pref_group = QGroupBox("Preferensi Jendela & Perekaman")
        pref_vbox = QVBoxLayout(pref_group)
        pref_vbox.setSpacing(10)

        self.aot_cb = QCheckBox("Always on Top (selalu tampil di atas jendela lain)")
        self.aot_cb.setChecked(config.always_on_top)
        self.aot_cb.toggled.connect(self.always_on_top_toggled.emit)

        self.tray_cb = QCheckBox("Minimize ke System Tray saat tombol tutup (X) ditekan")
        self.tray_cb.setChecked(config.minimize_to_tray)
        self.tray_cb.toggled.connect(self.minimize_to_tray_toggled.emit)

        sampling_row = QHBoxLayout()
        sampling_row.setSpacing(10)
        self.move_interval_spin = QSpinBox()
        self.move_interval_spin.setRange(5, 500)
        self.move_interval_spin.setValue(config.mouse_move_interval_ms)
        self.move_interval_spin.setSuffix(" ms")

        self.move_dist_spin = QSpinBox()
        self.move_dist_spin.setRange(1, 100)
        self.move_dist_spin.setValue(config.mouse_move_min_distance)
        self.move_dist_spin.setSuffix(" px")

        self.move_interval_spin.valueChanged.connect(lambda _: self._emit_sampling())
        self.move_dist_spin.valueChanged.connect(lambda _: self._emit_sampling())

        sampling_row.addWidget(QLabel("Filter Gerakan Mouse — Interval min:"))
        sampling_row.addWidget(self.move_interval_spin)
        sampling_row.addWidget(QLabel("Jarak min:"))
        sampling_row.addWidget(self.move_dist_spin)
        sampling_row.addStretch(1)

        pref_vbox.addWidget(self.aot_cb)
        pref_vbox.addWidget(self.tray_cb)
        pref_vbox.addLayout(sampling_row)
        root.addWidget(pref_group)

        note = QLabel(
            "Tips: Jika target adalah game atau aplikasi yang berjalan sebagai Administrator, "
            "jalankan Makro Studio dengan 'Run as administrator' agar simulasi input "
            "& hotkey diizinkan."
        )
        note.setWordWrap(True)
        note.setObjectName("PageSubtitle")
        root.addWidget(note)
        root.addStretch(1)

        self._check_conflicts()

    def build_hotkey_config(self) -> HotkeyConfig:
        return HotkeyConfig(
            autoclicker_toggle=self.ac_btn.binding,
            record_toggle=self.rec_btn.binding,
            playback_toggle=self.play_btn.binding,
            emergency_stop=self.stop_btn.binding,
        )

    def _emit_hotkeys(self) -> None:
        self._check_conflicts()
        self.hotkeys_changed.emit(self.build_hotkey_config())

    def _emit_sampling(self) -> None:
        self.sampling_changed.emit(
            int(self.move_interval_spin.value()),
            int(self.move_dist_spin.value()),
        )

    def _on_reset_defaults(self) -> None:
        defaults = HotkeyConfig()
        self.ac_btn.set_binding(defaults.autoclicker_toggle)
        self.rec_btn.set_binding(defaults.record_toggle)
        self.play_btn.set_binding(defaults.playback_toggle)
        self.stop_btn.set_binding(defaults.emergency_stop)
        self._emit_hotkeys()

    def _check_conflicts(self) -> None:
        bindings: list[HotkeyBinding] = [
            self.ac_btn.binding,
            self.rec_btn.binding,
            self.play_btn.binding,
            self.stop_btn.binding,
        ]
        seen: set[tuple[int, tuple[str, ...]]] = set()
        duplicate = False
        for b in bindings:
            key = (b.vk_code, b.canonical_modifiers())
            if key in seen:
                duplicate = True
                break
            seen.add(key)
        self.conflict_label.setText(
            "Peringatan: Ada dua aksi yang memakai hotkey sama; ubah salah satu agar tidak bentrok."
        )
        self.conflict_label.setVisible(duplicate)
