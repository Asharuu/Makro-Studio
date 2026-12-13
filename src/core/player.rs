//! Macro playback engine with speed scaling, looping, and anti-stuck-key cleanup.

use crate::core::keys::{get_scan_code, is_extended_vk, modifier_group_to_vk};
use crate::core::models::{MacroStep, MouseButton, PlaybackOptions, RepeatMode, StepType};
use crate::core::win32_input::InputSender;
use std::collections::{HashMap, HashSet};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::thread::{self, JoinHandle};
use std::time::{Duration, Instant};

/// RAII guard requesting 1 ms Windows multimedia timer resolution while active.
pub struct HighResolutionTimer {
    period_ms: u32,
    enabled: bool,
}

impl HighResolutionTimer {
    pub fn new(period_ms: u32) -> Self {
        #[cfg(windows)]
        let enabled = {
            // SAFETY: timeBeginPeriod is a standard WinMM timer call paired with timeEndPeriod in Drop.
            unsafe { windows_sys::Win32::Media::timeBeginPeriod(period_ms) == 0 }
        };
        #[cfg(not(windows))]
        let enabled = false;
        Self { period_ms, enabled }
    }
}

impl Drop for HighResolutionTimer {
    fn drop(&mut self) {
        #[cfg(windows)]
        if self.enabled {
            // SAFETY: Matches the successful timeBeginPeriod call in `new`.
            unsafe {
                windows_sys::Win32::Media::timeEndPeriod(self.period_ms);
            }
        }
    }
}

/// Wait for `delay_ms` unless `stop_flag` becomes true. Returns `false` if interrupted.
pub fn interruptible_sleep(stop_flag: &AtomicBool, delay_ms: f64) -> bool {
    if delay_ms <= 0.0 {
        return !stop_flag.load(Ordering::Acquire);
    }

    let target = Instant::now() + Duration::from_secs_f64(delay_ms / 1000.0);
    while !stop_flag.load(Ordering::Acquire) {
        let now = Instant::now();
        if now >= target {
            return true;
        }
        let remaining = target.saturating_duration_since(now);
        if remaining > Duration::from_millis(18) {
            let chunk = remaining
                .saturating_sub(Duration::from_millis(16))
                .min(Duration::from_millis(25));
            thread::sleep(chunk);
        } else if remaining > Duration::from_millis(2) {
            thread::sleep(Duration::from_millis(1));
        } else {
            while !stop_flag.load(Ordering::Acquire) && Instant::now() < target {
                std::hint::spin_loop();
            }
            return !stop_flag.load(Ordering::Acquire);
        }
    }
    false
}

#[derive(Debug, Clone)]
pub enum PlaybackEvent {
    Progress {
        loop_idx: u32,
        step_idx: usize,
        total_steps: usize,
    },
    Finished {
        completed_normally: bool,
    },
}

pub struct MacroPlayer {
    sender: Arc<dyn InputSender>,
    stop_flag: Arc<AtomicBool>,
    running: Arc<AtomicBool>,
    thread: Mutex<Option<JoinHandle<()>>>,
}

impl MacroPlayer {
    pub fn new(sender: Arc<dyn InputSender>) -> Self {
        Self {
            sender,
            stop_flag: Arc::new(AtomicBool::new(false)),
            running: Arc::new(AtomicBool::new(false)),
            thread: Mutex::new(None),
        }
    }

    pub fn is_playing(&self) -> bool {
        self.running.load(Ordering::Acquire)
    }

    pub fn start(
        &self,
        steps: Vec<MacroStep>,
        options: PlaybackOptions,
        on_event: impl Fn(PlaybackEvent) + Send + Sync + 'static,
    ) {
        let Ok(mut guard) = self.thread.lock() else {
            return;
        };
        if self.running.load(Ordering::Acquire) {
            return;
        }
        if let Some(prev) = guard.take() {
            let _ = prev.join();
        }

        self.stop_flag.store(false, Ordering::Release);
        self.running.store(true, Ordering::Release);

        let sender = Arc::clone(&self.sender);
        let stop_flag = Arc::clone(&self.stop_flag);
        let running = Arc::clone(&self.running);
        let options = options.sanitized();

        let handle = thread::Builder::new()
            .name("MacroPlayerThread".to_string())
            .spawn(move || {
                run_playback(sender, stop_flag, steps, options, &on_event);
                running.store(false, Ordering::Release);
            })
            .ok();

        *guard = handle;
    }

    pub fn stop(&self) {
        self.stop_flag.store(true, Ordering::Release);
        if let Ok(mut guard) = self.thread.lock()
            && let Some(handle) = guard.take()
        {
            let _ = handle.join();
        }
        self.running.store(false, Ordering::Release);
    }
}

impl Drop for MacroPlayer {
    fn drop(&mut self) {
        self.stop();
    }
}

