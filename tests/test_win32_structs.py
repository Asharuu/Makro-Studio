"""Win32 struct layout and UI smoke tests."""

from __future__ import annotations

import ctypes
import sys

import pytest

from makro_studio.core.win32_hooks import KBDLLHOOKSTRUCT, MSLLHOOKSTRUCT
from makro_studio.core.win32_input import INPUT, normalize_virtual_screen_coords


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-only structs")
def test_win32_64bit_struct_sizes() -> None:
    if ctypes.sizeof(ctypes.c_void_p) == 8:
        assert ctypes.sizeof(INPUT) == 40
        assert ctypes.sizeof(KBDLLHOOKSTRUCT) == 24
        assert ctypes.sizeof(MSLLHOOKSTRUCT) == 32


def test_virtual_screen_normalization_multi_monitor() -> None:
    # Primary 1920x1080 at (0, 0)
    assert normalize_virtual_screen_coords(0, 0, 0, 0, 1920, 1080) == (0, 0)
    assert normalize_virtual_screen_coords(1919, 1079, 0, 0, 1920, 1080) == (65535, 65535)

    # Secondary monitor placed to the left: virtual bounds x=-1920..1919 (width=3840)
    nx, ny = normalize_virtual_screen_coords(-1920, 0, -1920, 0, 3840, 1080)
    assert (nx, ny) == (0, 0)
    nx_mid, _ = normalize_virtual_screen_coords(0, 0, -1920, 0, 3840, 1080)
    assert 32700 <= nx_mid <= 32850


def test_main_window_offscreen_smoke(qapp, tmp_path) -> None:
    from makro_studio.ui.main_window import MainWindow
    from makro_studio.ui.theme import build_stylesheet

    qapp.setStyleSheet(build_stylesheet())

    win = MainWindow(config_path=tmp_path / "cfg.json", macros_dir=tmp_path / "macros")
    try:
        assert win.tabs.count() == 3
        assert not win.windowIcon().isNull()
        assert not win.recorder_tab.record_btn.icon().isNull()
        assert not win.recorder_tab.play_btn.icon().isNull()
        assert not win.recorder_tab.stop_btn.icon().isNull()
        assert win.autoclicker_tab is not None
        assert win.recorder_tab is not None
        assert win.hotkeys_tab is not None
    finally:
        win._force_quit = True
        win.close()
        qapp.processEvents()


def test_main_window_restores_last_macro_on_startup(qapp, tmp_path) -> None:
    from makro_studio.core.models import AppConfig, MacroDocument, MacroStep, StepType
    from makro_studio.core.storage import load_config, save_config, save_macro
    from makro_studio.ui.main_window import MainWindow

    macros_dir = tmp_path / "macros"
    cfg_path = tmp_path / "cfg.json"
    macro_path = save_macro(
        macros_dir / "DragTest.json",
        MacroDocument(
            name="DragTest",
            steps=[
                MacroStep(type=StepType.MOUSE_DOWN, delay_ms=0, x=10, y=10),
                MacroStep(type=StepType.MOUSE_MOVE, delay_ms=15, x=50, y=50),
                MacroStep(type=StepType.MOUSE_UP, delay_ms=10, x=50, y=50),
            ],
        ),
    )
    save_config(
        AppConfig(last_macro_path=str(macro_path), auto_save_after_record=True),
        cfg_path,
    )

    win = MainWindow(config_path=cfg_path, macros_dir=macros_dir)
    try:
        assert win.recorder_tab.auto_save_cb.isChecked() is True
        assert len(win.recorder_tab.steps()) == 3
        assert win.recorder_tab.current_file_path() == macro_path
        assert win.recorder_tab.play_btn.isEnabled() is True
        assert win.recorder_tab.name_edit.text() == "DragTest"
    finally:
        win._force_quit = True
        win.close()
        qapp.processEvents()

    # Missing last_macro_path should be cleared gracefully on next boot
    macro_path.unlink()
    win2 = MainWindow(config_path=cfg_path, macros_dir=macros_dir)
    try:
        assert win2.recorder_tab.steps() == []
        assert load_config(cfg_path).last_macro_path == ""
    finally:
        win2._force_quit = True
        win2.close()
        qapp.processEvents()


def test_dynamic_mouse_hook_demand() -> None:
    import time

    from makro_studio.core.win32_hooks import Win32HookManager

    hooks = Win32HookManager()
    hooks.start()
    try:
        # Initially, idle state should NOT have mouse hook installed
        time.sleep(0.05)
        assert hooks.is_mouse_hook_active is False

        # Activating recording must dynamically install mouse hook
        hooks.set_recording_active(True)
        time.sleep(0.05)
        assert hooks.is_mouse_hook_active is True

        # Deactivating recording must release mouse hook completely
        hooks.set_recording_active(False)
        time.sleep(0.05)
        assert hooks.is_mouse_hook_active is False

        # Coordinate pick demand must also install and release mouse hook
        hooks.begin_coordinate_pick(lambda pt: None)
        time.sleep(0.05)
        assert hooks.is_mouse_hook_active is True

        hooks.cancel_coordinate_pick()
        time.sleep(0.05)
        assert hooks.is_mouse_hook_active is False
    finally:
        hooks.stop()
