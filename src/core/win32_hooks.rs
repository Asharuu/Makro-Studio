//! Global low-level Windows hooks for recording, hotkeys, coordinate picking, and key capture.

use crate::core::keys::{is_modifier_vk, modifier_vk_to_group};
use crate::core::models::{HotkeyBinding, MODIFIER_ORDER, MouseButton};
use crate::core::win32_input::MAKRO_EXTRA_INFO;
use std::collections::{HashMap, HashSet};
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use std::sync::{Arc, Mutex, OnceLock, mpsc};
use std::thread::{self, JoinHandle};
use std::time::Instant;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RawHookEventKind {
    MouseMove,
    MouseDown,
    MouseUp,
    MouseScroll,
    KeyDown,
    KeyUp,
}

#[derive(Debug, Clone)]
pub struct RawHookEvent {
    pub kind: RawHookEventKind,
    pub timestamp_ns: u64,
    pub x: i32,
    pub y: i32,
    pub button: MouseButton,
    pub scroll_delta: i32,
    pub vk_code: u32,
    pub scan_code: u32,
    pub extended: bool,
    pub is_injected_self: bool,
}

impl RawHookEvent {
    pub fn key(kind: RawHookEventKind, timestamp_ns: u64, vk_code: u32, scan_code: u32, extended: bool) -> Self {
        Self {
            kind,
            timestamp_ns,
            x: 0,
            y: 0,
            button: MouseButton::Left,
            scroll_delta: 0,
            vk_code,
            scan_code,
            extended,
            is_injected_self: false,
        }
    }

    pub fn mouse(
        kind: RawHookEventKind,
        timestamp_ns: u64,
        x: i32,
        y: i32,
        button: MouseButton,
        scroll_delta: i32,
    ) -> Self {
        Self {
            kind,
            timestamp_ns,
            x,
            y,
            button,
            scroll_delta,
            vk_code: 0,
            scan_code: 0,
            extended: false,
            is_injected_self: false,
        }
    }
}

/// Tracks held modifiers and evaluates global hotkey matches without false repeats.
#[derive(Debug, Default)]
pub struct HotkeyMatcher {
    held_modifier_vks: HashSet<u32>,
    active_trigger_vks: HashSet<u32>,
    suppressed_up_vks: HashSet<u32>,
    bindings: HashMap<String, HotkeyBinding>,
}

impl HotkeyMatcher {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn set_bindings(&mut self, bindings: HashMap<String, HotkeyBinding>) {
        self.bindings = bindings;
    }

    pub fn current_modifiers(&self) -> Vec<String> {
        let groups: HashSet<&str> = self
            .held_modifier_vks
            .iter()
            .filter_map(|&vk| modifier_vk_to_group(vk))
            .collect();
        MODIFIER_ORDER
            .iter()
            .filter(|m| groups.contains(**m))
            .map(|m| (*m).to_string())
            .collect()
    }

    /// Process a key transition and return `(matched_action, should_suppress_event)`.
    pub fn process_key(
        &mut self,
        vk_code: u32,
        is_down: bool,
        hotkeys_enabled: bool,
    ) -> (Option<String>, bool) {
        if is_down {
            if is_modifier_vk(vk_code) {
                self.held_modifier_vks.insert(vk_code);
                return (None, false);
            }

            if !hotkeys_enabled {
                return (None, false);
            }

            if self.active_trigger_vks.contains(&vk_code) {
                return (None, self.suppressed_up_vks.contains(&vk_code));
            }

            let mods = self.current_modifiers();
            for (action_id, binding) in &self.bindings {
                if binding.vk_code == vk_code && binding.canonical_modifiers() == mods {
                    self.active_trigger_vks.insert(vk_code);
                    self.suppressed_up_vks.insert(vk_code);
                    return (Some(action_id.clone()), true);
                }
            }
            return (None, false);
        }

        // Key Up
        self.held_modifier_vks.remove(&vk_code);
        self.active_trigger_vks.remove(&vk_code);
        if self.suppressed_up_vks.remove(&vk_code) {
            return (None, true);
        }
        (None, false)
    }

