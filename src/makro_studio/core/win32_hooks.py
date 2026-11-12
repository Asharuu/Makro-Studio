"""Global low-level Windows hooks for recording, hotkeys, and coordinate picking."""

from __future__ import annotations

import ctypes
import sys
import threading
import time
from collections.abc import Callable
from ctypes import wintypes
from dataclasses import dataclass

from makro_studio.core.keys import MODIFIER_VK_TO_GROUP
from makro_studio.core.models import HotkeyBinding, MouseButton
from makro_studio.core.win32_input import MAKRO_EXTRA_INFO, POINT, ULONG_PTR

WH_KEYBOARD_LL = 13
WH_MOUSE_LL = 14

WM_QUIT = 0x0012
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105

WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_MBUTTONDOWN = 0x0207
WM_MBUTTONUP = 0x0208
WM_MOUSEWHEEL = 0x020A

WM_USER = 0x0400
WM_ENABLE_MOUSE_HOOK = WM_USER + 101
WM_DISABLE_MOUSE_HOOK = WM_USER + 102

LLKHF_EXTENDED = 0x01
VK_ESCAPE = 0x1B

LRESULT = ctypes.c_ssize_t
HHOOK = wintypes.HANDLE
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


@dataclass(slots=True)
class RawHookEvent:
    """Lightweight event captured from global hooks."""

    kind: str  # "mouse_move" | "mouse_down" | "mouse_up" | "mouse_scroll" | "key_down" | "key_up"
    timestamp_ns: int
    x: int = 0
    y: int = 0
    button: MouseButton = MouseButton.LEFT
    scroll_delta: int = 0
    vk_code: int = 0
    scan_code: int = 0
    extended: bool = False
    is_injected_self: bool = False


class HotkeyMatcher:
    """Tracks held modifiers and evaluates global hotkey matches without false repeats."""

    def __init__(self) -> None:
        self._held_modifier_vks: set[int] = set()
        self._active_trigger_vks: set[int] = set()
        self._suppressed_up_vks: set[int] = set()
        self._bindings: dict[str, HotkeyBinding] = {}
        self._lock = threading.Lock()

    def set_bindings(self, bindings: dict[str, HotkeyBinding]) -> None:
        with self._lock:
            self._bindings = dict(bindings)

    def current_modifiers(self) -> tuple[str, ...]:
        groups = {
            MODIFIER_VK_TO_GROUP[vk] for vk in self._held_modifier_vks if vk in MODIFIER_VK_TO_GROUP
        }
        order = ("Ctrl", "Shift", "Alt", "Win")
        return tuple(m for m in order if m in groups)

    def process_key(
        self,
        vk_code: int,
        is_down: bool,
        hotkeys_enabled: bool,
    ) -> tuple[str | None, bool]:
        """Process a key transition and return (matched_action, should_suppress_event)."""
        with self._lock:
            if is_down:
                if vk_code in MODIFIER_VK_TO_GROUP:
                    self._held_modifier_vks.add(vk_code)
                    return None, False

                if not hotkeys_enabled:
                    return None, False

                if vk_code in self._active_trigger_vks:
                    # Already held down; keep suppressing auto-repeats of an active hotkey.
                    return None, vk_code in self._suppressed_up_vks

                mods = self.current_modifiers()
                for action_id, binding in self._bindings.items():
                    if binding.vk_code == vk_code and binding.canonical_modifiers() == mods:
                        self._active_trigger_vks.add(vk_code)
                        self._suppressed_up_vks.add(vk_code)
                        return action_id, True
                return None, False

            # Key Up: always update modifier & trigger states cleanly.
            self._held_modifier_vks.discard(vk_code)
            self._active_trigger_vks.discard(vk_code)
            if vk_code in self._suppressed_up_vks:
                self._suppressed_up_vks.discard(vk_code)
                return None, True
            return None, False

    def reset(self) -> None:
        with self._lock:
            self._held_modifier_vks.clear()
            self._active_trigger_vks.clear()
            self._suppressed_up_vks.clear()


