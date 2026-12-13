//! Macro event recorder converting low-level Win32 hook events into MacroStep items.

use crate::core::keys::vk_to_name;
use crate::core::models::{MacroStep, MouseButton, StepType};
use crate::core::win32_hooks::{RawHookEvent, RawHookEventKind};
use std::collections::{BTreeSet, HashMap};
use std::sync::Mutex;

pub const DRAG_THRESHOLD_PX: i32 = 4;
pub const DRAG_MOVE_INTERVAL_MS: u32 = 16;
pub const DRAG_MOVE_MIN_DISTANCE: i32 = 3;

#[derive(Default)]
struct RecorderInner {
    recording: bool,
    record_mouse_move: bool,
    move_interval_ms: u32,
    move_min_distance: i32,
    steps: Vec<MacroStep>,
    last_event_ns: u64,
    last_move_ns: u64,
    last_move_pos: Option<(i32, i32)>,
    pressed_vks: HashMap<u32, (u32, bool)>,
    pressed_buttons: BTreeSet<MouseButton>,
    drag_origin: Option<(i32, i32)>,
    is_dragging: bool,
}

pub struct MacroRecorder {
    inner: Mutex<RecorderInner>,
}

impl Default for MacroRecorder {
    fn default() -> Self {
        Self::new()
    }
}

impl MacroRecorder {
    pub fn new() -> Self {
        Self {
            inner: Mutex::new(RecorderInner {
                move_interval_ms: 25,
                move_min_distance: 4,
                ..Default::default()
            }),
        }
    }

    pub fn is_recording(&self) -> bool {
        self.inner.lock().map(|g| g.recording).unwrap_or(false)
    }

    pub fn start(&self, record_mouse_move: bool, move_interval_ms: u32, move_min_distance: u32) {
        if let Ok(mut g) = self.inner.lock() {
            g.recording = true;
            g.record_mouse_move = record_mouse_move;
            g.move_interval_ms = move_interval_ms.max(5);
            g.move_min_distance = move_min_distance.max(1) as i32;
            g.steps.clear();
            g.last_event_ns = 0;
            g.last_move_ns = 0;
            g.last_move_pos = None;
            g.pressed_vks.clear();
            g.pressed_buttons.clear();
            g.drag_origin = None;
            g.is_dragging = false;
        }
    }

    pub fn stop(&self) -> Vec<MacroStep> {
        let Ok(mut g) = self.inner.lock() else {
            return Vec::new();
        };
        if !g.recording {
            return g.steps.clone();
        }
        g.recording = false;

        let (x, y) = g.last_move_pos.unwrap_or((0, 0));
        let dangling_buttons: Vec<MouseButton> = g.pressed_buttons.iter().copied().collect();
        for button in dangling_buttons {
            let mut step = MacroStep::new(StepType::MouseUp);
            step.delay_ms = 10;
            step.x = x;
            step.y = y;
            step.button = button;
            g.steps.push(step);
        }
        g.pressed_buttons.clear();
        g.drag_origin = None;
        g.is_dragging = false;

        let dangling_keys: Vec<(u32, (u32, bool))> = g.pressed_vks.drain().collect();
        for (vk_code, (scan_code, extended)) in dangling_keys {
            let mut step = MacroStep::new(StepType::KeyUp);
            step.delay_ms = 10;
            step.vk_code = vk_code;
            step.scan_code = scan_code;
            step.key_name = vk_to_name(vk_code);
            step.extended = extended;
            g.steps.push(step);
        }

        g.steps.clone()
    }

    pub fn step_count(&self) -> usize {
        self.inner.lock().map(|g| g.steps.len()).unwrap_or(0)
    }

    pub fn snapshot_steps(&self) -> Vec<MacroStep> {
        self.inner
            .lock()
            .map(|g| g.steps.clone())
            .unwrap_or_default()
    }

    pub fn handle_raw_event(&self, event: &RawHookEvent) -> Option<MacroStep> {
        if event.is_injected_self {
            return None;
        }
        let mut g = self.inner.lock().ok()?;
        if !g.recording {
            return None;
        }

        let new_steps = convert_event_locked(&mut g, event);
        if new_steps.is_empty() {
            return None;
        }
        g.steps.extend(new_steps.iter().cloned());
        g.last_event_ns = event.timestamp_ns;
        new_steps.into_iter().last()
    }
}

fn compute_delay_ms(g: &RecorderInner, timestamp_ns: u64) -> u32 {
    if g.steps.is_empty() || timestamp_ns <= g.last_event_ns {
        return 0;
    }
    let diff_ns = timestamp_ns - g.last_event_ns;
    ((diff_ns as f64) / 1_000_000.0).round() as u32
}