    pub fn reset(&mut self) {
        self.held_modifier_vks.clear();
        self.active_trigger_vks.clear();
        self.suppressed_up_vks.clear();
    }
}

#[derive(Debug, Clone)]
pub enum HookNotification {
    Hotkey(String),
    CoordPicked(Option<(i32, i32)>),
    KeyCaptured(Option<CapturedKey>),
}

#[derive(Debug, Clone)]
pub struct CapturedKey {
    pub vk_code: u32,
    pub scan_code: u32,
    pub extended: bool,
    pub modifiers: Vec<String>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum KeyCaptureMode {
    None,
    /// Captures a hotkey combination (modifiers + non-modifier key; Esc cancels).
    Hotkey,
    /// Captures a single key including modifiers (Esc cancels).
    SingleKey,
}

type RecordCallback = Arc<dyn Fn(RawHookEvent) + Send + Sync>;
type RepaintCallback = Arc<dyn Fn() + Send + Sync>;

struct HookShared {
    epoch: Instant,
    matcher: Mutex<HotkeyMatcher>,
    hotkeys_enabled: AtomicBool,
    recording_active: AtomicBool,
    picking_active: AtomicBool,
    suppress_pick_l_up: AtomicBool,
    suppress_pick_r_up: AtomicBool,
    key_capture_mode: Mutex<KeyCaptureMode>,
    thread_id: AtomicU32,
    tx: mpsc::Sender<HookNotification>,
    on_record: RecordCallback,
    on_repaint: Mutex<Option<RepaintCallback>>,
}

impl HookShared {
    fn now_ns(&self) -> u64 {
        self.epoch.elapsed().as_nanos() as u64
    }

    fn notify(&self, msg: HookNotification) {
        let _ = self.tx.send(msg);
        if let Ok(guard) = self.on_repaint.lock()
            && let Some(cb) = guard.as_ref()
        {
            cb();
        }
    }

    #[cfg(windows)]
    fn sync_mouse_hook_demand(&self) {
        use windows_sys::Win32::UI::WindowsAndMessaging::PostThreadMessageW;
        let tid = self.thread_id.load(Ordering::Acquire);
        if tid == 0 {
            return;
        }
        let need_mouse =
            self.recording_active.load(Ordering::Acquire) || self.picking_active.load(Ordering::Acquire);
        let msg = if need_mouse {
            WM_ENABLE_MOUSE_HOOK
        } else {
            WM_DISABLE_MOUSE_HOOK
        };
        // SAFETY: PostThreadMessageW safely posts a custom WM_USER message to our hook thread.
        unsafe {
            PostThreadMessageW(tid, msg, 0, 0);
        }
    }
}

#[cfg(windows)]
const WM_ENABLE_MOUSE_HOOK: u32 = 0x0400 + 101;
#[cfg(windows)]
const WM_DISABLE_MOUSE_HOOK: u32 = 0x0400 + 102;
#[cfg(windows)]
const LLKHF_EXTENDED: u32 = 0x01;
#[cfg(windows)]
const VK_ESCAPE: u32 = 0x1B;

static ACTIVE_HOOK: OnceLock<Mutex<Option<Arc<HookShared>>>> = OnceLock::new();

fn active_hook_slot() -> &'static Mutex<Option<Arc<HookShared>>> {
    ACTIVE_HOOK.get_or_init(|| Mutex::new(None))
}

pub struct Win32HookManager {
    shared: Arc<HookShared>,
    thread: Option<JoinHandle<()>>,
}

