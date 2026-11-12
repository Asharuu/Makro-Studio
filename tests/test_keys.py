"""Unit tests for key mappings and HotkeyMatcher."""

from __future__ import annotations

from makro_studio.core.keys import (
    format_hotkey,
    is_extended_vk,
    is_modifier_vk,
    name_to_vk,
    vk_to_name,
)
from makro_studio.core.models import HotkeyBinding
from makro_studio.core.win32_hooks import HotkeyMatcher


def test_key_name_and_vk_mapping() -> None:
    assert vk_to_name(0x75) == "F6"
    assert vk_to_name(0xDC) == "\\"
    assert name_to_vk("F6") == 0x75
    assert name_to_vk("\\") == 0xDC
    assert is_modifier_vk(0xA2) is True
    assert is_modifier_vk(0x41) is False
    assert is_extended_vk(0x2E) is True  # Delete
    assert format_hotkey(HotkeyBinding(vk_code=0x52, modifiers=("Alt", "Ctrl"))) == "Ctrl+Alt+R"


def test_hotkey_matcher_combo_and_suppress_repeat() -> None:
    matcher = HotkeyMatcher()
    matcher.set_bindings(
        {
            "ac": HotkeyBinding(vk_code=0x75),  # F6
            "rec": HotkeyBinding(vk_code=0x52, modifiers=("Ctrl", "Shift")),  # Ctrl+Shift+R
        }
    )

    # Pressing Ctrl + Shift + R triggers once and suppresses key repeats until key_up
    assert matcher.process_key(0xA2, is_down=True, hotkeys_enabled=True) == (None, False)
    assert matcher.process_key(0xA0, is_down=True, hotkeys_enabled=True) == (None, False)
    assert matcher.process_key(0x52, is_down=True, hotkeys_enabled=True) == ("rec", True)
    # Auto-repeat while still held must not fire again, still suppressed
    assert matcher.process_key(0x52, is_down=True, hotkeys_enabled=True) == (None, True)
    # Key up suppresses matching key_up once
    assert matcher.process_key(0x52, is_down=False, hotkeys_enabled=True) == (None, True)
    # Releasing modifiers clears modifier state
    assert matcher.process_key(0xA0, is_down=False, hotkeys_enabled=True) == (None, False)
    assert matcher.process_key(0xA2, is_down=False, hotkeys_enabled=True) == (None, False)

    # Disabled hotkeys do not match, yet modifier state remains accurate
    assert matcher.process_key(0x75, is_down=True, hotkeys_enabled=False) == (None, False)
    assert matcher.process_key(0x75, is_down=False, hotkeys_enabled=False) == (None, False)
