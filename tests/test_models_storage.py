"""Unit tests for domain models and JSON storage."""

from __future__ import annotations

import os
import time
from pathlib import Path

from makro_studio.core.models import (
    AppConfig,
    AutoClickConfig,
    ClickType,
    CursorMode,
    HotkeyBinding,
    MacroDocument,
    MacroStep,
    MouseButton,
    PlaybackOptions,
    RepeatMode,
    StepType,
)
from makro_studio.core.storage import (
    list_saved_macros,
    load_config,
    load_macro,
    sanitize_macro_filename,
    save_config,
    save_macro,
)


def test_autoclick_interval_calculation() -> None:
    cfg = AutoClickConfig(hours=1, minutes=2, seconds=3, milliseconds=45)
    assert cfg.base_interval_ms() == 3_723_045

    zero_cfg = AutoClickConfig(hours=0, minutes=0, seconds=0, milliseconds=0)
    assert zero_cfg.base_interval_ms() == 1


def test_macro_document_json_roundtrip(tmp_path: Path) -> None:
    doc = MacroDocument(
        name="Test Flow",
        playback=PlaybackOptions(
            speed_multiplier=1.5,
            repeat_mode=RepeatMode.COUNT,
            repeat_count=3,
            loop_delay_ms=250,
            use_scan_code=True,
        ),
        steps=[
            MacroStep(
                type=StepType.MOUSE_CLICK,
                delay_ms=0,
                x=120,
                y=340,
                button=MouseButton.RIGHT,
                click_count=2,
            ),
            MacroStep(type=StepType.MOUSE_SCROLL, delay_ms=45, x=120, y=340, scroll_delta=-120),
            MacroStep(
                type=StepType.KEY_PRESS,
                delay_ms=80,
                vk_code=0x43,
                scan_code=0x2E,
                key_name="C",
                modifiers=["Ctrl"],
            ),
            MacroStep(type=StepType.DELAY, delay_ms=500),
        ],
    )
    target = tmp_path / "sample.json"
    save_macro(target, doc)
    loaded = load_macro(target)

    assert loaded.name == "Test Flow"
    assert loaded.playback.speed_multiplier == 1.5
    assert loaded.playback.repeat_count == 3
    assert loaded.playback.use_scan_code is True
    assert len(loaded.steps) == 4
    assert loaded.steps[0].button == MouseButton.RIGHT
    assert loaded.steps[0].click_count == 2
    assert loaded.steps[1].scroll_delta == -120
    assert loaded.steps[2].modifiers == ["Ctrl"]
    assert loaded.steps[3].type == StepType.DELAY
    assert loaded.steps[3].delay_ms == 500


def test_app_config_roundtrip_and_missing_fallback(tmp_path: Path) -> None:
    cfg_path = tmp_path / "makro_config.json"
    assert load_config(cfg_path).autoclick.milliseconds == 100

    cfg = AppConfig(
        always_on_top=True,
        minimize_to_tray=True,
        record_mouse_move=True,
        mouse_move_interval_ms=30,
        mouse_move_min_distance=8,
        autoclick=AutoClickConfig(
            milliseconds=50,
            button=MouseButton.MIDDLE,
            click_type=ClickType.DOUBLE,
            cursor_mode=CursorMode.FIXED,
            fixed_x=640,
            fixed_y=480,
        ),
        last_macro_path=str(tmp_path / "macros" / "farm.json"),
        auto_save_after_record=True,
    )
    cfg.hotkeys.autoclicker_toggle = HotkeyBinding(vk_code=0xDC)  # backslash
    cfg.hotkeys.record_toggle = HotkeyBinding(vk_code=0x52, modifiers=("Shift", "Ctrl"))

    save_config(cfg, cfg_path)
    loaded = load_config(cfg_path)

    assert loaded.always_on_top is True
    assert loaded.minimize_to_tray is True
    assert loaded.record_mouse_move is True
    assert loaded.autoclick.button == MouseButton.MIDDLE
    assert loaded.autoclick.fixed_x == 640
    assert loaded.hotkeys.autoclicker_toggle.vk_code == 0xDC
    assert loaded.hotkeys.record_toggle.canonical_modifiers() == ("Ctrl", "Shift")
    assert loaded.last_macro_path == str(tmp_path / "macros" / "farm.json")
    assert loaded.auto_save_after_record is True


def test_sanitize_macro_filename_and_list_saved_macros(tmp_path: Path) -> None:
    assert sanitize_macro_filename("  Auto:Farm/Run*1?  ") == "Auto_Farm_Run_1_.json"
    assert sanitize_macro_filename("   ") == "Untitled Macro.json"
    assert sanitize_macro_filename("ready.json") == "ready.json"

    macros_dir = tmp_path / "macros"
    assert list_saved_macros(macros_dir) == []

    older = save_macro(macros_dir / "older.json", MacroDocument(name="Older"))
    newer = save_macro(macros_dir / "newer.json", MacroDocument(name="Newer"))
    (macros_dir / "notes.txt").write_text("ignore", encoding="utf-8")

    now = time.time()
    os.utime(older, (now - 100, now - 100))
    os.utime(newer, (now, now))

    listed = list_saved_macros(macros_dir)
    assert listed == [newer, older]