impl Win32HookManager {
    pub fn new(
        tx: mpsc::Sender<HookNotification>,
        on_record: impl Fn(RawHookEvent) + Send + Sync + 'static,
    ) -> Self {
        let shared = Arc::new(HookShared {
            epoch: Instant::now(),
            matcher: Mutex::new(HotkeyMatcher::new()),
            hotkeys_enabled: AtomicBool::new(true),
            recording_active: AtomicBool::new(false),
            picking_active: AtomicBool::new(false),
            suppress_pick_l_up: AtomicBool::new(false),
            suppress_pick_r_up: AtomicBool::new(false),
            key_capture_mode: Mutex::new(KeyCaptureMode::None),
            thread_id: AtomicU32::new(0),
            tx,
            on_record: Arc::new(on_record),
            on_repaint: Mutex::new(None),
        });
        Self {
            shared,
            thread: None,
        }
    }

    pub fn set_repaint_callback(&self, cb: impl Fn() + Send + Sync + 'static) {
        if let Ok(mut guard) = self.shared.on_repaint.lock() {
            *guard = Some(Arc::new(cb));
        }
    }

    #[cfg(windows)]
    pub fn start(&mut self) -> Result<(), String> {
        if self.thread.is_some() {
            return Ok(());
        }
        if let Ok(mut slot) = active_hook_slot().lock() {
            *slot = Some(Arc::clone(&self.shared));
        }

        let (ready_tx, ready_rx) = mpsc::channel::<Result<(), String>>();
        let shared = Arc::clone(&self.shared);

        let handle = thread::Builder::new()
            .name("Win32HookThread".to_string())
            .spawn(move || run_hook_loop(shared, ready_tx))
            .map_err(|e| format!("Gagal membuat hook thread: {e}"))?;

        self.thread = Some(handle);
        ready_rx
            .recv_timeout(std::time::Duration::from_secs(3))
            .map_err(|_| "Timeout menunggu Win32 hook thread".to_string())?
    }

    #[cfg(not(windows))]
    pub fn start(&mut self) -> Result<(), String> {
        Err("Win32HookManager hanya mendukung Windows.".to_string())
    }

    pub fn stop(&mut self) {
        #[cfg(windows)]
        {
            use windows_sys::Win32::UI::WindowsAndMessaging::{PostThreadMessageW, WM_QUIT};
            let tid = self.shared.thread_id.swap(0, Ordering::AcqRel);
            if tid != 0 {
                // SAFETY: Posting WM_QUIT exits GetMessageW on our hook thread cleanly.
                unsafe {
                    PostThreadMessageW(tid, WM_QUIT, 0, 0);
                }
            }
        }
        if let Some(handle) = self.thread.take() {
            let _ = handle.join();
        }
        if let Ok(mut slot) = active_hook_slot().lock() {
            *slot = None;
        }
        if let Ok(mut m) = self.shared.matcher.lock() {
            m.reset();
        }
    }

    pub fn set_hotkeys(&self, bindings: HashMap<String, HotkeyBinding>) {
        if let Ok(mut m) = self.shared.matcher.lock() {
            m.set_bindings(bindings);
        }
    }

    pub fn set_hotkeys_enabled(&self, enabled: bool) {
        self.shared.hotkeys_enabled.store(enabled, Ordering::Release);
        if !enabled
            && let Ok(mut m) = self.shared.matcher.lock()
        {
            m.reset();
        }
    }

    pub fn set_recording_active(&self, active: bool) {
        self.shared.recording_active.store(active, Ordering::Release);
        #[cfg(windows)]
        self.shared.sync_mouse_hook_demand();
    }

    pub fn begin_coordinate_pick(&self) {
        self.shared.suppress_pick_l_up.store(false, Ordering::Release);
        self.shared.suppress_pick_r_up.store(false, Ordering::Release);
        self.shared.picking_active.store(true, Ordering::Release);
        #[cfg(windows)]
        self.shared.sync_mouse_hook_demand();
    }

    pub fn cancel_coordinate_pick(&self) {
        self.shared.picking_active.store(false, Ordering::Release);
        #[cfg(windows)]
        self.shared.sync_mouse_hook_demand();
    }

    pub fn begin_key_capture(&self, mode: KeyCaptureMode) {
        if let Ok(mut guard) = self.shared.key_capture_mode.lock() {
            *guard = mode;
        }
    }

