"""Windows Virtual-Key mappings, modifier utilities, and hotkey formatting."""

from __future__ import annotations

import ctypes
import sys

from makro_studio.core.models import HotkeyBinding

MODIFIER_ORDER: tuple[str, ...] = ("Ctrl", "Shift", "Alt", "Win")

MODIFIER_VK_TO_GROUP: dict[int, str] = {
    0x10: "Shift",
    0xA0: "Shift",  # VK_LSHIFT
    0xA1: "Shift",  # VK_RSHIFT
    0x11: "Ctrl",
    0xA2: "Ctrl",  # VK_LCONTROL
    0xA3: "Ctrl",  # VK_RCONTROL
    0x12: "Alt",
    0xA4: "Alt",  # VK_LMENU
    0xA5: "Alt",  # VK_RMENU
    0x5B: "Win",  # VK_LWIN
    0x5C: "Win",  # VK_RWIN
}

MODIFIER_GROUP_TO_VK: dict[str, int] = {
    "Ctrl": 0xA2,  # VK_LCONTROL
    "Shift": 0xA0,  # VK_LSHIFT
    "Alt": 0xA4,  # VK_LMENU
    "Win": 0x5B,  # VK_LWIN
}

EXTENDED_VKS: frozenset[int] = frozenset(
    {
        0x21,
        0x22,
        0x23,
        0x24,  # PageUp, PageDown, End, Home
        0x25,
        0x26,
        0x27,
        0x28,  # Left, Up, Right, Down
        0x2C,
        0x2D,
        0x2E,  # PrintScreen, Insert, Delete
        0x5B,
        0x5C,
        0x5D,  # LWin, RWin, Apps
        0x6F,  # Numpad Divide
        0x90,  # NumLock
        0xA3,
        0xA5,  # RCtrl, RAlt
    }
)

VK_NAMES: dict[int, str] = {
    0x08: "Backspace",
    0x09: "Tab",
    0x0C: "Clear",
    0x0D: "Enter",
    0x10: "Shift",
    0x11: "Ctrl",
    0x12: "Alt",
    0x13: "Pause",
    0x14: "CapsLock",
    0x1B: "Esc",
    0x20: "Space",
    0x21: "PageUp",
    0x22: "PageDown",
    0x23: "End",
    0x24: "Home",
    0x25: "Left",
    0x26: "Up",
    0x27: "Right",
    0x28: "Down",
    0x2C: "PrintScreen",
    0x2D: "Insert",
    0x2E: "Delete",
    0x5B: "LWin",
    0x5C: "RWin",
    0x5D: "Menu",
    0x60: "Num0",
    0x61: "Num1",
    0x62: "Num2",
    0x63: "Num3",
    0x64: "Num4",
    0x65: "Num5",
    0x66: "Num6",
    0x67: "Num7",
    0x68: "Num8",
    0x69: "Num9",
    0x6A: "Num*",
    0x6B: "Num+",
    0x6D: "Num-",
    0x6E: "Num.",
    0x6F: "Num/",
    0x90: "NumLock",
    0x91: "ScrollLock",
    0xA0: "LShift",
    0xA1: "RShift",
    0xA2: "LCtrl",
    0xA3: "RCtrl",
    0xA4: "LAlt",
    0xA5: "RAlt",
    0xBA: ";",
    0xBB: "=",
    0xBC: ",",
    0xBD: "-",
    0xBE: ".",
    0xBF: "/",
    0xC0: "`",
    0xDB: "[",
    0xDC: "\\",
    0xDD: "]",
    0xDE: "'",
}

for _code in range(0x30, 0x3A):  # 0-9
    VK_NAMES[_code] = chr(_code)
for _code in range(0x41, 0x5B):  # A-Z
    VK_NAMES[_code] = chr(_code)
for _idx in range(1, 25):  # F1-F24
    VK_NAMES[0x6F + _idx] = f"F{_idx}"

NAME_TO_VK: dict[str, int] = {name.upper(): vk for vk, name in VK_NAMES.items()}
NAME_TO_VK.update(
    {
        "RETURN": 0x0D,
        "ESCAPE": 0x1B,
        "CONTROL": 0xA2,
        "CTRL": 0xA2,
        "SHIFT": 0xA0,
        "ALT": 0xA4,
        "DEL": 0x2E,
        "INS": 0x2D,
        "PGUP": 0x21,
        "PGDN": 0x22,
        "BACKSLASH": 0xDC,
        "SPACEBAR": 0x20,
    }
)


def is_modifier_vk(vk_code: int) -> bool:
    """Return True if vk_code is a modifier key."""
    return vk_code in MODIFIER_VK_TO_GROUP


def vk_to_name(vk_code: int) -> str:
    """Convert a Windows VK code into a friendly key name."""
    if vk_code in VK_NAMES:
        return VK_NAMES[vk_code]
    if 0x20 <= vk_code <= 0x7E:
        return chr(vk_code)
    return f"VK_{vk_code:02X}"


def name_to_vk(name: str) -> int:
    """Resolve a friendly key name back to a Windows VK code (0 if unknown)."""
    cleaned = name.strip()
    if not cleaned:
        return 0
    upper = cleaned.upper()
    if upper in NAME_TO_VK:
        return NAME_TO_VK[upper]
    if upper.startswith("VK_") and len(upper) == 5:
        try:
            return int(upper[3:], 16)
        except ValueError:
            return 0
    return 0


def format_hotkey(binding: HotkeyBinding) -> str:
    """Format a HotkeyBinding as e.g. 'Ctrl+Shift+F8' or 'F6'."""
    parts = [*binding.canonical_modifiers(), vk_to_name(binding.vk_code)]
    return "+".join(parts)


def get_scan_code(vk_code: int) -> int:
    """Look up hardware scan code for a VK code on Windows."""
    if vk_code <= 0:
        return 0
    if sys.platform == "win32":
        # MAPVK_VK_TO_VSC = 0
        return int(ctypes.windll.user32.MapVirtualKeyW(vk_code, 0))
    return 0


def is_extended_vk(vk_code: int) -> bool:
    """Return True if the VK code requires KEYEVENTF_EXTENDEDKEY."""
    return vk_code in EXTENDED_VKS


def selectable_key_names() -> list[str]:
    """Ordered list of common keys for manual step creation/editing."""
    ordered: list[str] = [
        "Enter",
        "Space",
        "Tab",
        "Backspace",
        "Esc",
        "Up",
        "Down",
        "Left",
        "Right",
        "Insert",
        "Delete",
        "Home",
        "End",
        "PageUp",
        "PageDown",
    ]
    ordered.extend(f"F{i}" for i in range(1, 13))
    ordered.extend(chr(c) for c in range(ord("A"), ord("Z") + 1))
    ordered.extend(chr(c) for c in range(ord("0"), ord("9") + 1))
    ordered.extend(["\\", "/", "-", "=", "[", "]", ";", "'", ",", ".", "`"])
    ordered.extend(
        ["LCtrl", "RCtrl", "LShift", "RShift", "LAlt", "RAlt", "LWin", "PrintScreen", "Pause"]
    )
    return ordered
