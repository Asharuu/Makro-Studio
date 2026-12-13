//! Win32 SendInput wrapper for mouse and keyboard injection.

use crate::core::keys::{get_scan_code, is_extended_vk};
use crate::core::models::MouseButton;

/// Unique marker placed in dwExtraInfo so our own hooks ignore injected inputs.
pub const MAKRO_EXTRA_INFO: usize = 0x4D4B_5231;

/// Abstraction for input injection so engines can be unit-tested cleanly.
pub trait InputSender: Send + Sync {
    fn get_cursor_pos(&self) -> (i32, i32);
    fn move_mouse(&self, x: i32, y: i32);
    fn mouse_down(&self, button: MouseButton, pos: Option<(i32, i32)>);
    fn mouse_up(&self, button: MouseButton, pos: Option<(i32, i32)>);
    fn mouse_click(&self, button: MouseButton, click_count: u32, pos: Option<(i32, i32)>);
    fn mouse_scroll(&self, delta: i32, pos: Option<(i32, i32)>);
    fn key_down(
        &self,
        vk_code: u32,
        scan_code: u32,
        extended: Option<bool>,
        use_scan_code: bool,
    );
    fn key_up(
        &self,
        vk_code: u32,
        scan_code: u32,
        extended: Option<bool>,
        use_scan_code: bool,
    );
}

/// Map physical screen pixel coordinates into Win32 0..65535 virtual desktop space.
pub fn normalize_virtual_screen_coords(
    x: i32,
    y: i32,
    vx: i32,
    vy: i32,
    vw: i32,
    vh: i32,
) -> (i32, i32) {
    let safe_w = i64::from(vw.max(1));
    let safe_h = i64::from(vh.max(1));
    let nx = if safe_w > 1 {
        ((i64::from(x) - i64::from(vx)) * 65535 + safe_w / 2).div_euclid(safe_w - 1)
    } else {
        0
    };
    let ny = if safe_h > 1 {
        ((i64::from(y) - i64::from(vy)) * 65535 + safe_h / 2).div_euclid(safe_h - 1)
    } else {
        0
    };
    (nx.clamp(0, 65535) as i32, ny.clamp(0, 65535) as i32)
}

#[derive(Debug, Default, Clone, Copy)]
pub struct Win32InputSender;

#[cfg(windows)]
impl Win32InputSender {
    fn send_inputs(items: &[windows_sys::Win32::UI::Input::KeyboardAndMouse::INPUT]) {
        use windows_sys::Win32::UI::Input::KeyboardAndMouse::{INPUT, SendInput};
        if items.is_empty() {
            return;
        }
        // SAFETY: `items` is a valid contiguous slice of initialized Win32 `INPUT` structs.
        unsafe {
            SendInput(
                items.len() as u32,
                items.as_ptr(),
                std::mem::size_of::<INPUT>() as i32,
            );
        }
    }

    fn make_mouse_input(
        dx: i32,
        dy: i32,
        mouse_data: u32,
        flags: u32,
    ) -> windows_sys::Win32::UI::Input::KeyboardAndMouse::INPUT {
        use windows_sys::Win32::UI::Input::KeyboardAndMouse::{
            INPUT, INPUT_0, INPUT_MOUSE, MOUSEINPUT,
        };
        INPUT {
            r#type: INPUT_MOUSE,
            Anonymous: INPUT_0 {
                mi: MOUSEINPUT {
                    dx,
                    dy,
                    mouseData: mouse_data,
                    dwFlags: flags,
                    time: 0,
                    dwExtraInfo: MAKRO_EXTRA_INFO,
                },
            },
        }
    }

    fn make_mouse_move(x: i32, y: i32) -> windows_sys::Win32::UI::Input::KeyboardAndMouse::INPUT {
        use windows_sys::Win32::UI::Input::KeyboardAndMouse::{
            MOUSEEVENTF_ABSOLUTE, MOUSEEVENTF_MOVE, MOUSEEVENTF_VIRTUALDESK,
        };
        use windows_sys::Win32::UI::WindowsAndMessaging::{
            GetSystemMetrics, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN, SM_XVIRTUALSCREEN,
            SM_YVIRTUALSCREEN,
        };
        // SAFETY: GetSystemMetrics takes integer metric constants with no pointer arguments.
        let (vx, vy, vw, vh) = unsafe {
            (
                GetSystemMetrics(SM_XVIRTUALSCREEN),
                GetSystemMetrics(SM_YVIRTUALSCREEN),
                GetSystemMetrics(SM_CXVIRTUALSCREEN),
                GetSystemMetrics(SM_CYVIRTUALSCREEN),
            )
        };
        let (nx, ny) = normalize_virtual_screen_coords(x, y, vx, vy, vw, vh);
        Self::make_mouse_input(
            nx,
            ny,
            0,
            MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK,
        )
    }