    pub fn cancel_key_capture(&self) {
        if let Ok(mut guard) = self.shared.key_capture_mode.lock() {
            *guard = KeyCaptureMode::None;
        }
    }
}

impl Drop for Win32HookManager {
    fn drop(&mut self) {
        self.stop();
    }
}

#[cfg(windows)]
fn run_hook_loop(shared: Arc<HookShared>, ready_tx: mpsc::Sender<Result<(), String>>) {
    use windows_sys::Win32::System::Threading::GetCurrentThreadId;
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        DispatchMessageW, GetMessageW, HHOOK, MSG, PeekMessageW, SetWindowsHookExW,
        TranslateMessage, UnhookWindowsHookEx, WH_KEYBOARD_LL, WH_MOUSE_LL,
    };

    // SAFETY: GetCurrentThreadId returns the Win32 thread ID of the current thread.
    let tid = unsafe { GetCurrentThreadId() };
    shared.thread_id.store(tid, Ordering::Release);

    // SAFETY: Installing global low-level keyboard hook with valid extern "system" callback.
    let kbd_hook: HHOOK =
        unsafe { SetWindowsHookExW(WH_KEYBOARD_LL, Some(keyboard_proc), std::ptr::null_mut(), 0) };
    if kbd_hook.is_null() {
        let _ = ready_tx.send(Err("SetWindowsHookExW(WH_KEYBOARD_LL) gagal.".to_string()));
        return;
    }

    let mut msg: MSG = unsafe { std::mem::zeroed() };
    // Force creation of message queue before signaling ready.
    unsafe {
        PeekMessageW(&mut msg, std::ptr::null_mut(), 0, 0, 0);
    }
    let _ = ready_tx.send(Ok(()));

    let mut mouse_hook: HHOOK = std::ptr::null_mut();
    if shared.recording_active.load(Ordering::Acquire)
        || shared.picking_active.load(Ordering::Acquire)
    {
        // SAFETY: Installing global low-level mouse hook when demanded.
        mouse_hook =
            unsafe { SetWindowsHookExW(WH_MOUSE_LL, Some(mouse_proc), std::ptr::null_mut(), 0) };
    }

    // SAFETY: Standard Win32 message loop for low-level hooks.
    unsafe {
        while GetMessageW(&mut msg, std::ptr::null_mut(), 0, 0) > 0 {
            if msg.message == WM_ENABLE_MOUSE_HOOK {
                if mouse_hook.is_null() {
                    mouse_hook = SetWindowsHookExW(
                        WH_MOUSE_LL,
                        Some(mouse_proc),
                        std::ptr::null_mut(),
                        0,
                    );
                }
            } else if msg.message == WM_DISABLE_MOUSE_HOOK {
                if !mouse_hook.is_null() {
                    UnhookWindowsHookEx(mouse_hook);
                    mouse_hook = std::ptr::null_mut();
                }
            } else {
                TranslateMessage(&msg);
                DispatchMessageW(&msg);
            }
        }
        if !mouse_hook.is_null() {
            UnhookWindowsHookEx(mouse_hook);
        }
        UnhookWindowsHookEx(kbd_hook);
    }
}

