//! Windows Virtual-Key mappings, modifier utilities, and hotkey formatting.

use crate::core::models::HotkeyBinding;

pub fn modifier_vk_to_group(vk_code: u32) -> Option<&'static str> {
    match vk_code {
        0x10 | 0xA0 | 0xA1 => Some("Shift"),
        0x11 | 0xA2 | 0xA3 => Some("Ctrl"),
        0x12 | 0xA4 | 0xA5 => Some("Alt"),
        0x5B | 0x5C => Some("Win"),
        _ => None,
    }
}

pub fn modifier_group_to_vk(group: &str) -> Option<u32> {
    match group {
        "Ctrl" => Some(0xA2),  // VK_LCONTROL
        "Shift" => Some(0xA0), // VK_LSHIFT
        "Alt" => Some(0xA4),   // VK_LMENU
        "Win" => Some(0x5B),   // VK_LWIN
        _ => None,
    }
}

pub fn is_modifier_vk(vk_code: u32) -> bool {
    modifier_vk_to_group(vk_code).is_some()
}

pub fn is_extended_vk(vk_code: u32) -> bool {
    matches!(
        vk_code,
        0x21..=0x28
            | 0x2C..=0x2E
            | 0x5B..=0x5D
            | 0x6F
            | 0x90
            | 0xA3
            | 0xA5
    )
}

pub fn vk_to_name(vk_code: u32) -> String {
    let static_name = match vk_code {
        0x08 => Some("Backspace"),
        0x09 => Some("Tab"),
        0x0C => Some("Clear"),
        0x0D => Some("Enter"),
        0x10 => Some("Shift"),
        0x11 => Some("Ctrl"),
        0x12 => Some("Alt"),
        0x13 => Some("Pause"),
        0x14 => Some("CapsLock"),
        0x1B => Some("Esc"),
        0x20 => Some("Space"),
        0x21 => Some("PageUp"),
        0x22 => Some("PageDown"),
        0x23 => Some("End"),
        0x24 => Some("Home"),
        0x25 => Some("Left"),
        0x26 => Some("Up"),
        0x27 => Some("Right"),
        0x28 => Some("Down"),
        0x2C => Some("PrintScreen"),
        0x2D => Some("Insert"),
        0x2E => Some("Delete"),
        0x5B => Some("LWin"),
        0x5C => Some("RWin"),
        0x5D => Some("Menu"),
        0x60 => Some("Num0"),
        0x61 => Some("Num1"),
        0x62 => Some("Num2"),
        0x63 => Some("Num3"),
        0x64 => Some("Num4"),
        0x65 => Some("Num5"),
        0x66 => Some("Num6"),
        0x67 => Some("Num7"),
        0x68 => Some("Num8"),
        0x69 => Some("Num9"),
        0x6A => Some("Num*"),
        0x6B => Some("Num+"),
        0x6D => Some("Num-"),
        0x6E => Some("Num."),
        0x6F => Some("Num/"),
        0x90 => Some("NumLock"),
        0x91 => Some("ScrollLock"),
        0xA0 => Some("LShift"),
        0xA1 => Some("RShift"),
        0xA2 => Some("LCtrl"),
        0xA3 => Some("RCtrl"),
        0xA4 => Some("LAlt"),
        0xA5 => Some("RAlt"),
        0xBA => Some(";"),
        0xBB => Some("="),
        0xBC => Some(","),
        0xBD => Some("-"),
        0xBE => Some("."),
        0xBF => Some("/"),
        0xC0 => Some("`"),
        0xDB => Some("["),
        0xDC => Some("\\"),
        0xDD => Some("]"),
        0xDE => Some("'"),
        _ => None,
    };

    if let Some(name) = static_name {
        return name.to_string();
    }
    if (0x30..=0x39).contains(&vk_code) || (0x41..=0x5A).contains(&vk_code) {
        return (vk_code as u8 as char).to_string();
    }
    if (0x70..=0x87).contains(&vk_code) {
        return format!("F{}", vk_code - 0x6F);
    }
    if (0x20..=0x7E).contains(&vk_code) {
        return (vk_code as u8 as char).to_string();
    }
    format!("VK_{vk_code:02X}")
}

