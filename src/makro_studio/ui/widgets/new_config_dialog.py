"""Dialog for creating a new macro configuration from scratch or cloned."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class NewConfigurationDialog(QDialog):
    """Dialog allowing user to enter a name and optionally clone steps from the active macro."""

    def __init__(
        self,
        default_name: str,
        current_macro_name: str | None = None,
        has_current_steps: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Tambah Konfigurasi Baru")
        self.setModal(True)
        self.setMinimumWidth(400)

        root = QVBoxLayout(self)
        root.setSpacing(12)
        root.setContentsMargins(16, 16, 16, 16)

        header_lbl = QLabel("Buat konfigurasi makro baru untuk rekaman atau step manual:")
        header_lbl.setWordWrap(True)
        root.addWidget(header_lbl)

        name_box = QVBoxLayout()
        name_box.setSpacing(4)
        name_title = QLabel("Nama Konfigurasi:")
        name_title.setStyleSheet("font-weight: 600;")
        self.name_edit = QLineEdit(default_name)
        self.name_edit.setPlaceholderText("Contoh: Demo Kanan 3 Hit")
        self.name_edit.selectAll()
        self.error_label = QLabel("Nama konfigurasi tidak boleh kosong.")
        self.error_label.setStyleSheet("color: #EF4444; font-size: 11px;")
        self.error_label.hide()
        self.name_edit.textChanged.connect(lambda: self.error_label.hide())

        name_box.addWidget(name_title)
        name_box.addWidget(self.name_edit)
        name_box.addWidget(self.error_label)
        root.addLayout(name_box)

        self.copy_steps_cb = QCheckBox()
        if has_current_steps and current_macro_name:
            self.copy_steps_cb.setText(f"Salin aksi ({current_macro_name}) ke konfigurasi baru")
            self.copy_steps_cb.setToolTip(
                "Centang untuk menduplikasi semua step dari makro aktif sehingga Anda bisa "
                "mengedit variasi baru tanpa mengubah file aslinya."
            )
            self.copy_steps_cb.setChecked(False)
            self.copy_steps_cb.setEnabled(True)
            self.copy_steps_cb.setVisible(True)
        else:
            self.copy_steps_cb.setText("Salin step dari makro aktif")
            self.copy_steps_cb.setChecked(False)
            self.copy_steps_cb.setEnabled(False)
            self.copy_steps_cb.setVisible(False)
        root.addWidget(self.copy_steps_cb)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch(1)

        self.cancel_btn = QPushButton("Batal")
        self.cancel_btn.clicked.connect(self.reject)

        self.create_btn = QPushButton("Buat Konfigurasi")
        self.create_btn.setObjectName("PrimaryButton")
        self.create_btn.setDefault(True)
        self.create_btn.clicked.connect(self._on_create_clicked)

        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.create_btn)
        root.addLayout(btn_row)

        self.name_edit.setFocus(Qt.FocusReason.OtherFocusReason)

    def _on_create_clicked(self) -> None:
        name = self.name_edit.text().strip()
        if not name:
            self.error_label.show()
            self.name_edit.setFocus()
            return
        self.accept()

    def configuration_name(self) -> str:
        """Return the trimmed configuration name entered by the user."""
        return self.name_edit.text().strip()

    def should_copy_steps(self) -> bool:
        """Return True if user opted to duplicate steps from active macro."""
        return self.copy_steps_cb.isChecked() and self.copy_steps_cb.isEnabled()