class Win32HookManager:
    """Manages global WH_KEYBOARD_LL and WH_MOUSE_LL hooks on a dedicated Win32 message thread."""

    def __init__(
        self,
        on_hotkey: Callable[[str], None] | None = None,
        on_record_event: Callable[[RawHookEvent], None] | None = None,
    ) -> None:
        if sys.platform != "win32":
            raise RuntimeError("Win32HookManager hanya mendukung Windows.")

        self._user32 = ctypes.windll.user32
        self._kernel32 = ctypes.windll.kernel32
        self._configure_api()

        self.matcher = HotkeyMatcher()
        self._on_hotkey = on_hotkey
        self._on_record_event = on_record_event

        self._hotkeys_enabled = True
        self._recording_active = False
        self._pick_callback: Callable[[tuple[int, int] | None], None] | None = None
        self._suppress_pick_lbutton_up = False
        self._suppress_pick_rbutton_up = False
        self._state_lock = threading.Lock()

        self._thread: threading.Thread | None = None
        self._thread_id: int = 0
        self._ready = threading.Event()
        self._start_error: Exception | None = None

        self._kbd_hook: HHOOK | None = None
        self._mouse_hook: HHOOK | None = None
        self._kbd_proc_ref: HOOKPROC | None = None
        self._mouse_proc_ref: HOOKPROC | None = None

    def _configure_api(self) -> None:
        self._user32.SetWindowsHookExW.argtypes = (
            ctypes.c_int,
            HOOKPROC,
            wintypes.HINSTANCE,
            wintypes.DWORD,
        )
        self._user32.SetWindowsHookExW.restype = HHOOK

        self._user32.UnhookWindowsHookEx.argtypes = (HHOOK,)
        self._user32.UnhookWindowsHookEx.restype = wintypes.BOOL

        self._user32.CallNextHookEx.argtypes = (
            HHOOK,
            ctypes.c_int,
            wintypes.WPARAM,
            wintypes.LPARAM,
        )
        self._user32.CallNextHookEx.restype = LRESULT

        self._user32.GetMessageW.argtypes = (
            ctypes.POINTER(wintypes.MSG),
            wintypes.HWND,
            wintypes.UINT,
            wintypes.UINT,
        )
        self._user32.GetMessageW.restype = wintypes.BOOL

        self._user32.PeekMessageW.argtypes = (
            ctypes.POINTER(wintypes.MSG),
            wintypes.HWND,
            wintypes.UINT,
            wintypes.UINT,
            wintypes.UINT,
        )
        self._user32.PeekMessageW.restype = wintypes.BOOL

        self._user32.TranslateMessage.argtypes = (ctypes.POINTER(wintypes.MSG),)
        self._user32.TranslateMessage.restype = wintypes.BOOL

        self._user32.DispatchMessageW.argtypes = (ctypes.POINTER(wintypes.MSG),)
        self._user32.DispatchMessageW.restype = LRESULT

        self._user32.PostThreadMessageW.argtypes = (
            wintypes.DWORD,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        )
        self._user32.PostThreadMessageW.restype = wintypes.BOOL

        self._kernel32.GetCurrentThreadId.argtypes = ()
        self._kernel32.GetCurrentThreadId.restype = wintypes.DWORD

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._ready.clear()
        self._start_error = None
        self._thread = threading.Thread(target=self._run_loop, name="Win32HookThread", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=3.0)
        if self._start_error is not None:
            raise self._start_error

    def stop(self) -> None:
        if self._thread_id:
            self._user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        self._thread_id = 0
        self.matcher.reset()

    def set_hotkeys(self, bindings: dict[str, HotkeyBinding]) -> None:
        self.matcher.set_bindings(bindings)

    def set_hotkeys_enabled(self, enabled: bool) -> None:
        with self._state_lock:
            self._hotkeys_enabled = enabled
        if not enabled:
            self.matcher.reset()

    def _sync_mouse_hook_demand(self) -> None:
        """Dynamically install or unhook WH_MOUSE_LL so idle PC experiences zero hook latency."""
        with self._state_lock:
            need_mouse = self._recording_active or (self._pick_callback is not None)
        if not self._thread_id:
            return
        msg = WM_ENABLE_MOUSE_HOOK if need_mouse else WM_DISABLE_MOUSE_HOOK
        self._user32.PostThreadMessageW(self._thread_id, msg, 0, 0)

    @property
    def is_mouse_hook_active(self) -> bool:
        return self._mouse_hook is not None

    def set_recording_active(self, active: bool) -> None:
        with self._state_lock:
            self._recording_active = active
        self._sync_mouse_hook_demand()

    def begin_coordinate_pick(self, callback: Callable[[tuple[int, int] | None], None]) -> None:
        with self._state_lock:
            self._pick_callback = callback
            self._suppress_pick_lbutton_up = False
            self._suppress_pick_rbutton_up = False
        self._sync_mouse_hook_demand()

    def cancel_coordinate_pick(self) -> None:
        with self._state_lock:
            self._pick_callback = None
        self._sync_mouse_hook_demand()

    def _run_loop(self) -> None:
        self._thread_id = int(self._kernel32.GetCurrentThreadId())
        self._kbd_proc_ref = HOOKPROC(self._keyboard_proc)
        self._mouse_proc_ref = HOOKPROC(self._mouse_proc)

        try:
            self._kbd_hook = self._user32.SetWindowsHookExW(
                WH_KEYBOARD_LL, self._kbd_proc_ref, None, 0
            )
            if not self._kbd_hook:
                raise ctypes.WinError()
        except Exception as exc:  # pragma: no cover - OS failure guard
            self._start_error = exc
            self._cleanup_hooks()
            self._ready.set()
            return

        msg = wintypes.MSG()
        # Force creation of this thread's Win32 message queue before signaling ready.
        self._user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        self._ready.set()

        # Check if mouse hook was demanded before loop started
        with self._state_lock:
            if self._recording_active or self._pick_callback is not None:
                self._mouse_hook = self._user32.SetWindowsHookExW(
                    WH_MOUSE_LL, self._mouse_proc_ref, None, 0
                )

        try:
            while self._user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_ENABLE_MOUSE_HOOK:
                    if not self._mouse_hook:
                        self._mouse_hook = self._user32.SetWindowsHookExW(
                            WH_MOUSE_LL, self._mouse_proc_ref, None, 0
                        )
                elif msg.message == WM_DISABLE_MOUSE_HOOK:
                    if self._mouse_hook:
                        self._user32.UnhookWindowsHookEx(self._mouse_hook)
                        self._mouse_hook = None
                else:
                    self._user32.TranslateMessage(ctypes.byref(msg))
                    self._user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            self._cleanup_hooks()

    def _cleanup_hooks(self) -> None:
        if self._kbd_hook:
            self._user32.UnhookWindowsHookEx(self._kbd_hook)
            self._kbd_hook = None
        if self._mouse_hook:
            self._user32.UnhookWindowsHookEx(self._mouse_hook)
            self._mouse_hook = None

    def _keyboard_proc(self, n_code: int, w_param: int, l_param: int) -> int:
        if n_code >= 0:
            info = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            if int(info.dwExtraInfo) == MAKRO_EXTRA_INFO:
                return int(self._user32.CallNextHookEx(self._kbd_hook, n_code, w_param, l_param))

            is_down = w_param in (WM_KEYDOWN, WM_SYSKEYDOWN)
            is_up = w_param in (WM_KEYUP, WM_SYSKEYUP)
            if is_down or is_up:
                vk = int(info.vkCode)
                with self._state_lock:
                    pick_cb = self._pick_callback
                    hotkeys_enabled = self._hotkeys_enabled
                    recording_active = self._recording_active

                if pick_cb is not None and is_down and vk == VK_ESCAPE:
                    with self._state_lock:
                        self._pick_callback = None
                    pick_cb(None)
                    self._sync_mouse_hook_demand()
                    return 1

                matched_action, suppress = self.matcher.process_key(
                    vk_code=vk,
                    is_down=is_down,
                    hotkeys_enabled=hotkeys_enabled and pick_cb is None,
                )
                if matched_action is not None and self._on_hotkey is not None:
                    self._on_hotkey(matched_action)
                if suppress:
                    return 1

                if recording_active and self._on_record_event is not None:
                    self._on_record_event(
                        RawHookEvent(
                            kind="key_down" if is_down else "key_up",
                            timestamp_ns=time.perf_counter_ns(),
                            vk_code=vk,
                            scan_code=int(info.scanCode),
                            extended=bool(info.flags & LLKHF_EXTENDED),
                            is_injected_self=False,
                        )
                    )
        return int(self._user32.CallNextHookEx(self._kbd_hook, n_code, w_param, l_param))

    def _mouse_proc(self, n_code: int, w_param: int, l_param: int) -> int:
        if n_code >= 0:
            info = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
            if int(info.dwExtraInfo) == MAKRO_EXTRA_INFO:
                return int(self._user32.CallNextHookEx(self._mouse_hook, n_code, w_param, l_param))

            x, y = int(info.pt.x), int(info.pt.y)
            with self._state_lock:
                pick_cb = self._pick_callback
                suppress_l_up = self._suppress_pick_lbutton_up
                suppress_r_up = self._suppress_pick_rbutton_up
                recording_active = self._recording_active

            if pick_cb is not None:
                if w_param == WM_LBUTTONDOWN:
                    with self._state_lock:
                        self._pick_callback = None
                        self._suppress_pick_lbutton_up = True
                    pick_cb((x, y))
                    self._sync_mouse_hook_demand()
                    return 1
                if w_param == WM_RBUTTONDOWN:
                    with self._state_lock:
                        self._pick_callback = None
                        self._suppress_pick_rbutton_up = True
                    pick_cb(None)
                    self._sync_mouse_hook_demand()
                    return 1

            if suppress_l_up and w_param == WM_LBUTTONUP:
                with self._state_lock:
                    self._suppress_pick_lbutton_up = False
                return 1
            if suppress_r_up and w_param == WM_RBUTTONUP:
                with self._state_lock:
                    self._suppress_pick_rbutton_up = False
                return 1

            if recording_active and self._on_record_event is not None:
                event = self._mouse_msg_to_event(w_param, x, y, int(info.mouseData))
                if event is not None:
                    self._on_record_event(event)

        return int(self._user32.CallNextHookEx(self._mouse_hook, n_code, w_param, l_param))

    @staticmethod
    def _mouse_msg_to_event(w_param: int, x: int, y: int, mouse_data: int) -> RawHookEvent | None:
        now = time.perf_counter_ns()
        mapping: dict[int, tuple[str, MouseButton]] = {
            WM_LBUTTONDOWN: ("mouse_down", MouseButton.LEFT),
            WM_LBUTTONUP: ("mouse_up", MouseButton.LEFT),
            WM_RBUTTONDOWN: ("mouse_down", MouseButton.RIGHT),
            WM_RBUTTONUP: ("mouse_up", MouseButton.RIGHT),
            WM_MBUTTONDOWN: ("mouse_down", MouseButton.MIDDLE),
            WM_MBUTTONUP: ("mouse_up", MouseButton.MIDDLE),
        }
        if w_param in mapping:
            kind, button = mapping[w_param]
            return RawHookEvent(kind=kind, timestamp_ns=now, x=x, y=y, button=button)
        if w_param == WM_MOUSEMOVE:
            return RawHookEvent(kind="mouse_move", timestamp_ns=now, x=x, y=y)
        if w_param == WM_MOUSEWHEEL:
            delta = ctypes.c_short((mouse_data >> 16) & 0xFFFF).value
            return RawHookEvent(
                kind="mouse_scroll", timestamp_ns=now, x=x, y=y, scroll_delta=int(delta)
            )
        return None
