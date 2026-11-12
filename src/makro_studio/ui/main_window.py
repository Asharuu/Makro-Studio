"""Main application window coordinating engines, global hooks, tray, and tabs."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QAction, QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from makro_studio.core.autoclicker import AutoClickerEngine
from makro_studio.core.keys import format_hotkey
from makro_studio.core.models import AppConfig, HotkeyConfig
from makro_studio.core.player import MacroPlayer
from makro_studio.core.recorder import MacroRecorder
from makro_studio.core.storage import load_config, save_config
from makro_studio.core.win32_hooks import RawHookEvent, Win32HookManager
from makro_studio.core.win32_input import Win32InputSender
from makro_studio.ui.tabs.autoclicker_tab import AutoClickerTab
from makro_studio.ui.tabs.hotkeys_tab import HotkeysTab
from makro_studio.ui.tabs.recorder_tab import RecorderTab


class MainWindow(QMainWindow):
    """Primary desktop window for Makro Studio."""

    _sig_hotkey = Signal(str)
    _sig_coord_picked = Signal(object)
    _sig_ac_tick = Signal(int)
    _sig_ac_finished = Signal()
    _sig_play_progress = Signal(int, int, int)
    _sig_play_finished = Signal(bool)

    def __init__(
        self,
        config_path: Path | None = None,
        macros_dir: Path | None = None,
    ) -> None:
        super().__init__()
        self._config_path = config_path
        self._config: AppConfig = load_config(config_path)
        self._force_quit = False
        self._pending_pick_cb: Callable[[tuple[int, int] | None], None] | None = None
        self._minimized_for_pick = False

        self.setWindowTitle("Makro Studio — Auto Clicker & Macro Recorder")
        self.resize(860, 620)
        self.setMinimumSize(740, 540)

        assets_dir = Path(__file__).resolve().parent.parent / "assets"
        app_icon = self._resolve_app_icon(assets_dir)
        if app_icon is not None:
            self.setWindowIcon(app_icon)

        # Core engines
        self._sender = Win32InputSender()
        self._recorder = MacroRecorder()
        self._player = MacroPlayer(self._sender)
        self._autoclicker = AutoClickerEngine(self._sender)
        self._hooks = Win32HookManager(
            on_hotkey=self._sig_hotkey.emit,
            on_record_event=self._on_hook_record_event,
        )

        # Build UI
        self._build_ui(assets_dir, macros_dir)
        self._setup_tray(app_icon)
        self._connect_signals()

        # Polling timer for live step count while recording
        self._record_timer = QTimer(self)
        self._record_timer.setInterval(120)
        self._record_timer.timeout.connect(self._on_record_poll)

        self._apply_always_on_top(self._config.always_on_top)
        self._sync_hotkey_labels()
        self._restore_last_macro()
        self._sync_all_states()

        try:
            self._hooks.set_hotkeys(self._hotkey_map(self._config.hotkeys))
            self._hooks.start()
        except Exception as exc:
            QMessageBox.warning(
                self,
                "Peringatan Global Hook",
                f"Global hotkey/recorder hook gagal dimulai:\n{exc}",
            )

    @staticmethod
    def _resolve_app_icon(assets_dir: Path) -> QIcon | None:
        if assets_dir.exists():
            for candidate in ("app.ico", "app.png", "playback.png", "record.png", "stop.png"):
                ico_path = assets_dir / candidate
                if ico_path.exists():
                    icon = QIcon(str(ico_path))
                    if not icon.isNull():
                        return icon
        return None

    def _build_ui(self, icons_dir: Path, macros_dir: Path | None = None) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 12, 14, 10)
        root.setSpacing(10)

        # Top header
        header = QHBoxLayout()
        header.setSpacing(12)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_lbl = QLabel("Makro Studio")
        title_lbl.setObjectName("PageTitle")
        subtitle_lbl = QLabel(
            "Auto Clicker, Global Mouse & Keyboard Macro Recorder, dan Step Editor"
        )
        subtitle_lbl.setObjectName("PageSubtitle")
        title_col.addWidget(title_lbl)
        title_col.addWidget(subtitle_lbl)

        self.status_badge = QLabel("IDLE")
        self.status_badge.setObjectName("StatusBadge")
        self.status_badge.setProperty("state", "idle")
        self.status_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)

        header.addLayout(title_col, 1)
        header.addWidget(self.status_badge)
        root.addLayout(header)

        # Tabs
        self.tabs = QTabWidget()
        self.autoclicker_tab = AutoClickerTab(self._config.autoclick)
        self.recorder_tab = RecorderTab(
            record_mouse_move=self._config.record_mouse_move,
            last_macro_dir=self._config.last_macro_dir,
            pick_requester=self._request_dialog_coord_pick,
            icons_dir=icons_dir,
            macros_dir=macros_dir,
            auto_save_after_record=self._config.auto_save_after_record,
        )
        self.hotkeys_tab = HotkeysTab(self._config)

        self.tabs.addTab(self.autoclicker_tab, "Auto Clicker")
        self.tabs.addTab(self.recorder_tab, "Macro Recorder && Editor")
        self.tabs.addTab(self.hotkeys_tab, "Hotkey && Pengaturan")
        root.addWidget(self.tabs, 1)

        self.setCentralWidget(central)
        self.statusBar().showMessage("Siap digunakan.")

    def _setup_tray(self, app_icon: QIcon | None) -> None:
        self._tray: QSystemTrayIcon | None = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(self)
        if app_icon is not None:
            tray.setIcon(app_icon)
        else:
            tray.setIcon(self.style().standardIcon(self.style().StandardPixmap.SP_ComputerIcon))
        tray.setToolTip("Makro Studio")

        menu = QMenu(self)
        open_act = QAction("Buka Makro Studio", self)
        open_act.triggered.connect(self._restore_from_tray)
        stop_act = QAction("Emergency Stop Semua", self)
        stop_act.triggered.connect(self._emergency_stop_all)
        quit_act = QAction("Keluar", self)
        quit_act.triggered.connect(self._quit_application)

        menu.addAction(open_act)
        menu.addAction(stop_act)
        menu.addSeparator()
        menu.addAction(quit_act)
        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()
        self._tray = tray

    def _connect_signals(self) -> None:
        # Cross-thread signals
        self._sig_hotkey.connect(self._on_hotkey_action, Qt.ConnectionType.QueuedConnection)
        self._sig_coord_picked.connect(self._on_coord_picked, Qt.ConnectionType.QueuedConnection)
        self._sig_ac_tick.connect(
            self.autoclicker_tab.set_click_count, Qt.ConnectionType.QueuedConnection
        )
        self._sig_ac_finished.connect(
            self._on_autoclicker_finished, Qt.ConnectionType.QueuedConnection
        )
        self._sig_play_progress.connect(
            self._on_playback_progress, Qt.ConnectionType.QueuedConnection
        )
        self._sig_play_finished.connect(
            self._on_playback_finished, Qt.ConnectionType.QueuedConnection
        )

        # AutoClicker tab
        self.autoclicker_tab.start_requested.connect(self._start_autoclicker)
        self.autoclicker_tab.stop_requested.connect(self._stop_autoclicker)
        self.autoclicker_tab.pick_location_requested.connect(self._pick_autoclicker_location)
        self.autoclicker_tab.config_changed.connect(self._save_current_config)

        # Recorder tab
        self.recorder_tab.record_toggle_requested.connect(self._toggle_recording)
        self.recorder_tab.play_toggle_requested.connect(self._toggle_playback)
        self.recorder_tab.stop_all_requested.connect(self._emergency_stop_all)
        self.recorder_tab.record_mouse_move_toggled.connect(self._on_record_mouse_move_toggled)
        self.recorder_tab.auto_save_toggled.connect(self._on_auto_save_toggled)
        self.recorder_tab.macro_dir_changed.connect(self._on_macro_dir_changed)
        self.recorder_tab.active_macro_changed.connect(self._on_active_macro_changed)
        self.recorder_tab.status_message.connect(self.statusBar().showMessage)

        # Hotkeys & preferences tab
        self.hotkeys_tab.hotkeys_changed.connect(self._on_hotkeys_changed)
        self.hotkeys_tab.hotkey_capture_active.connect(self._on_hotkey_capture_active)
        self.hotkeys_tab.always_on_top_toggled.connect(self._on_always_on_top_toggled)
        self.hotkeys_tab.minimize_to_tray_toggled.connect(self._on_minimize_to_tray_toggled)
        self.hotkeys_tab.sampling_changed.connect(self._on_sampling_changed)

    @staticmethod
    def _hotkey_map(cfg: HotkeyConfig) -> dict:
        return {
            "autoclicker_toggle": cfg.autoclicker_toggle,
            "record_toggle": cfg.record_toggle,
            "playback_toggle": cfg.playback_toggle,
            "emergency_stop": cfg.emergency_stop,
        }

    def _on_hook_record_event(self, event: RawHookEvent) -> None:
        self._recorder.handle_raw_event(event)

    def _on_hotkey_action(self, action_id: str) -> None:
        if action_id == "emergency_stop":
            self._emergency_stop_all()
        elif action_id == "autoclicker_toggle":
            self._toggle_autoclicker()
        elif action_id == "record_toggle":
            self._toggle_recording()
        elif action_id == "playback_toggle":
            self._toggle_playback()

    def _toggle_autoclicker(self) -> None:
        if self._autoclicker.is_running:
            self._stop_autoclicker()
        else:
            self._start_autoclicker()

    def _start_autoclicker(self) -> None:
        if self._recorder.is_recording or self._player.is_playing or self._autoclicker.is_running:
            return
        cfg = self.autoclicker_tab.build_config()
        self._config.autoclick = cfg
        save_config(self._config, self._config_path)
        self.autoclicker_tab.set_click_count(0)
        self._autoclicker.start(
            cfg,
            on_tick=self._sig_ac_tick.emit,
            on_finished=self._sig_ac_finished.emit,
        )
        self._sync_all_states()

    def _stop_autoclicker(self) -> None:
        if self._autoclicker.is_running:
            self._autoclicker.stop()
        self._sync_all_states()

    def _on_autoclicker_finished(self) -> None:
        self._sync_all_states()

    def _toggle_recording(self) -> None:
        if self._recorder.is_recording:
            self._stop_recording()
        else:
            self._start_recording()

    def _start_recording(self) -> None:
        if self._autoclicker.is_running or self._player.is_playing or self._recorder.is_recording:
            return
        self._recorder.start(
            record_mouse_move=self.recorder_tab.record_move_cb.isChecked(),
            move_interval_ms=self._config.mouse_move_interval_ms,
            move_min_distance=self._config.mouse_move_min_distance,
        )
        self._hooks.set_recording_active(True)
        self._record_timer.start()
        self._sync_all_states()

    def _stop_recording(self) -> None:
        if not self._recorder.is_recording:
            return
        self._hooks.set_recording_active(False)
        self._record_timer.stop()
        steps = self._recorder.stop()
        saved_path = self.recorder_tab.set_recorded_steps(
            steps,
            auto_save=self._config.auto_save_after_record,
        )
        self._sync_all_states()
        if saved_path is not None:
            self.statusBar().showMessage(
                f"Rekaman selesai ({len(steps)} step) & otomatis tersimpan ke {saved_path.name}."
            )
        else:
            self.statusBar().showMessage(f"Rekaman selesai: {len(steps)} step berhasil direkam.")

    def _on_record_poll(self) -> None:
        if self._recorder.is_recording:
            count = self._recorder.step_count()
            rec_key = format_hotkey(self._config.hotkeys.record_toggle)
            self.statusBar().showMessage(
                f"Merekam mouse & keyboard... {count} event tercatat (Tekan {rec_key} untuk Stop)"
            )

    def _toggle_playback(self) -> None:
        if self._player.is_playing:
            self._stop_playback()
        else:
            self._start_playback()

    def _start_playback(self) -> None:
        if self._recorder.is_recording or self._autoclicker.is_running or self._player.is_playing:
            return
        steps = self.recorder_tab.steps()
        if not steps:
            self.statusBar().showMessage("Belum ada step makro untuk diputar.")
            return
        options = self.recorder_tab.build_playback_options()
        self._player.start(
            steps=steps,
            options=options,
            on_progress=self._sig_play_progress.emit,
            on_finished=self._sig_play_finished.emit,
        )
        self._sync_all_states()

    def _stop_playback(self) -> None:
        if self._player.is_playing:
            self._player.stop()
        self._sync_all_states()

    def _on_playback_progress(self, loop_idx: int, step_idx: int, total_steps: int) -> None:
        self.recorder_tab.highlight_playing_step(step_idx)
        now = time.perf_counter_ns()
        if now - getattr(self, "_last_play_ui_ns", 0) >= 60_000_000 or step_idx == total_steps - 1:
            self._last_play_ui_ns = now
            self.statusBar().showMessage(
                f"Memutar makro — Loop #{loop_idx} • Step {step_idx + 1}/{total_steps}"
            )

    def _on_playback_finished(self, completed_normally: bool) -> None:
        self._sync_all_states()
        if completed_normally:
            self.statusBar().showMessage("Playback makro selesai.")
        else:
            self.statusBar().showMessage("Playback makro dihentikan (semua tombol dilepas aman).")

    def _emergency_stop_all(self) -> None:
        if self._pending_pick_cb is not None:
            self._hooks.cancel_coordinate_pick()
            self._on_coord_picked(None)
        if self._recorder.is_recording:
            self._stop_recording()
        if self._player.is_playing:
            self._stop_playback()
        if self._autoclicker.is_running:
            self._stop_autoclicker()
        self._sync_all_states()
        self.statusBar().showMessage("Semua proses dihentikan.")

    def _pick_autoclicker_location(self) -> None:
        if self._recorder.is_recording or self._player.is_playing or self._autoclicker.is_running:
            return
        self._minimized_for_pick = True
        self.showMinimized()
        self._begin_pick(self._apply_autoclicker_pick)

    def _request_dialog_coord_pick(
        self, callback: Callable[[tuple[int, int] | None], None]
    ) -> None:
        self._minimized_for_pick = False
        self._begin_pick(callback)

    def _begin_pick(self, callback: Callable[[tuple[int, int] | None], None]) -> None:
        self._pending_pick_cb = callback
        self._set_badge("PICKING", "picking")
        self.statusBar().showMessage(
            "Klik KIRI di mana saja pada layar untuk pilih koordinat "
            "(Klik KANAN / Esc untuk batal)."
        )
        self._hooks.begin_coordinate_pick(self._sig_coord_picked.emit)

    def _on_coord_picked(self, coords: tuple[int, int] | None) -> None:
        cb = self._pending_pick_cb
        self._pending_pick_cb = None
        if self._minimized_for_pick:
            self._minimized_for_pick = False
            self.showNormal()
            self.raise_()
            self.activateWindow()
        self._sync_all_states()
        if cb is not None:
            cb(coords)

    def _apply_autoclicker_pick(self, coords: tuple[int, int] | None) -> None:
        if coords is not None:
            self.autoclicker_tab.set_picked_coords(coords[0], coords[1])
            self._save_current_config()
            self.statusBar().showMessage(f"Koordinat target diatur ke ({coords[0]}, {coords[1]}).")
        else:
            self.statusBar().showMessage("Pemilihan koordinat dibatalkan.")

    def _on_hotkeys_changed(self, hk_cfg: HotkeyConfig) -> None:
        self._config.hotkeys = hk_cfg
        self._hooks.set_hotkeys(self._hotkey_map(hk_cfg))
        self._sync_hotkey_labels()
        save_config(self._config, self._config_path)

    def _on_hotkey_capture_active(self, active: bool) -> None:
        self._hooks.set_hotkeys_enabled(not active)

    def _on_always_on_top_toggled(self, checked: bool) -> None:
        self._config.always_on_top = checked
        self._apply_always_on_top(checked)
        save_config(self._config, self._config_path)

    def _apply_always_on_top(self, on_top: bool) -> None:
        was_visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on_top)
        if was_visible:
            self.show()

    def _on_minimize_to_tray_toggled(self, checked: bool) -> None:
        self._config.minimize_to_tray = checked
        save_config(self._config, self._config_path)

    def _on_record_mouse_move_toggled(self, checked: bool) -> None:
        self._config.record_mouse_move = checked
        save_config(self._config, self._config_path)

    def _on_auto_save_toggled(self, checked: bool) -> None:
        self._config.auto_save_after_record = checked
        save_config(self._config, self._config_path)

    def _on_macro_dir_changed(self, path_str: str) -> None:
        self._config.last_macro_dir = path_str
        save_config(self._config, self._config_path)

    def _on_active_macro_changed(self, path_str: str) -> None:
        if self._config.last_macro_path != path_str:
            self._config.last_macro_path = path_str
            save_config(self._config, self._config_path)

    def _restore_last_macro(self) -> None:
        if self._config.last_macro_path:
            candidate = Path(self._config.last_macro_path)
            if not (candidate.exists() and self.recorder_tab.load_file(candidate, quiet=True)):
                self._config.last_macro_path = ""
                save_config(self._config, self._config_path)

    def _on_sampling_changed(self, interval_ms: int, min_dist: int) -> None:
        self._config.mouse_move_interval_ms = interval_ms
        self._config.mouse_move_min_distance = min_dist
        save_config(self._config, self._config_path)

    def _save_current_config(self) -> None:
        self._config.autoclick = self.autoclicker_tab.build_config()
        save_config(self._config, self._config_path)

    def _sync_hotkey_labels(self) -> None:
        hk = self._config.hotkeys
        ac_txt = format_hotkey(hk.autoclicker_toggle)
        rec_txt = format_hotkey(hk.record_toggle)
        play_txt = format_hotkey(hk.playback_toggle)
        stop_txt = format_hotkey(hk.emergency_stop)
        self.autoclicker_tab.set_hotkey_label(ac_txt)
        self.recorder_tab.set_hotkey_labels(rec_txt, play_txt, stop_txt)

    def _set_badge(self, text: str, state: str) -> None:
        self.status_badge.setText(text)
        self.status_badge.setProperty("state", state)
        self.status_badge.style().unpolish(self.status_badge)
        self.status_badge.style().polish(self.status_badge)

    def _sync_all_states(self) -> None:
        recording = self._recorder.is_recording
        playing = self._player.is_playing
        clicking = self._autoclicker.is_running

        self.autoclicker_tab.set_running_state(
            running=clicking,
            busy_other=recording or playing,
        )
        self.recorder_tab.set_activity_state(
            recording=recording,
            playing=playing,
            busy_other=clicking,
        )

        if self._pending_pick_cb is not None:
            self._set_badge("PICKING", "picking")
        elif recording:
            self._set_badge("RECORDING", "recording")
        elif playing:
            self._set_badge("PLAYING", "playing")
        elif clicking:
            self._set_badge("AUTO CLICKING", "clicking")
        else:
            self._set_badge("IDLE", "idle")
            cur_msg = self.statusBar().currentMessage()
            if cur_msg.startswith("Merekam") or cur_msg.startswith("Memutar"):
                self.statusBar().showMessage("Siap digunakan.")

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._restore_from_tray()

    def _restore_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit_application(self) -> None:
        self._force_quit = True
        self.close()

    def closeEvent(self, event: QCloseEvent) -> None:
        if (
            not self._force_quit
            and self._config.minimize_to_tray
            and self._tray is not None
            and self._tray.isVisible()
        ):
            event.ignore()
            self.hide()
            self._tray.showMessage(
                "Makro Studio",
                "Aplikasi berjalan di System Tray. Global hotkey tetap aktif.",
                QSystemTrayIcon.MessageIcon.Information,
                2000,
            )
            return

        self._emergency_stop_all()
        self._save_current_config()
        self._hooks.stop()
        if self._tray is not None:
            self._tray.hide()
        event.accept()