    fn button_flags(button: MouseButton) -> (u32, u32) {
        use windows_sys::Win32::UI::Input::KeyboardAndMouse::{
            MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP, MOUSEEVENTF_MIDDLEDOWN,
            MOUSEEVENTF_MIDDLEUP, MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP,
        };
        match button {
            MouseButton::Right => (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
            MouseButton::Middle => (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
            MouseButton::Left => (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
        }
    }

    fn send_key(
        vk_code: u32,
        is_up: bool,
        scan_code: u32,
        extended: Option<bool>,
        use_scan_code: bool,
    ) {
        use windows_sys::Win32::UI::Input::KeyboardAndMouse::{
            INPUT, INPUT_0, INPUT_KEYBOARD, KEYBDINPUT, KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP,
            KEYEVENTF_SCANCODE,
        };
        let resolved_scan = if scan_code > 0 {
            scan_code
        } else {
            get_scan_code(vk_code)
        };
        let ext = extended.unwrap_or_else(|| is_extended_vk(vk_code));
        let mut flags = 0u32;
        if ext {
            flags |= KEYEVENTF_EXTENDEDKEY;
        }
        if is_up {
            flags |= KEYEVENTF_KEYUP;
        }
        let mut w_vk = vk_code as u16;
        if use_scan_code && resolved_scan > 0 {
            flags |= KEYEVENTF_SCANCODE;
            w_vk = 0;
        }
        let inp = INPUT {
            r#type: INPUT_KEYBOARD,
            Anonymous: INPUT_0 {
                ki: KEYBDINPUT {
                    wVk: w_vk,
                    wScan: resolved_scan as u16,
                    dwFlags: flags,
                    time: 0,
                    dwExtraInfo: MAKRO_EXTRA_INFO,
                },
            },
        };
        Self::send_inputs(&[inp]);
    }
}

#[cfg(windows)]
impl InputSender for Win32InputSender {
    fn get_cursor_pos(&self) -> (i32, i32) {
        use windows_sys::Win32::Foundation::POINT;
        use windows_sys::Win32::UI::WindowsAndMessaging::GetCursorPos;
        let mut pt = POINT { x: 0, y: 0 };
        // SAFETY: `pt` is a valid mutable stack-allocated POINT struct.
        unsafe {
            GetCursorPos(&mut pt);
        }
        (pt.x, pt.y)
    }

    fn move_mouse(&self, x: i32, y: i32) {
        Self::send_inputs(&[Self::make_mouse_move(x, y)]);
    }

    fn mouse_down(&self, button: MouseButton, pos: Option<(i32, i32)>) {
        if let Some((x, y)) = pos
            && self.get_cursor_pos() != (x, y)
        {
            self.move_mouse(x, y);
        }
        let (down_flag, _) = Self::button_flags(button);
        Self::send_inputs(&[Self::make_mouse_input(0, 0, 0, down_flag)]);
    }

    fn mouse_up(&self, button: MouseButton, pos: Option<(i32, i32)>) {
        if let Some((x, y)) = pos
            && self.get_cursor_pos() != (x, y)
        {
            self.move_mouse(x, y);
        }
        let (_, up_flag) = Self::button_flags(button);
        Self::send_inputs(&[Self::make_mouse_input(0, 0, 0, up_flag)]);
    }

    fn mouse_click(&self, button: MouseButton, click_count: u32, pos: Option<(i32, i32)>) {
        if let Some((x, y)) = pos {
            self.move_mouse(x, y);
        }
        let (down_flag, up_flag) = Self::button_flags(button);
        let count = click_count.max(1) as usize;
        let mut events = Vec::with_capacity(count * 2);
        for _ in 0..count {
            events.push(Self::make_mouse_input(0, 0, 0, down_flag));
            events.push(Self::make_mouse_input(0, 0, 0, up_flag));
        }
        Self::send_inputs(&events);
    }

    fn mouse_scroll(&self, delta: i32, pos: Option<(i32, i32)>) {
        use windows_sys::Win32::UI::Input::KeyboardAndMouse::MOUSEEVENTF_WHEEL;
        if let Some((x, y)) = pos {
            self.move_mouse(x, y);
        }
        Self::send_inputs(&[Self::make_mouse_input(0, 0, delta as u32, MOUSEEVENTF_WHEEL)]);
    }

    fn key_down(
        &self,
        vk_code: u32,
        scan_code: u32,
        extended: Option<bool>,
        use_scan_code: bool,
    ) {
        Self::send_key(vk_code, false, scan_code, extended, use_scan_code);
    }

    fn key_up(
        &self,
        vk_code: u32,
        scan_code: u32,
        extended: Option<bool>,
        use_scan_code: bool,
    ) {
        Self::send_key(vk_code, true, scan_code, extended, use_scan_code);
    }
}
