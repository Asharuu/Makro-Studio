"""Widget and tab interaction smoke tests (offscreen Qt)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent

from makro_studio.core.models import (
    AppConfig,
    AutoClickConfig,
    ClickType,
    CursorMode,
    HotkeyBinding,
    MacroStep,
    MouseButton,
    StepType,
)
from makro_studio.ui.tabs.autoclicker_tab import AutoClickerTab
from makro_studio.ui.tabs.hotkeys_tab import HotkeysTab
from makro_studio.ui.tabs.recorder_tab import RecorderTab
from makro_studio.ui.widgets.hotkey_button import HotkeyCaptureButton
from makro_studio.ui.widgets.step_dialog import StepEditorDialog


def test_autoclicker_tab_roundtrip(qapp) -> None:
    cfg = AutoClickConfig(
        hours=0,
        minutes=1,
        seconds=5,
        milliseconds=250,
        random_offset_ms=15,
        button=MouseButton.MIDDLE,
        click_type=ClickType.DOUBLE,
        cursor_mode=CursorMode.FIXED,
        fixed_x=111,
        fixed_y=222,
    )
    tab = AutoClickerTab(cfg)
    built = tab.build_config()
    assert built.minutes == 1
    assert built.milliseconds == 250
    assert built.random_offset_ms == 15
    assert built.button == MouseButton.MIDDLE
    assert built.click_type == ClickType.DOUBLE
    assert built.fixed_x == 111
    assert built.fixed_y == 222


def test_recorder_tab_step_editing(qapp, tmp_path) -> None:
    tab = RecorderTab(
        record_mouse_move=False,
        last_macro_dir="",
        pick_requester=lambda cb: cb((10, 20)),
        macros_dir=tmp_path / "macros",
    )
    steps = [
        MacroStep(type=StepType.MOUSE_CLICK, delay_ms=10, x=100, y=200),
        MacroStep(type=StepType.KEY_PRESS, delay_ms=25, vk_code=0x41, key_name="A"),
    ]
    tab.set_steps(steps)
    assert tab.table.rowCount() == 2

    tab.table.selectRow(0)
    tab._on_duplicate_step()
    assert tab.table.rowCount() == 3

    tab.table.selectRow(1)
    tab._on_move_step(1)
    assert tab.steps()[2].type == StepType.MOUSE_CLICK

    tab.table.selectRow(0)
    tab._on_delete_step()
    assert tab.table.rowCount() == 2

    # Multi-selection test: select 2 actions and duplicate together
    tab._select_rows([0, 1])
    assert tab._selected_rows() == [0, 1]
    tab._on_duplicate_step()
    assert tab.table.rowCount() == 4
    # The newly cloned 2 steps should be selected
    assert tab._selected_rows() == [2, 3]

    # Move both steps up together
    tab._on_move_step(-1)
    assert tab._selected_rows() == [1, 2]

    # Delete both steps together
    tab._on_delete_step()
    assert tab.table.rowCount() == 2


def test_step_editor_dialog_builds_keyboard_combo(qapp) -> None:
    step = MacroStep(
        type=StepType.KEY_PRESS,
        delay_ms=120,
        vk_code=0x43,
        key_name="C",
        modifiers=["Ctrl", "Shift"],
    )
    dlg = StepEditorDialog(step=step)
    built = dlg.build_step()
    assert built.type == StepType.KEY_PRESS
    assert built.delay_ms == 120
    assert built.vk_code == 0x43
    assert built.modifiers == ["Ctrl", "Shift"]


def test_hotkey_capture_and_conflict_banner(qapp) -> None:
    btn = HotkeyCaptureButton(HotkeyBinding(vk_code=0x75))
    btn.click()
    assert btn._capturing is True

    # Simulate pressing Tab directly during capture (nativeVirtualKey=0x09)
    ev = QKeyEvent(
        QKeyEvent.Type.KeyPress,
        Qt.Key.Key_Tab,
        Qt.KeyboardModifier.ControlModifier,
        0x0F,
        0x09,
        0,
    )
    btn.event(ev)
    assert btn._capturing is False
    assert btn.binding.vk_code == 0x09
    assert btn.binding.canonical_modifiers() == ("Ctrl",)

    cfg = AppConfig()
    cfg.hotkeys.record_toggle = cfg.hotkeys.autoclicker_toggle
    hk_tab = HotkeysTab(cfg)
    assert hk_tab.conflict_label.isHidden() is False


def test_recorder_tab_saved_records_quick_save_load_and_auto_save(qapp, tmp_path) -> None:
    macros_dir = tmp_path / "macros"
    active_events: list[str] = []

    tab = RecorderTab(
        record_mouse_move=False,
        last_macro_dir="",
        pick_requester=lambda cb: cb((10, 20)),
        macros_dir=macros_dir,
        auto_save_after_record=True,
    )
    tab.active_macro_changed.connect(active_events.append)

    assert tab.saved_combo.count() == 0
    assert not tab.load_saved_btn.isEnabled()

    step_a = [MacroStep(type=StepType.MOUSE_CLICK, delay_ms=10, x=50, y=60)]
    step_b = [MacroStep(type=StepType.KEY_PRESS, delay_ms=20, vk_code=0x41, key_name="A")]

    # First auto-saved recording
    first_path = tab.set_recorded_steps(step_a, auto_save=True)
    assert first_path is not None and first_path.exists()
    assert tab.current_file_path() == first_path
    assert tab.saved_combo.count() == 1
    assert tab.load_saved_btn.isEnabled()

    # Second recording within same second creates distinct file without overwriting
    second_path = tab.set_recorded_steps(step_b, auto_save=True)
    assert second_path is not None and second_path.exists()
    assert second_path != first_path
    assert tab.saved_combo.count() == 2

    # Save a manually named recording via quick_save (Ctrl+S flow)
    tab.set_recorded_steps(step_a, auto_save=False)
    tab.name_edit.setText("Farming Macro")
    manual_path = tab.quick_save()
    assert manual_path == macros_dir / "Farming Macro.json"
    assert manual_path.exists()
    assert tab.saved_combo.count() == 3

    # Load back the first auto-saved recording via dropdown + Load button
    idx = tab.saved_combo.findData(str(first_path))
    assert idx >= 0
    tab.saved_combo.setCurrentIndex(idx)
    tab._on_load_saved_clicked()
    assert tab.current_file_path() == first_path
    assert len(tab.steps()) == 1
    assert tab.steps()[0].type == StepType.MOUSE_CLICK
    assert active_events[-1] == str(first_path)

    # Test refresh_all reloads external disk modifications into the open table
    from makro_studio.core.models import MacroDocument
    from makro_studio.core.storage import save_macro

    updated_doc = MacroDocument(
        name="First Auto",
        steps=[
            MacroStep(type=StepType.MOUSE_CLICK, delay_ms=10, x=50, y=60),
            MacroStep(type=StepType.KEY_PRESS, delay_ms=100, vk_code=0x42, key_name="B"),
        ],
    )
    save_macro(first_path, updated_doc)
    tab.show()
    tab.refresh_all()
    assert len(tab.steps()) == 2
    assert tab.steps()[1].key_name == "B"

    # Test dropping a new file in macros/ is immediately discovered on refresh / popup
    new_doc_path = macros_dir / "ExternalDrop.json"
    save_macro(new_doc_path, MacroDocument(name="ExternalDrop"))
    tab.saved_combo.about_to_show_popup.emit()
    assert tab.saved_combo.findData(str(new_doc_path)) >= 0


def test_new_configuration_dialog(qapp) -> None:
    from makro_studio.ui.widgets import NewConfigurationDialog

    # When no active steps exist
    dlg_empty = NewConfigurationDialog(
        default_name="Konfigurasi Baru",
        current_macro_name=None,
        has_current_steps=False,
    )
    assert dlg_empty.configuration_name() == "Konfigurasi Baru"
    assert dlg_empty.copy_steps_cb.isHidden() is True
    assert dlg_empty.should_copy_steps() is False

    # When active macro has steps
    dlg_with_steps = NewConfigurationDialog(
        default_name="Konfigurasi Baru 2",
        current_macro_name="Demo Lurus",
        has_current_steps=True,
    )
    assert dlg_with_steps.copy_steps_cb.isHidden() is False
    assert "Demo Lurus" in dlg_with_steps.copy_steps_cb.text()
    dlg_with_steps.copy_steps_cb.setChecked(True)
    assert dlg_with_steps.should_copy_steps() is True

    # Empty validation test
    dlg_with_steps.name_edit.setText("   ")
    dlg_with_steps._on_create_clicked()
    assert dlg_with_steps.result() != NewConfigurationDialog.DialogCode.Accepted
    assert dlg_with_steps.error_label.isHidden() is False

    dlg_with_steps.name_edit.setText("Kanan 3 Hit")
    assert dlg_with_steps.error_label.isHidden() is True
    dlg_with_steps._on_create_clicked()
    assert dlg_with_steps.result() == NewConfigurationDialog.DialogCode.Accepted
    assert dlg_with_steps.configuration_name() == "Kanan 3 Hit"


def test_recorder_tab_new_configuration_flow(qapp, tmp_path) -> None:
    macros_dir = tmp_path / "macros"
    active_events: list[str] = []

    tab = RecorderTab(
        record_mouse_move=False,
        last_macro_dir="",
        pick_requester=lambda cb: None,
        macros_dir=macros_dir,
    )
    tab.active_macro_changed.connect(active_events.append)

    # 1. Setup an existing saved macro
    initial_steps = [
        MacroStep(type=StepType.KEY_DOWN, delay_ms=100, vk_code=0x41, key_name="A"),
        MacroStep(type=StepType.KEY_UP, delay_ms=100, vk_code=0x41, key_name="A"),
    ]
    tab.set_steps(initial_steps)
    tab.name_edit.setText("Existing Macro")
    saved_path = tab.quick_save()
    assert saved_path is not None and saved_path.exists()
    assert tab.current_file_path() == saved_path
    assert len(tab.steps()) == 2

    # 2. Create fresh clean configuration from scratch
    ok = tab.new_configuration(name="Clean Fresh Macro", copy_current_steps=False, prompt=False)
    assert ok is True
    assert len(tab.steps()) == 0
    assert tab.current_file_path() is None
    assert tab.name_edit.text() == "Clean Fresh Macro"
    assert tab._is_dirty is False
    assert tab.saved_combo.currentIndex() == -1
    assert "Belum disimpan" in tab.file_status_label.text()
    assert active_events[-1] == ""

    # 3. Create cloned configuration based on existing macro
    tab.load_file(saved_path)
    assert tab.current_file_path() == saved_path
    assert len(tab.steps()) == 2

    ok_clone = tab.new_configuration(name="Cloned Macro", copy_current_steps=True, prompt=False)
    assert ok_clone is True
    assert len(tab.steps()) == 2
    assert tab.steps()[0].key_name == "A"
    assert tab.current_file_path() is None
    assert tab.name_edit.text() == "Cloned Macro"
    assert tab._is_dirty is True
    assert tab.saved_combo.currentIndex() == -1

    # Saving the cloned macro must create Cloned Macro.json and NOT touch Existing Macro.json
    cloned_path = tab.quick_save()
    assert cloned_path == macros_dir / "Cloned Macro.json"
    assert cloned_path.exists()
    assert saved_path.exists()
    assert cloned_path != saved_path
