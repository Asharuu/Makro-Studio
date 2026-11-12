"""Win32 SendInput wrapper for mouse and keyboard injection."""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from typing import Protocol

from makro_studio.core.keys import get_scan_code, is_extended_vk
from makro_studio.core.models import MouseButton

# Unique marker placed in dwExtraInfo so our own hooks ignore injected inputs.
MAKRO_EXTRA_INFO = 0x4D4B5231

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008

SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _anonymous_ = ("_union",)
    _fields_ = [
        ("type", wintypes.DWORD),
        ("_union", _INPUT_UNION),
    ]


class InputSenderProtocol(Protocol):
    """Abstraction for input injection so engines can be unit-tested cleanly."""

    def get_cursor_pos(self) -> tuple[int, int]: ...
    def move_mouse(self, x: int, y: int) -> None: ...
    def mouse_down(
        self, button: MouseButton, x: int | None = None, y: int | None = None
    ) -> None: ...
    def mouse_up(self, button: MouseButton, x: int | None = None, y: int | None = None) -> None: ...
    def mouse_click(
        self,
        button: MouseButton,
        click_count: int = 1,
        x: int | None = None,
        y: int | None = None,
    ) -> None: ...
    def mouse_scroll(self, delta: int, x: int | None = None, y: int | None = None) -> None: ...
    def key_down(
        self,
        vk_code: int,
        scan_code: int = 0,
        extended: bool | None = None,
        use_scan_code: bool = False,
    ) -> None: ...
    def key_up(
        self,
        vk_code: int,
        scan_code: int = 0,
        extended: bool | None = None,
        use_scan_code: bool = False,
    ) -> None: ...