#[cfg(windows)]
unsafe extern "system" fn keyboard_proc(
    n_code: i32,
    w_param: windows_sys::Win32::Foundation::WPARAM,
    l_param: windows_sys::Win32::Foundation::LPARAM,
) -> windows_sys::Win32::Foundation::LRESULT {
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        CallNextHookEx, KBDLLHOOKSTRUCT, WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP,
    };

    if n_code >= 0 {
        let shared = active_hook_slot()
            .lock()
            .ok()
            .and_then(|g| g.clone());

        if let Some(shared) = shared {
            // SAFETY: l_param points to a valid KBDLLHOOKSTRUCT when n_code >= 0.
            let info = unsafe { &*(l_param as *const KBDLLHOOKSTRUCT) };
            if info.dwExtraInfo == MAKRO_EXTRA_INFO {
                return unsafe { CallNextHookEx(std::ptr::null_mut(), n_code, w_param, l_param) };
            }

            let wp = w_param as u32;
            let is_down = wp == WM_KEYDOWN || wp == WM_SYSKEYDOWN;
            let is_up = wp == WM_KEYUP || wp == WM_SYSKEYUP;

            if is_down || is_up {
                let vk = info.vkCode;
                let scan = info.scanCode;
                let extended = (info.flags & LLKHF_EXTENDED) != 0;

                // 1. Coordinate pick cancel on Escape
                if shared.picking_active.load(Ordering::Acquire) && is_down && vk == VK_ESCAPE {
                    shared.picking_active.store(false, Ordering::Release);
                    shared.notify(HookNotification::CoordPicked(None));
                    shared.sync_mouse_hook_demand();
                    return 1;
                }

                // 2. Interactive key/hotkey capture mode
                let capture_mode = shared
                    .key_capture_mode
                    .lock()
                    .map(|g| *g)
                    .unwrap_or(KeyCaptureMode::None);
                if capture_mode != KeyCaptureMode::None {
                    if let Ok(mut matcher) = shared.matcher.lock() {
                        matcher.process_key(vk, is_down, false);
                        if is_down {
                            let mods = matcher.current_modifiers();
                            if vk == VK_ESCAPE && mods.is_empty() {
                                if let Ok(mut g) = shared.key_capture_mode.lock() {
                                    *g = KeyCaptureMode::None;
                                }
                                shared.notify(HookNotification::KeyCaptured(None));
                                return 1;
                            }
                            let accept = match capture_mode {
                                KeyCaptureMode::Hotkey => !is_modifier_vk(vk),
                                KeyCaptureMode::SingleKey => true,
                                KeyCaptureMode::None => false,
                            };
                            if accept {
                                if let Ok(mut g) = shared.key_capture_mode.lock() {
                                    *g = KeyCaptureMode::None;
                                }
                                shared.notify(HookNotification::KeyCaptured(Some(CapturedKey {
                                    vk_code: vk,
                                    scan_code: scan,
                                    extended,
                                    modifiers: mods,
                                })));
                                return 1;
                            }
                        }
                    }
                    return 1;
                }

                // 3. Global hotkey matching
                let hotkeys_enabled = shared.hotkeys_enabled.load(Ordering::Acquire)
                    && !shared.picking_active.load(Ordering::Acquire);
                let (matched_action, suppress) = shared
                    .matcher
                    .lock()
                    .map(|mut m| m.process_key(vk, is_down, hotkeys_enabled))
                    .unwrap_or((None, false));

                if let Some(action) = matched_action {
                    shared.notify(HookNotification::Hotkey(action));
                }
                if suppress {
                    return 1;
                }

                // 4. Recording keyboard event
                if shared.recording_active.load(Ordering::Acquire) {
                    let kind = if is_down {
                        RawHookEventKind::KeyDown
                    } else {
                        RawHookEventKind::KeyUp
                    };
                    (shared.on_record)(RawHookEvent::key(
                        kind,
                        shared.now_ns(),
                        vk,
                        scan,
                        extended,
                    ));
                }
            }
        }
    }

    // SAFETY: Forwarding to the next hook in chain.
    unsafe { CallNextHookEx(std::ptr::null_mut(), n_code, w_param, l_param) }
}

