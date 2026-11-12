"""Macro Recorder, Playback, Saved Records Library, and Step Editor tab."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QItemSelectionModel, Qt, Signal
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from makro_studio.core.models import MacroDocument, MacroStep, PlaybackOptions, RepeatMode
from makro_studio.core.storage import (
    default_macros_dir,
    list_saved_macros,
    load_macro,
    sanitize_macro_filename,
    save_macro,
)
from makro_studio.ui.widgets import NewConfigurationDialog, StepEditorDialog


class MacroComboBox(QComboBox):
    """QComboBox that signals when its popup is about to open for instant disk refresh."""

    about_to_show_popup = Signal()

    def showPopup(self) -> None:
        self.about_to_show_popup.emit()
        super().showPopup()


class RecorderTab(QWidget):
    """Tab for recording mouse+keyboard actions, saving/loading macros, and editing steps."""

    record_toggle_requested = Signal()
    play_toggle_requested = Signal()
    stop_all_requested = Signal()
    record_mouse_move_toggled = Signal(bool)
    auto_save_toggled = Signal(bool)
    macro_dir_changed = Signal(str)
    active_macro_changed = Signal(str)
    status_message = Signal(str)

    def __init__(
        self,
        record_mouse_move: bool,
        last_macro_dir: str,
        pick_requester: Callable[[Callable[[tuple[int, int] | None], None]], None],
        icons_dir: Path | None = None,
        macros_dir: Path | None = None,
        auto_save_after_record: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._pick_requester = pick_requester
        self._macros_dir = macros_dir if macros_dir is not None else default_macros_dir()
        self._last_macro_dir = last_macro_dir or str(self._macros_dir)
        self._current_file_path: Path | None = None
        self._is_dirty = False
        self._steps: list[MacroStep] = []
        self._is_recording = False
        self._is_playing = False

        root = QVBoxLayout(self)
        root.setSpacing(10)
        root.setContentsMargins(8, 8, 8, 8)

        # 1. Top Control Card
        control_group = QGroupBox("Kontrol Recorder & Playback")
        control_vbox = QVBoxLayout(control_group)
        control_vbox.setSpacing(10)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.record_btn = QPushButton("Record (F7)")
        self.record_btn.setObjectName("RecordButton")
        self.record_btn.setMinimumHeight(36)
        self.record_btn.clicked.connect(self.record_toggle_requested.emit)

        self.play_btn = QPushButton("Play (F8)")
        self.play_btn.setObjectName("PlayButton")
        self.play_btn.setMinimumHeight(36)
        self.play_btn.clicked.connect(self.play_toggle_requested.emit)

        self.stop_btn = QPushButton("Stop (F9)")
        self.stop_btn.setObjectName("DangerButton")
        self.stop_btn.setMinimumHeight(36)
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_all_requested.emit)

        if icons_dir and icons_dir.exists():
            rec_ico = icons_dir / "record.png"
            play_ico = icons_dir / "playback.png"
            stop_ico = icons_dir / "stop.png"
            if rec_ico.exists():
                self.record_btn.setIcon(QIcon(str(rec_ico)))
            if play_ico.exists():
                self.play_btn.setIcon(QIcon(str(play_ico)))
            if stop_ico.exists():
                self.stop_btn.setIcon(QIcon(str(stop_ico)))

        btn_row.addWidget(self.record_btn)
        btn_row.addWidget(self.play_btn)
        btn_row.addWidget(self.stop_btn)
        btn_row.addStretch(1)

        self.new_btn = QPushButton("+ Konfigurasi Baru")
        self.new_btn.setToolTip("Buat konfigurasi makro baru dari awal atau duplikat (Ctrl+N)")
        self.new_btn.clicked.connect(lambda: self.new_configuration())

        self.load_btn = QPushButton("Import File...")
        self.load_btn.clicked.connect(self._on_import_clicked)

        self.save_as_btn = QPushButton("Save As...")
        self.save_as_btn.clicked.connect(self._on_save_as_clicked)

        self.save_btn = QPushButton("Simpan (Ctrl+S)")
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.clicked.connect(self.quick_save)

        btn_row.addWidget(self.new_btn)
        btn_row.addWidget(self.load_btn)
        btn_row.addWidget(self.save_as_btn)
        btn_row.addWidget(self.save_btn)
        control_vbox.addLayout(btn_row)

        # Options row 1: Recording & Scan-code & Auto-save
        opts_row = QHBoxLayout()
        opts_row.setSpacing(12)

        self.record_move_cb = QCheckBox("Rekam gerakan kursor bebas")
        self.record_move_cb.setToolTip(
            "Drag mouse selalu otomatis terekam. Centang ini jika ingin merekam "
            "gerakan kursor saat tidak menekan tombol."
        )
        self.record_move_cb.setChecked(record_mouse_move)
        self.record_move_cb.toggled.connect(self.record_mouse_move_toggled.emit)

        self.auto_save_cb = QCheckBox("Auto-save hasil rekam")
        self.auto_save_cb.setChecked(auto_save_after_record)
        self.auto_save_cb.toggled.connect(self.auto_save_toggled.emit)

        self.scan_code_cb = QCheckBox("Scan-code mode (Game)")
        self.scan_code_cb.setToolTip(
            "Gunakan hardware scan code (KEYEVENTF_SCANCODE) untuk kompatibilitas game/DirectInput"
        )

        opts_row.addWidget(self.record_move_cb)
        opts_row.addWidget(self.auto_save_cb)
        opts_row.addWidget(self.scan_code_cb)
        opts_row.addStretch(1)
        control_vbox.addLayout(opts_row)

        # Options row 2: Speed & Loop
        play_opts_row = QHBoxLayout()
        play_opts_row.setSpacing(10)

        self.speed_spin = QDoubleSpinBox()
        self.speed_spin.setRange(0.1, 10.0)
        self.speed_spin.setSingleStep(0.25)
        self.speed_spin.setValue(1.0)
        self.speed_spin.setSuffix("x")
        self.speed_spin.setPrefix("Speed: ")

        self.loop_spin = QSpinBox()
        self.loop_spin.setRange(1, 100_000)
        self.loop_spin.setValue(1)
        self.loop_spin.setPrefix("Loop: ")

        self.loop_infinite_cb = QCheckBox("Loop terus")
        self.loop_infinite_cb.toggled.connect(self._sync_loop_state)

        self.loop_delay_spin = QSpinBox()
        self.loop_delay_spin.setRange(0, 3_600_000)
        self.loop_delay_spin.setSingleStep(100)
        self.loop_delay_spin.setSuffix(" ms")
        self.loop_delay_spin.setPrefix("Jeda Loop: ")

        play_opts_row.addWidget(self.speed_spin)
        play_opts_row.addWidget(self.loop_spin)
        play_opts_row.addWidget(self.loop_infinite_cb)
        play_opts_row.addWidget(self.loop_delay_spin)
        play_opts_row.addStretch(1)
        control_vbox.addLayout(play_opts_row)
        root.addWidget(control_group)

        # 2. Saved Records Library Bar
        library_group = QGroupBox("Rekaman Tersimpan (Saved Records)")
        library_row = QHBoxLayout(library_group)
        library_row.setSpacing(8)

        self.saved_combo = MacroComboBox()
        self.saved_combo.setMinimumWidth(240)
        self.saved_combo.setPlaceholderText("Belum ada rekaman tersimpan di folder macros/")
        self.saved_combo.about_to_show_popup.connect(self.refresh_saved_list)
        self.saved_combo.activated.connect(lambda _: self._on_load_saved_clicked())
        self.saved_combo.currentIndexChanged.connect(self._on_saved_combo_index_changed)

        self.load_saved_btn = QPushButton("Muat Rekaman")
        self.load_saved_btn.clicked.connect(self._on_load_saved_clicked)

        self.new_saved_btn = QPushButton("+ Konfigurasi Baru")
        self.new_saved_btn.setToolTip(
            "Buat konfigurasi makro baru dari awal atau duplikat (Ctrl+N)"
        )
        self.new_saved_btn.clicked.connect(lambda: self.new_configuration())

        self.refresh_saved_btn = QPushButton("Refresh (F5)")
        self.refresh_saved_btn.setToolTip(
            "Segarkan daftar rekaman dan muat ulang file aktif dari disk (F5)"
        )
        self.refresh_saved_btn.clicked.connect(self.refresh_all)

        self.open_folder_btn = QPushButton("Buka Folder")
        self.open_folder_btn.setToolTip("Buka folder macros di File Explorer")
        self.open_folder_btn.clicked.connect(self._on_open_macros_folder)

        self.delete_saved_btn = QPushButton("Hapus File")
        self.delete_saved_btn.setObjectName("DangerButton")
        self.delete_saved_btn.clicked.connect(self._on_delete_saved_clicked)

        library_row.addWidget(self.saved_combo, 1)
        library_row.addWidget(self.load_saved_btn)
        library_row.addWidget(self.new_saved_btn)
        library_row.addWidget(self.refresh_saved_btn)
        library_row.addWidget(self.open_folder_btn)
        library_row.addWidget(self.delete_saved_btn)
        root.addWidget(library_group)

        # 3. Step Editor Table
        editor_group = QGroupBox("Editor Daftar Step Makro")
        editor_vbox = QVBoxLayout(editor_group)
        editor_vbox.setSpacing(8)

        name_row = QHBoxLayout()
        name_row.addWidget(QLabel("Nama Makro:"))
        self.name_edit = QLineEdit("Untitled Macro")
        self.name_edit.textEdited.connect(lambda _: self._mark_dirty())
        name_row.addWidget(self.name_edit, 1)

        self.file_status_label = QLabel("Belum disimpan")
        self.file_status_label.setObjectName("PageSubtitle")
        name_row.addWidget(self.file_status_label)

        self.stats_label = QLabel("0 step • Total delay 0 ms")
        self.stats_label.setObjectName("PageSubtitle")
        name_row.addWidget(self.stats_label)
        editor_vbox.addLayout(name_row)

        table_and_tools = QHBoxLayout()
        table_and_tools.setSpacing(8)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["#", "Aksi", "Detail / Tombol", "Koordinat", "Delay (ms)"]
        )
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.doubleClicked.connect(lambda _: self._on_edit_step())
        self.table.itemSelectionChanged.connect(self._update_selection_stats)
        self.table.setToolTip(
            "Klik untuk memilih baris. Tahan Ctrl atau Shift untuk "
            "memilih 2 aksi atau lebih sekaligus."
        )

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(0, 48)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 105)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(3, 110)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(4, 95)
        self.table.verticalHeader().setDefaultSectionSize(26)

        table_and_tools.addWidget(self.table, 1)

        tools_col = QVBoxLayout()
        tools_col.setSpacing(6)
        self.add_btn = QPushButton("+ Tambah")
        self.add_btn.clicked.connect(self._on_add_step)
        self.edit_btn = QPushButton("Edit")
        self.edit_btn.clicked.connect(self._on_edit_step)
        self.dup_btn = QPushButton("Duplikat")
        self.dup_btn.setToolTip("Duplikat aksi yang dipilih ke bawahnya (Ctrl+D)")
        self.dup_btn.clicked.connect(self._on_duplicate_step)
        self.up_btn = QPushButton("Naik ↑")
        self.up_btn.setToolTip("Pindahkan aksi yang dipilih ke atas")
        self.up_btn.clicked.connect(lambda: self._on_move_step(-1))
        self.down_btn = QPushButton("Turun ↓")
        self.down_btn.setToolTip("Pindahkan aksi yang dipilih ke bawah")
        self.down_btn.clicked.connect(lambda: self._on_move_step(1))
        self.del_btn = QPushButton("Hapus")
        self.del_btn.setToolTip("Hapus semua aksi yang dipilih (Delete)")
        self.del_btn.clicked.connect(self._on_delete_step)
        self.clear_btn = QPushButton("Clear All")
        self.clear_btn.setObjectName("DangerButton")
        self.clear_btn.clicked.connect(self._on_clear_steps)

        for b in (
            self.add_btn,
            self.edit_btn,
            self.dup_btn,
            self.up_btn,
            self.down_btn,
            self.del_btn,
            self.clear_btn,
        ):
            b.setMinimumWidth(98)
            tools_col.addWidget(b)
        tools_col.addStretch(1)

        table_and_tools.addLayout(tools_col)
        editor_vbox.addLayout(table_and_tools, 1)
        root.addWidget(editor_group, 1)

        self._save_shortcut = QShortcut(QKeySequence.StandardKey.Save, self)
        self._save_shortcut.activated.connect(self._on_save_shortcut)

        self._new_shortcut = QShortcut(QKeySequence.StandardKey.New, self)
        self._new_shortcut.activated.connect(self._on_new_shortcut)

        self._refresh_shortcut = QShortcut(QKeySequence("F5"), self)
        self._refresh_shortcut.activated.connect(self._on_refresh_shortcut)

        self._dup_shortcut = QShortcut(QKeySequence("Ctrl+D"), self.table)
        self._dup_shortcut.activated.connect(self._on_duplicate_step)

        self._del_shortcut = QShortcut(QKeySequence.StandardKey.Delete, self.table)
        self._del_shortcut.activated.connect(self._on_delete_step)

        self._macros_dir.mkdir(parents=True, exist_ok=True)
        self._watcher = QFileSystemWatcher(self)
        self._watcher.addPath(str(self._macros_dir))
        self._watcher.directoryChanged.connect(self._on_macros_directory_changed)

        self.refresh_saved_list()
        self._update_file_status_label()

    def _on_new_shortcut(self) -> None:
        if self.isVisible() and not self._is_recording and not self._is_playing:
            self.new_configuration()

    def _on_save_shortcut(self) -> None:
        if self.isVisible() and not self._is_recording and not self._is_playing and self._steps:
            self.quick_save()

    def _on_refresh_shortcut(self) -> None:
        if self.isVisible() and not self._is_recording and not self._is_playing:
            self.refresh_all()

    def _on_saved_combo_index_changed(self, idx: int) -> None:
        idle = not self._is_recording and not self._is_playing
        has_sel = idx >= 0 and self.saved_combo.currentData() is not None
        self.load_saved_btn.setEnabled(idle and has_sel)
        self.delete_saved_btn.setEnabled(idle and has_sel)

    def _on_macros_directory_changed(self, _path: str) -> None:
        if not self._is_recording and not self._is_playing:
            self.refresh_saved_list()

    def _on_open_macros_folder(self) -> None:
        self._macros_dir.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(str(self._macros_dir))
        else:
            self.status_message.emit(f"Folder: {self._macros_dir}")

    def refresh_all(self) -> None:
        """Refresh macro list from disk and reload active file if one is loaded."""
        self.refresh_saved_list()
        if self._current_file_path is not None and self._current_file_path.exists():
            if self.load_file(self._current_file_path, quiet=True):
                self.status_message.emit(
                    f"File dimuat ulang dari disk: {self._current_file_path.name}"
                )
        else:
            self.status_message.emit("Daftar rekaman di folder macros/ diperbarui.")

    def _sync_loop_state(self) -> None:
        self.loop_spin.setEnabled(
            not self.loop_infinite_cb.isChecked()
            and not self._is_recording
            and not self._is_playing
        )

    def steps(self) -> list[MacroStep]:
        return list(self._steps)

    def current_file_path(self) -> Path | None:
        return self._current_file_path

    def _next_auto_record_target(self, base_name: str) -> tuple[str, Path]:
        candidate_name = base_name
        target = self._macros_dir / sanitize_macro_filename(candidate_name)
        suffix = 2
        while target.exists():
            candidate_name = f"{base_name}_{suffix}"
            target = self._macros_dir / sanitize_macro_filename(candidate_name)
            suffix += 1
        return candidate_name, target

    def set_recorded_steps(self, steps: list[MacroStep], auto_save: bool = False) -> Path | None:
        """Load freshly recorded steps into the editor, optionally auto-saving to macros/."""
        was_bound_file = self._current_file_path is not None
        self._current_file_path = None
        current_name = self.name_edit.text().strip()

        if steps and (
            auto_save
            or was_bound_file
            or not current_name
            or current_name == "Untitled Macro"
            or current_name.startswith("Record_")
        ):
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            auto_name, target = self._next_auto_record_target(f"Record_{stamp}")
            self.name_edit.setText(auto_name)
        else:
            target = self._macros_dir / sanitize_macro_filename(current_name or "Untitled Macro")

        self._steps = list(steps)
        if auto_save and steps:
            self._refresh_table()
            return self.save_to_path(target)

        self._mark_dirty()
        self._refresh_table()
        return None

    def set_steps(self, steps: list[MacroStep], mark_dirty: bool = True) -> None:
        self._steps = list(steps)
        if mark_dirty:
            self._mark_dirty()
        self._refresh_table()

    def build_playback_options(self) -> PlaybackOptions:
        return PlaybackOptions(
            speed_multiplier=float(self.speed_spin.value()),
            repeat_mode=(
                RepeatMode.UNTIL_STOPPED if self.loop_infinite_cb.isChecked() else RepeatMode.COUNT
            ),
            repeat_count=int(self.loop_spin.value()),
            loop_delay_ms=int(self.loop_delay_spin.value()),
            use_scan_code=self.scan_code_cb.isChecked(),
        )

    def build_document(self) -> MacroDocument:
        return MacroDocument(
            name=self.name_edit.text().strip() or "Untitled Macro",
            steps=list(self._steps),
            playback=self.build_playback_options(),
        )

    def _suggest_new_macro_name(self, base_prefix: str = "Konfigurasi Baru") -> str:
        candidate = base_prefix
        target = self._macros_dir / sanitize_macro_filename(candidate)
        suffix = 2
        while target.exists():
            candidate = f"{base_prefix} {suffix}"
            target = self._macros_dir / sanitize_macro_filename(candidate)
            suffix += 1
        return candidate

    def new_configuration(
        self,
        name: str | None = None,
        copy_current_steps: bool = False,
        prompt: bool = True,
    ) -> bool:
        """Create a new macro configuration from scratch or cloned from the current macro.

        Prompts to save any unsaved changes in the current macro first.
        """
        if self._is_recording or self._is_playing:
            return False

        if self._is_dirty and self._steps:
            current_name = self.name_edit.text().strip() or "Untitled Macro"
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Icon.Question)
            msg.setWindowTitle("Konfigurasi Belum Disimpan")
            msg.setText(
                f"Ada perubahan yang belum disimpan pada makro '{current_name}'.\n\n"
                "Apakah Anda ingin menyimpan perubahan sebelum membuat konfigurasi baru?"
            )
            save_btn = msg.addButton("Simpan Dulu", QMessageBox.ButtonRole.AcceptRole)
            msg.addButton("Abaikan", QMessageBox.ButtonRole.DestructiveRole)
            cancel_btn = msg.addButton("Batal", QMessageBox.ButtonRole.RejectRole)
            msg.setDefaultButton(save_btn)
            msg.exec()
            clicked = msg.clickedButton()
            if clicked == cancel_btn:
                return False
            if clicked == save_btn and self.quick_save() is None:
                return False

        target_name = name
        should_copy = copy_current_steps
        if prompt and target_name is None:
            suggested = self._suggest_new_macro_name()
            current_title = self.name_edit.text().strip() or "Untitled Macro"
            dialog = NewConfigurationDialog(
                default_name=suggested,
                current_macro_name=current_title,
                has_current_steps=len(self._steps) > 0,
                parent=self,
            )
            if dialog.exec() != NewConfigurationDialog.DialogCode.Accepted:
                return False
            target_name = dialog.configuration_name()
            should_copy = dialog.should_copy_steps()

        final_name = (target_name or self._suggest_new_macro_name()).strip()

        if should_copy:
            self._steps = [MacroStep.from_dict(s.to_dict()) for s in self._steps]
            self._is_dirty = True
        else:
            self._steps.clear()
            self._is_dirty = False
            self.speed_spin.setValue(1.0)
            self.loop_spin.setValue(1)
            self.loop_infinite_cb.setChecked(False)
            self.loop_delay_spin.setValue(0)
            self.scan_code_cb.setChecked(False)

        self._current_file_path = None
        self.name_edit.setText(final_name)
        self._sync_loop_state()
        self._update_file_status_label()
        self._refresh_table()

        self.saved_combo.blockSignals(True)
        self.saved_combo.setCurrentIndex(-1)
        self.saved_combo.blockSignals(False)
        self.load_saved_btn.setEnabled(False)
        self.delete_saved_btn.setEnabled(False)

        self.active_macro_changed.emit("")
        self.status_message.emit(f"Konfigurasi baru '{final_name}' siap digunakan.")
        return True

    def load_document(self, doc: MacroDocument, file_path: Path | None = None) -> None:
        self.name_edit.setText(doc.name)
        self.speed_spin.setValue(doc.playback.speed_multiplier)
        self.loop_spin.setValue(doc.playback.repeat_count)
        self.loop_infinite_cb.setChecked(doc.playback.repeat_mode == RepeatMode.UNTIL_STOPPED)
        self.loop_delay_spin.setValue(doc.playback.loop_delay_ms)
        self.scan_code_cb.setChecked(doc.playback.use_scan_code)
        self._current_file_path = file_path
        self._is_dirty = False
        self.set_steps(doc.steps, mark_dirty=False)
        self._sync_loop_state()
        self._update_file_status_label()
        if file_path is not None:
            self.refresh_saved_list(select_path=file_path)
            self.active_macro_changed.emit(str(file_path))

    def load_file(self, path: str | Path, quiet: bool = False) -> bool:
        """Load a macro JSON file directly from disk."""
        target = Path(path)
        try:
            doc = load_macro(target)
        except Exception as exc:
            if not quiet:
                QMessageBox.critical(self, "Gagal Membuka", f"File makro tidak valid:\n{exc}")
            return False
        self.load_document(doc, file_path=target)
        self.status_message.emit(f"Makro dimuat: {target.name} ({len(doc.steps)} step)")
        return True

    def save_to_path(self, target: str | Path) -> Path | None:
        """Persist current document to `target`, refresh library, and clear dirty state."""
        try:
            saved = save_macro(target, self.build_document())
        except OSError as exc:
            QMessageBox.critical(self, "Gagal Menyimpan", f"Tidak dapat menyimpan makro:\n{exc}")
            return None
        self._current_file_path = saved
        self._is_dirty = False
        self._update_file_status_label()
        self.refresh_saved_list(select_path=saved)
        self.active_macro_changed.emit(str(saved))
        self.status_message.emit(f"Makro tersimpan: {saved.name}")
        return saved

    def quick_save(self) -> Path | None:
        """Save to active file, or save directly into macros/<name>.json."""
        if not self._steps:
            QMessageBox.information(
                self, "Belum Ada Step", "Rekam atau tambah minimal 1 step dulu."
            )
            return None

        if self._current_file_path is not None:
            return self.save_to_path(self._current_file_path)

        filename = sanitize_macro_filename(self.name_edit.text())
        target = self._macros_dir / filename
        if target.exists():
            ans = QMessageBox.question(
                self,
                "File Sudah Ada",
                f"File '{target.name}' sudah ada di folder macros.\nTimpa file ini?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return self._on_save_as_clicked()
        return self.save_to_path(target)

    def refresh_saved_list(self, select_path: Path | None = None) -> None:
        """Populate the Saved Records dropdown from the macros directory."""
        current_selected = select_path or self._current_file_path
        files = list_saved_macros(self._macros_dir)

        self.saved_combo.blockSignals(True)
        self.saved_combo.clear()
        for fpath in files:
            self.saved_combo.addItem(fpath.stem, str(fpath))

        selected_idx = -1
        if current_selected is not None:
            idx = self.saved_combo.findData(str(current_selected))
            if idx < 0 and current_selected.exists():
                self.saved_combo.addItem(f"[Luar] {current_selected.name}", str(current_selected))
                idx = self.saved_combo.count() - 1
            if idx >= 0:
                self.saved_combo.setCurrentIndex(idx)
                selected_idx = idx
        else:
            self.saved_combo.setCurrentIndex(-1)
        self.saved_combo.blockSignals(False)

        idle = not self._is_recording and not self._is_playing
        has_sel = selected_idx >= 0 and self.saved_combo.currentData() is not None
        self.load_saved_btn.setEnabled(idle and has_sel)
        self.delete_saved_btn.setEnabled(idle and has_sel)

    def set_hotkey_labels(self, rec_key: str, play_key: str, stop_key: str) -> None:
        self._rec_key = rec_key
        self._play_key = play_key
        self._stop_key = stop_key
        if self._is_recording:
            self.record_btn.setText(f"Stop Record ({rec_key})")
        else:
            self.record_btn.setText(f"Record ({rec_key})")
        if self._is_playing:
            self.play_btn.setText(f"Stop Play ({play_key})")
        else:
            self.play_btn.setText(f"Play ({play_key})")
        self.stop_btn.setText(f"Stop ({stop_key})")

    def set_activity_state(self, recording: bool, playing: bool, busy_other: bool = False) -> None:
        self._is_recording = recording
        self._is_playing = playing
        idle = not recording and not playing and not busy_other

        self.record_btn.setEnabled(not playing and not busy_other)
        self.play_btn.setEnabled(not recording and not busy_other and len(self._steps) > 0)
        self.stop_btn.setEnabled(recording or playing)

        rec_k = getattr(self, "_rec_key", "F7")
        play_k = getattr(self, "_play_key", "F8")
        self.record_btn.setText(f"Stop Record ({rec_k})" if recording else f"Record ({rec_k})")
        self.play_btn.setText(f"Stop Play ({play_k})" if playing else f"Play ({play_k})")

        has_saved = self.saved_combo.count() > 0
        has_sel = (
            self.saved_combo.currentIndex() >= 0 and self.saved_combo.currentData() is not None
        )
        for w in (
            self.new_btn,
            self.new_saved_btn,
            self.save_btn,
            self.save_as_btn,
            self.load_btn,
            self.saved_combo,
            self.refresh_saved_btn,
            self.open_folder_btn,
            self.record_move_cb,
            self.auto_save_cb,
            self.scan_code_cb,
            self.speed_spin,
            self.loop_infinite_cb,
            self.loop_delay_spin,
            self.name_edit,
            self.add_btn,
            self.edit_btn,
            self.dup_btn,
            self.up_btn,
            self.down_btn,
            self.del_btn,
            self.clear_btn,
        ):
            w.setEnabled(idle)
        self.load_saved_btn.setEnabled(idle and has_saved and has_sel)
        self.delete_saved_btn.setEnabled(idle and has_saved and has_sel)
        self.loop_spin.setEnabled(idle and not self.loop_infinite_cb.isChecked())

    def highlight_playing_step(self, step_index: int) -> None:
        if 0 <= step_index < self.table.rowCount():
            self.table.blockSignals(True)
            self.table.selectRow(step_index)
            self.table.blockSignals(False)

    def _mark_dirty(self) -> None:
        self._is_dirty = True
        self._update_file_status_label()

    def _update_file_status_label(self) -> None:
        if self._current_file_path is None:
            txt = "Belum disimpan *" if self._steps else "Belum disimpan"
        elif self._is_dirty:
            txt = f"{self._current_file_path.name} *"
        else:
            txt = f"Tersimpan: {self._current_file_path.name}"
        self.file_status_label.setText(txt)

    def _refresh_table(self, select_rows: list[int] | int | None = None) -> None:
        self.table.setRowCount(len(self._steps))
        total_delay = 0
        for row, step in enumerate(self._steps):
            total_delay += step.delay_ms
            items = [
                QTableWidgetItem(str(row + 1)),
                QTableWidgetItem(step.summary_label()),
                QTableWidgetItem(step.detail_text()),
                QTableWidgetItem(step.coord_text()),
                QTableWidgetItem(str(step.delay_ms)),
            ]
            items[0].setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            items[3].setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            items[4].setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            for col, item in enumerate(items):
                self.table.setItem(row, col, item)

        self._base_stats_text = (
            f"{len(self._steps)} step • Total delay {total_delay:,} ms "
            f"({total_delay / 1000:.2f} dtk)"
        )
        self.stats_label.setText(self._base_stats_text)

        if select_rows is not None:
            targets = [select_rows] if isinstance(select_rows, int) else list(select_rows)
            self._select_rows(targets)

        self._update_selection_stats()

        self.play_btn.setEnabled(
            not self._is_recording and not self._is_playing and len(self._steps) > 0
        )

    def _select_rows(self, row_indices: list[int]) -> None:
        self.table.clearSelection()
        valid = [r for r in row_indices if 0 <= r < self.table.rowCount()]
        if not valid:
            return
        selection_model = self.table.selectionModel()
        flags = QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows
        for r in valid:
            selection_model.select(self.table.model().index(r, 0), flags)
        selection_model.setCurrentIndex(
            self.table.model().index(valid[-1], 0),
            QItemSelectionModel.SelectionFlag.NoUpdate,
        )
        self.table.scrollTo(self.table.model().index(valid[-1], 0))

    def _selected_rows(self) -> list[int]:
        """Return sorted unique list of selected row indices."""
        indexes = self.table.selectionModel().selectedRows()
        rows = sorted({idx.row() for idx in indexes if 0 <= idx.row() < len(self._steps)})
        if not rows and 0 <= self.table.currentRow() < len(self._steps):
            rows = [self.table.currentRow()]
        return rows

    def _selected_row(self) -> int:
        rows = self._selected_rows()
        return rows[0] if rows else -1

    def _update_selection_stats(self) -> None:
        rows = self._selected_rows()
        base_text = getattr(self, "_base_stats_text", "")
        if len(rows) > 1:
            sel_delay = sum(self._steps[r].delay_ms for r in rows if r < len(self._steps))
            self.stats_label.setText(f"{len(rows)} aksi dipilih ({sel_delay:,} ms) • {base_text}")
        else:
            self.stats_label.setText(base_text)

    def _on_add_step(self) -> None:
        dialog = StepEditorDialog(step=None, pick_requester=self._pick_requester, parent=self)
        if dialog.exec() == StepEditorDialog.DialogCode.Accepted:
            step = dialog.build_step()
            rows = self._selected_rows()
            insert_at = max(rows) + 1 if rows else len(self._steps)
            self._steps.insert(insert_at, step)
            self._mark_dirty()
            self._refresh_table(select_rows=insert_at)

    def _on_edit_step(self) -> None:
        rows = self._selected_rows()
        if not rows:
            return
        target_row = self.table.currentRow()
        if target_row not in rows:
            target_row = rows[0]
        dialog = StepEditorDialog(
            step=self._steps[target_row],
            pick_requester=self._pick_requester,
            parent=self,
        )
        if dialog.exec() == StepEditorDialog.DialogCode.Accepted:
            self._steps[target_row] = dialog.build_step()
            self._mark_dirty()
            self._refresh_table(select_rows=target_row)

    def _on_duplicate_step(self) -> None:
        rows = self._selected_rows()
        if not rows:
            return
        clones = [MacroStep.from_dict(self._steps[r].to_dict()) for r in rows]
        insert_at = max(rows) + 1
        for i, clone in enumerate(clones):
            self._steps.insert(insert_at + i, clone)
        self._mark_dirty()
        new_selection = list(range(insert_at, insert_at + len(clones)))
        self._refresh_table(select_rows=new_selection)

    def _on_move_step(self, delta: int) -> None:
        rows = self._selected_rows()
        if not rows:
            return
        if delta < 0:
            if min(rows) <= 0:
                return
            new_rows = []
            for r in sorted(rows):
                self._steps[r], self._steps[r - 1] = self._steps[r - 1], self._steps[r]
                new_rows.append(r - 1)
        else:
            if max(rows) >= len(self._steps) - 1:
                return
            new_rows = []
            for r in sorted(rows, reverse=True):
                self._steps[r], self._steps[r + 1] = self._steps[r + 1], self._steps[r]
                new_rows.append(r + 1)
        self._mark_dirty()
        self._refresh_table(select_rows=sorted(new_rows))

    def _on_delete_step(self) -> None:
        rows = self._selected_rows()
        if not rows:
            return
        for r in sorted(rows, reverse=True):
            del self._steps[r]
        self._mark_dirty()
        next_sel = min(min(rows), len(self._steps) - 1) if self._steps else None
        self._refresh_table(select_rows=[next_sel] if next_sel is not None else None)

    def _on_clear_steps(self) -> None:
        if not self._steps:
            return
        ans = QMessageBox.question(
            self,
            "Hapus Semua Step",
            "Yakin ingin menghapus seluruh daftar step makro ini?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._steps.clear()
            self._current_file_path = None
            self._is_dirty = False
            self._update_file_status_label()
            self._refresh_table()

    def _on_load_saved_clicked(self) -> None:
        raw_path = self.saved_combo.currentData()
        if not raw_path:
            return
        self.load_file(Path(str(raw_path)))

    def _on_delete_saved_clicked(self) -> None:
        raw_path = self.saved_combo.currentData()
        if not raw_path:
            return
        target = Path(str(raw_path))
        if not target.exists():
            self.refresh_saved_list()
            return
        ans = QMessageBox.question(
            self,
            "Hapus File Rekaman",
            f"Hapus file '{target.name}' dari folder macros?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        try:
            target.unlink()
            if self._current_file_path == target:
                self._current_file_path = None
                self._is_dirty = bool(self._steps)
                self._update_file_status_label()
                self.active_macro_changed.emit("")
            self.refresh_saved_list()
            self.status_message.emit(f"File rekaman dihapus: {target.name}")
        except OSError as exc:
            QMessageBox.critical(self, "Gagal Menghapus", f"Tidak dapat menghapus file:\n{exc}")

    def _on_save_as_clicked(self) -> Path | None:
        self._macros_dir.mkdir(parents=True, exist_ok=True)
        start_dir = self._last_macro_dir or str(self._macros_dir)
        suggested_name = sanitize_macro_filename(self.name_edit.text())
        suggested = str(Path(start_dir) / suggested_name)
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Simpan File Makro",
            suggested,
            "Makro JSON (*.json)",
        )
        if not file_path:
            return None
        saved = self.save_to_path(file_path)
        if saved is not None:
            self._last_macro_dir = str(saved.parent)
            self.macro_dir_changed.emit(self._last_macro_dir)
        return saved

    def _on_import_clicked(self) -> None:
        self._macros_dir.mkdir(parents=True, exist_ok=True)
        start_dir = self._last_macro_dir or str(self._macros_dir)
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Buka File Makro",
            start_dir,
            "Makro JSON (*.json)",
        )
        if not file_path:
            return
        if self.load_file(file_path):
            self._last_macro_dir = str(Path(file_path).parent)
            self.macro_dir_changed.emit(self._last_macro_dir)