def normalize_virtual_screen_coords(
    x: int,
    y: int,
    vx: int,
    vy: int,
    vw: int,
    vh: int,
) -> tuple[int, int]:
    """Map physical screen pixel coordinates into Win32 0..65535 virtual desktop space."""
    safe_w = max(1, vw)
    safe_h = max(1, vh)
    nx = int(((x - vx) * 65535 + safe_w // 2) // max(1, safe_w - 1)) if safe_w > 1 else 0
    ny = int(((y - vy) * 65535 + safe_h // 2) // max(1, safe_h - 1)) if safe_h > 1 else 0
    return max(0, min(65535, nx)), max(0, min(65535, ny))


class Win32InputSender:
    """Windows native SendInput dispatcher."""

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise RuntimeError("Win32InputSender hanya mendukung Windows.")
        self._user32 = ctypes.windll.user32
        self._user32.SendInput.argtypes = (
            wintypes.UINT,
            ctypes.POINTER(INPUT),
            ctypes.c_int,
        )
        self._user32.SendInput.restype = wintypes.UINT
        self._user32.GetCursorPos.argtypes = (ctypes.POINTER(POINT),)
        self._user32.GetCursorPos.restype = wintypes.BOOL
        self._user32.SetCursorPos.argtypes = (ctypes.c_int, ctypes.c_int)
        self._user32.SetCursorPos.restype = wintypes.BOOL

    def _send(self, *items: INPUT) -> None:
        if not items:
            return
        arr = (INPUT * len(items))(*items)
        self._user32.SendInput(len(items), arr, ctypes.sizeof(INPUT))

    def get_cursor_pos(self) -> tuple[int, int]:
        pt = POINT()
        self._user32.GetCursorPos(ctypes.byref(pt))
        return int(pt.x), int(pt.y)

    def _make_mouse_move(self, x: int, y: int) -> INPUT:
        vx = self._user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
        vy = self._user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
        vw = self._user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
        vh = self._user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
        nx, ny = normalize_virtual_screen_coords(x, y, vx, vy, vw, vh)
        inp = INPUT(type=INPUT_MOUSE)
        inp.mi = MOUSEINPUT(
            dx=nx,
            dy=ny,
            mouseData=0,
            dwFlags=MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK,
            time=0,
            dwExtraInfo=MAKRO_EXTRA_INFO,
        )
        return inp

    def move_mouse(self, x: int, y: int) -> None:
        self._send(self._make_mouse_move(int(x), int(y)))

    @staticmethod
    def _button_flags(button: MouseButton) -> tuple[int, int]:
        if button == MouseButton.RIGHT:
            return MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP
        if button == MouseButton.MIDDLE:
            return MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP
        return MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP

    def mouse_down(self, button: MouseButton, x: int | None = None, y: int | None = None) -> None:
        if x is not None and y is not None and self.get_cursor_pos() != (int(x), int(y)):
            self.move_mouse(x, y)
        down_flag, _ = self._button_flags(button)
        inp = INPUT(type=INPUT_MOUSE)
        inp.mi = MOUSEINPUT(
            dx=0,
            dy=0,
            mouseData=0,
            dwFlags=down_flag,
            time=0,
            dwExtraInfo=MAKRO_EXTRA_INFO,
        )
        self._send(inp)

    def mouse_up(self, button: MouseButton, x: int | None = None, y: int | None = None) -> None:
        if x is not None and y is not None and self.get_cursor_pos() != (int(x), int(y)):
            self.move_mouse(x, y)
        _, up_flag = self._button_flags(button)
        inp = INPUT(type=INPUT_MOUSE)
        inp.mi = MOUSEINPUT(
            dx=0,
            dy=0,
            mouseData=0,
            dwFlags=up_flag,
            time=0,
            dwExtraInfo=MAKRO_EXTRA_INFO,
        )
        self._send(inp)

    def mouse_click(
        self,
        button: MouseButton,
        click_count: int = 1,
        x: int | None = None,
        y: int | None = None,
    ) -> None:
        if x is not None and y is not None:
            self.move_mouse(x, y)
        down_flag, up_flag = self._button_flags(button)
        events: list[INPUT] = []
        for _ in range(max(1, click_count)):
            down_inp = INPUT(type=INPUT_MOUSE)
            down_inp.mi = MOUSEINPUT(
                dx=0,
                dy=0,
                mouseData=0,
                dwFlags=down_flag,
                time=0,
                dwExtraInfo=MAKRO_EXTRA_INFO,
            )
            up_inp = INPUT(type=INPUT_MOUSE)
            up_inp.mi = MOUSEINPUT(
                dx=0,
                dy=0,
                mouseData=0,
                dwFlags=up_flag,
                time=0,
                dwExtraInfo=MAKRO_EXTRA_INFO,
            )
            events.extend((down_inp, up_inp))
        self._send(*events)

    def mouse_scroll(self, delta: int, x: int | None = None, y: int | None = None) -> None:
        if x is not None and y is not None:
            self.move_mouse(x, y)
        inp = INPUT(type=INPUT_MOUSE)
        inp.mi = MOUSEINPUT(
            dx=0,
            dy=0,
            mouseData=ctypes.c_uint32(int(delta)).value,
            dwFlags=MOUSEEVENTF_WHEEL,
            time=0,
            dwExtraInfo=MAKRO_EXTRA_INFO,
        )
        self._send(inp)

    def _send_key(
        self,
        vk_code: int,
        is_up: bool,
        scan_code: int = 0,
        extended: bool | None = None,
        use_scan_code: bool = False,
    ) -> None:
        resolved_scan = scan_code if scan_code > 0 else get_scan_code(vk_code)
        ext = is_extended_vk(vk_code) if extended is None else extended
        flags = 0
        if ext:
            flags |= KEYEVENTF_EXTENDEDKEY
        if is_up:
            flags |= KEYEVENTF_KEYUP

        w_vk = vk_code
        if use_scan_code and resolved_scan > 0:
            flags |= KEYEVENTF_SCANCODE
            w_vk = 0

        inp = INPUT(type=INPUT_KEYBOARD)
        inp.ki = KEYBDINPUT(
            wVk=w_vk,
            wScan=resolved_scan,
            dwFlags=flags,
            time=0,
            dwExtraInfo=MAKRO_EXTRA_INFO,
        )
        self._send(inp)

    def key_down(
        self,
        vk_code: int,
        scan_code: int = 0,
        extended: bool | None = None,
        use_scan_code: bool = False,
    ) -> None:
        self._send_key(
            vk_code=vk_code,
            is_up=False,
            scan_code=scan_code,
            extended=extended,
            use_scan_code=use_scan_code,
        )

    def key_up(
        self,
        vk_code: int,
        scan_code: int = 0,
        extended: bool | None = None,
        use_scan_code: bool = False,
    ) -> None:
        self._send_key(
            vk_code=vk_code,
            is_up=True,
            scan_code=scan_code,
            extended=extended,
            use_scan_code=use_scan_code,
        )