fn run_playback(
    sender: Arc<dyn InputSender>,
    stop_flag: Arc<AtomicBool>,
    steps: Vec<MacroStep>,
    options: PlaybackOptions,
    on_event: &(dyn Fn(PlaybackEvent) + Send + Sync),
) {
    if steps.is_empty() {
        on_event(PlaybackEvent::Finished {
            completed_normally: false,
        });
        return;
    }

    let mut held_keys: HashMap<u32, (u32, bool)> = HashMap::new();
    let mut held_buttons: HashSet<MouseButton> = HashSet::new();
    let mut completed_normally = true;
    let speed = options.speed_multiplier.max(0.1);
    let mut loop_idx = 0u32;

    {
        let _timer = HighResolutionTimer::new(1);
        while !stop_flag.load(Ordering::Acquire) {
            loop_idx += 1;
            for (step_idx, step) in steps.iter().enumerate() {
                if stop_flag.load(Ordering::Acquire) {
                    completed_normally = false;
                    break;
                }

                if step.delay_ms > 0 {
                    let scaled_delay = f64::from(step.delay_ms) / speed;
                    if !interruptible_sleep(&stop_flag, scaled_delay) {
                        completed_normally = false;
                        break;
                    }
                }

                on_event(PlaybackEvent::Progress {
                    loop_idx,
                    step_idx,
                    total_steps: steps.len(),
                });

                execute_step(
                    sender.as_ref(),
                    &stop_flag,
                    step,
                    &options,
                    &mut held_keys,
                    &mut held_buttons,
                );
            }

            if !completed_normally || stop_flag.load(Ordering::Acquire) {
                completed_normally = false;
                break;
            }

            if options.repeat_mode == RepeatMode::Count && loop_idx >= options.repeat_count {
                break;
            }

            if options.loop_delay_ms > 0
                && !interruptible_sleep(&stop_flag, f64::from(options.loop_delay_ms))
            {
                completed_normally = false;
                break;
            }
        }
    }

    release_all_held(
        sender.as_ref(),
        &mut held_keys,
        &mut held_buttons,
        options.use_scan_code,
    );
    on_event(PlaybackEvent::Finished { completed_normally });
}

fn execute_step(
    sender: &dyn InputSender,
    stop_flag: &AtomicBool,
    step: &MacroStep,
    options: &PlaybackOptions,
    held_keys: &mut HashMap<u32, (u32, bool)>,
    held_buttons: &mut HashSet<MouseButton>,
) {
    match step.step_type {
        StepType::Delay => {}
        StepType::MouseMove => sender.move_mouse(step.x, step.y),
        StepType::MouseDown => {
            held_buttons.insert(step.button);
            sender.mouse_down(step.button, Some((step.x, step.y)));
        }
        StepType::MouseUp => {
            held_buttons.remove(&step.button);
            sender.mouse_up(step.button, Some((step.x, step.y)));
        }
        StepType::MouseClick => {
            sender.mouse_click(step.button, step.click_count, Some((step.x, step.y)));
        }
        StepType::MouseScroll => {
            sender.mouse_scroll(step.scroll_delta, Some((step.x, step.y)));
        }
        StepType::KeyDown => {
            if step.vk_code > 0 {
                held_keys.insert(step.vk_code, (step.scan_code, step.extended));
                sender.key_down(
                    step.vk_code,
                    step.scan_code,
                    Some(step.extended),
                    options.use_scan_code,
                );
            }
        }
        StepType::KeyUp => {
            if step.vk_code > 0 {
                held_keys.remove(&step.vk_code);
                sender.key_up(
                    step.vk_code,
                    step.scan_code,
                    Some(step.extended),
                    options.use_scan_code,
                );
            }
        }
        StepType::KeyPress => {
            let mut mod_vks = Vec::new();
            for mod_name in &step.modifiers {
                if let Some(mvk) = modifier_group_to_vk(mod_name) {
                    mod_vks.push(mvk);
                    let mscan = get_scan_code(mvk);
                    let mext = is_extended_vk(mvk);
                    held_keys.insert(mvk, (mscan, mext));
                    sender.key_down(mvk, mscan, Some(mext), options.use_scan_code);
                }
            }

            if step.vk_code > 0 {
                held_keys.insert(step.vk_code, (step.scan_code, step.extended));
                sender.key_down(
                    step.vk_code,
                    step.scan_code,
                    Some(step.extended),
                    options.use_scan_code,
                );
                interruptible_sleep(stop_flag, 15.0);
                held_keys.remove(&step.vk_code);
                sender.key_up(
                    step.vk_code,
                    step.scan_code,
                    Some(step.extended),
                    options.use_scan_code,
                );
            }

            for mvk in mod_vks.into_iter().rev() {
                let (mscan, mext) = held_keys
                    .remove(&mvk)
                    .unwrap_or_else(|| (get_scan_code(mvk), is_extended_vk(mvk)));
                sender.key_up(mvk, mscan, Some(mext), options.use_scan_code);
            }
        }
    }
}

fn release_all_held(
    sender: &dyn InputSender,
    held_keys: &mut HashMap<u32, (u32, bool)>,
    held_buttons: &mut HashSet<MouseButton>,
    use_scan_code: bool,
) {
    for button in held_buttons.drain() {
        sender.mouse_up(button, None);
    }
    for (vk_code, (scan_code, extended)) in held_keys.drain() {
        sender.key_up(vk_code, scan_code, Some(extended), use_scan_code);
    }
}