#[cfg(windows)]
unsafe extern "system" fn mouse_proc(
    n_code: i32,
    w_param: windows_sys::Win32::Foundation::WPARAM,
    l_param: windows_sys::Win32::Foundation::LPARAM,
) -> windows_sys::Win32::Foundation::LRESULT {
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        CallNextHookEx, MSLLHOOKSTRUCT, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_MBUTTONDOWN,
        WM_MBUTTONUP, WM_MOUSEMOVE, WM_MOUSEWHEEL, WM_RBUTTONDOWN, WM_RBUTTONUP,
    };

    if n_code >= 0 {
        let shared = active_hook_slot()
            .lock()
            .ok()
            .and_then(|g| g.clone());

        if let Some(shared) = shared {
            // SAFETY: l_param points to a valid MSLLHOOKSTRUCT when n_code >= 0.
            let info = unsafe { &*(l_param as *const MSLLHOOKSTRUCT) };
            if info.dwExtraInfo == MAKRO_EXTRA_INFO {
                return unsafe { CallNextHookEx(std::ptr::null_mut(), n_code, w_param, l_param) };
            }

            let wp = w_param as u32;
            let x = info.pt.x;
            let y = info.pt.y;

            if shared.picking_active.load(Ordering::Acquire) {
                if wp == WM_LBUTTONDOWN {
                    shared.picking_active.store(false, Ordering::Release);
                    shared.suppress_pick_l_up.store(true, Ordering::Release);
                    shared.notify(HookNotification::CoordPicked(Some((x, y))));
                    shared.sync_mouse_hook_demand();
                    return 1;
                }
                if wp == WM_RBUTTONDOWN {
                    shared.picking_active.store(false, Ordering::Release);
                    shared.suppress_pick_r_up.store(true, Ordering::Release);
                    shared.notify(HookNotification::CoordPicked(None));
                    shared.sync_mouse_hook_demand();
                    return 1;
                }
            }

            if wp == WM_LBUTTONUP && shared.suppress_pick_l_up.swap(false, Ordering::AcqRel) {
                return 1;
            }
            if wp == WM_RBUTTONUP && shared.suppress_pick_r_up.swap(false, Ordering::AcqRel) {
                return 1;
            }

            if shared.recording_active.load(Ordering::Acquire) {
                let now = shared.now_ns();
                let event = match wp {
                    WM_LBUTTONDOWN => Some(RawHookEvent::mouse(
                        RawHookEventKind::MouseDown,
                        now,
                        x,
                        y,
                        MouseButton::Left,
                        0,
                    )),
                    WM_LBUTTONUP => Some(RawHookEvent::mouse(
                        RawHookEventKind::MouseUp,
                        now,
                        x,
                        y,
                        MouseButton::Left,
                        0,
                    )),
                    WM_RBUTTONDOWN => Some(RawHookEvent::mouse(
                        RawHookEventKind::MouseDown,
                        now,
                        x,
                        y,
                        MouseButton::Right,
                        0,
                    )),
                    WM_RBUTTONUP => Some(RawHookEvent::mouse(
                        RawHookEventKind::MouseUp,
                        now,
                        x,
                        y,
                        MouseButton::Right,
                        0,
                    )),
                    WM_MBUTTONDOWN => Some(RawHookEvent::mouse(
                        RawHookEventKind::MouseDown,
                        now,
                        x,
                        y,
                        MouseButton::Middle,
                        0,
                    )),
                    WM_MBUTTONUP => Some(RawHookEvent::mouse(
                        RawHookEventKind::MouseUp,
                        now,
                        x,
                        y,
                        MouseButton::Middle,
                        0,
                    )),
                    WM_MOUSEMOVE => Some(RawHookEvent::mouse(
                        RawHookEventKind::MouseMove,
                        now,
                        x,
                        y,
                        MouseButton::Left,
                        0,
                    )),
                    WM_MOUSEWHEEL => {
                        let delta = ((info.mouseData >> 16) as u16 as i16) as i32;
                        Some(RawHookEvent::mouse(
                            RawHookEventKind::MouseScroll,
                            now,
                            x,
                            y,
                            MouseButton::Left,
                            delta,
                        ))
                    }
                    _ => None,
                };
                if let Some(ev) = event {
                    (shared.on_record)(ev);
                }
            }
        }
    }

    // SAFETY: Forwarding to the next hook in chain.
    unsafe { CallNextHookEx(std::ptr::null_mut(), n_code, w_param, l_param) }
}