fn convert_event_locked(g: &mut RecorderInner, event: &RawHookEvent) -> Vec<MacroStep> {
    let delay_ms = compute_delay_ms(g, event.timestamp_ns);

    match event.kind {
        RawHookEventKind::MouseMove => {
            let dragging_now = !g.pressed_buttons.is_empty();
            if !g.record_mouse_move && !dragging_now {
                return Vec::new();
            }

            if dragging_now && !g.record_mouse_move && !g.is_dragging {
                let Some((ox, oy)) = g.drag_origin else {
                    g.drag_origin = Some((event.x, event.y));
                    return Vec::new();
                };
                if (event.x - ox).abs() < DRAG_THRESHOLD_PX
                    && (event.y - oy).abs() < DRAG_THRESHOLD_PX
                {
                    return Vec::new();
                }
                g.is_dragging = true;
            }

            let interval_limit = if dragging_now {
                g.move_interval_ms.min(DRAG_MOVE_INTERVAL_MS)
            } else {
                g.move_interval_ms
            };
            let dist_limit = if dragging_now {
                g.move_min_distance.min(DRAG_MOVE_MIN_DISTANCE)
            } else {
                g.move_min_distance
            };

            if let Some((lx, ly)) = g.last_move_pos {
                let dx = (event.x - lx).abs();
                let dy = (event.y - ly).abs();
                if dx == 0 && dy == 0 {
                    return Vec::new();
                }
                let move_elapsed_ms =
                    event.timestamp_ns.saturating_sub(g.last_move_ns) as f64 / 1_000_000.0;
                if move_elapsed_ms < f64::from(interval_limit) && (dx + dy) < dist_limit {
                    return Vec::new();
                }
            }

            g.last_move_ns = event.timestamp_ns;
            g.last_move_pos = Some((event.x, event.y));
            let mut step = MacroStep::new(StepType::MouseMove);
            step.delay_ms = delay_ms;
            step.x = event.x;
            step.y = event.y;
            vec![step]
        }

        RawHookEventKind::MouseDown => {
            let was_empty = g.pressed_buttons.is_empty();
            g.pressed_buttons.insert(event.button);
            g.last_move_pos = Some((event.x, event.y));
            g.last_move_ns = event.timestamp_ns;
            if was_empty {
                g.drag_origin = Some((event.x, event.y));
                g.is_dragging = false;
            }
            let mut step = MacroStep::new(StepType::MouseDown);
            step.delay_ms = delay_ms;
            step.x = event.x;
            step.y = event.y;
            step.button = event.button;
            vec![step]
        }

        RawHookEventKind::MouseUp => {
            if !g.pressed_buttons.contains(&event.button) {
                return Vec::new();
            }
            let mut emitted = Vec::new();
            let moved_from_origin = g.drag_origin.is_some_and(|(ox, oy)| {
                (event.x - ox).abs() >= DRAG_THRESHOLD_PX
                    || (event.y - oy).abs() >= DRAG_THRESHOLD_PX
            });

            let release_delay = if (g.is_dragging || moved_from_origin)
                && g.last_move_pos != Some((event.x, event.y))
            {
                let mut mv = MacroStep::new(StepType::MouseMove);
                mv.delay_ms = delay_ms;
                mv.x = event.x;
                mv.y = event.y;
                emitted.push(mv);
                10
            } else {
                delay_ms
            };

            g.pressed_buttons.remove(&event.button);
            if g.pressed_buttons.is_empty() {
                g.drag_origin = None;
                g.is_dragging = false;
            }
            g.last_move_pos = Some((event.x, event.y));

            let mut up = MacroStep::new(StepType::MouseUp);
            up.delay_ms = release_delay;
            up.x = event.x;
            up.y = event.y;
            up.button = event.button;
            emitted.push(up);
            emitted
        }

        RawHookEventKind::MouseScroll => {
            g.last_move_pos = Some((event.x, event.y));
            let mut step = MacroStep::new(StepType::MouseScroll);
            step.delay_ms = delay_ms;
            step.x = event.x;
            step.y = event.y;
            step.scroll_delta = event.scroll_delta;
            vec![step]
        }

        RawHookEventKind::KeyDown => {
            if g.pressed_vks.contains_key(&event.vk_code) {
                return Vec::new();
            }
            g.pressed_vks
                .insert(event.vk_code, (event.scan_code, event.extended));
            let mut step = MacroStep::new(StepType::KeyDown);
            step.delay_ms = delay_ms;
            step.vk_code = event.vk_code;
            step.scan_code = event.scan_code;
            step.key_name = vk_to_name(event.vk_code);
            step.extended = event.extended;
            vec![step]
        }

        RawHookEventKind::KeyUp => {
            if !g.pressed_vks.contains_key(&event.vk_code) {
                return Vec::new();
            }
            g.pressed_vks.remove(&event.vk_code);
            let mut step = MacroStep::new(StepType::KeyUp);
            step.delay_ms = delay_ms;
            step.vk_code = event.vk_code;
            step.scan_code = event.scan_code;
            step.key_name = vk_to_name(event.vk_code);
            step.extended = event.extended;
            vec![step]
        }
    }
}