pub fn name_to_vk(name: &str) -> u32 {
    let cleaned = name.trim();
    if cleaned.is_empty() {
        return 0;
    }
    let upper = cleaned.to_ascii_uppercase();
    match upper.as_str() {
        "BACKSPACE" => 0x08,
        "TAB" => 0x09,
        "CLEAR" => 0x0C,
        "ENTER" | "RETURN" => 0x0D,
        "SHIFT" => 0xA0,
        "CTRL" | "CONTROL" => 0xA2,
        "ALT" => 0xA4,
        "PAUSE" => 0x13,
        "CAPSLOCK" => 0x14,
        "ESC" | "ESCAPE" => 0x1B,
        "SPACE" | "SPACEBAR" => 0x20,
        "PAGEUP" | "PGUP" => 0x21,
        "PAGEDOWN" | "PGDN" => 0x22,
        "END" => 0x23,
        "HOME" => 0x24,
        "LEFT" => 0x25,
        "UP" => 0x26,
        "RIGHT" => 0x27,
        "DOWN" => 0x28,
        "PRINTSCREEN" => 0x2C,
        "INSERT" | "INS" => 0x2D,
        "DELETE" | "DEL" => 0x2E,
        "LWIN" => 0x5B,
        "RWIN" => 0x5C,
        "MENU" => 0x5D,
        "NUM0" => 0x60,
        "NUM1" => 0x61,
        "NUM2" => 0x62,
        "NUM3" => 0x63,
        "NUM4" => 0x64,
        "NUM5" => 0x65,
        "NUM6" => 0x66,
        "NUM7" => 0x67,
        "NUM8" => 0x68,
        "NUM9" => 0x69,
        "NUM*" => 0x6A,
        "NUM+" => 0x6B,
        "NUM-" => 0x6D,
        "NUM." => 0x6E,
        "NUM/" => 0x6F,
        "NUMLOCK" => 0x90,
        "SCROLLLOCK" => 0x91,
        "LSHIFT" => 0xA0,
        "RSHIFT" => 0xA1,
        "LCTRL" => 0xA2,
        "RCTRL" => 0xA3,
        "LALT" => 0xA4,
        "RALT" => 0xA5,
        ";" => 0xBA,
        "=" => 0xBB,
        "," => 0xBC,
        "-" => 0xBD,
        "." => 0xBE,
        "/" => 0xBF,
        "`" => 0xC0,
        "[" => 0xDB,
        "\\" | "BACKSLASH" => 0xDC,
        "]" => 0xDD,
        "'" => 0xDE,
        _ => {
            let bytes = upper.as_bytes();
            if bytes.len() == 1 && (bytes[0].is_ascii_digit() || bytes[0].is_ascii_uppercase()) {
                return u32::from(bytes[0]);
            }
            if let Some(rest) = upper.strip_prefix('F')
                && let Ok(num) = rest.parse::<u32>()
                && (1..=24).contains(&num)
            {
                return 0x6F + num;
            }
            if let Some(hex) = upper.strip_prefix("VK_")
                && hex.len() == 2
                && let Ok(val) = u32::from_str_radix(hex, 16)
            {
                return val;
            }
            0
        }
    }
}

pub fn format_hotkey(binding: &HotkeyBinding) -> String {
    let mut parts = binding.canonical_modifiers();
    parts.push(vk_to_name(binding.vk_code));
    parts.join("+")
}

#[cfg(windows)]
pub fn get_scan_code(vk_code: u32) -> u32 {
    if vk_code == 0 {
        return 0;
    }
    // SAFETY: MapVirtualKeyW is a pure Win32 lookup taking value arguments.
    unsafe { windows_sys::Win32::UI::Input::KeyboardAndMouse::MapVirtualKeyW(vk_code, 0) }
}

#[cfg(not(windows))]
pub fn get_scan_code(_vk_code: u32) -> u32 {
    0
}

pub fn selectable_key_names() -> Vec<String> {
    let mut ordered: Vec<String> = [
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
    .into_iter()
    .map(String::from)
    .collect();

    for i in 1..=12 {
        ordered.push(format!("F{i}"));
    }
    for c in b'A'..=b'Z' {
        ordered.push((c as char).to_string());
    }
    for c in b'0'..=b'9' {
        ordered.push((c as char).to_string());
    }
    for s in ["\\", "/", "-", "=", "[", "]", ";", "'", ",", ".", "`"] {
        ordered.push(s.to_string());
    }
    for s in [
        "LCtrl",
        "RCtrl",
        "LShift",
        "RShift",
        "LAlt",
        "RAlt",
        "LWin",
        "PrintScreen",
        "Pause",
    ] {
        ordered.push(s.to_string());
    }
    ordered
}
