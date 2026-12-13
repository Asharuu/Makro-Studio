//! Auto Clicker engine supporting interval, random offset, click types, and targets.

use crate::core::models::{AutoClickConfig, ClickType, CursorMode, RepeatMode};
use crate::core::player::{HighResolutionTimer, interruptible_sleep};
use crate::core::win32_input::InputSender;
use rand::Rng;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::thread::{self, JoinHandle};

#[derive(Debug, Clone)]
pub enum AutoClickEvent {
    Tick(u64),
    Finished,
}

pub struct AutoClickerEngine {
    sender: Arc<dyn InputSender>,
    stop_flag: Arc<AtomicBool>,
    running: Arc<AtomicBool>,
    thread: Mutex<Option<JoinHandle<()>>>,
}

impl AutoClickerEngine {
    pub fn new(sender: Arc<dyn InputSender>) -> Self {
        Self {
            sender,
            stop_flag: Arc::new(AtomicBool::new(false)),
            running: Arc::new(AtomicBool::new(false)),
            thread: Mutex::new(None),
        }
    }

    pub fn is_running(&self) -> bool {
        self.running.load(Ordering::Acquire)
    }

    pub fn start(
        &self,
        config: AutoClickConfig,
        on_event: impl Fn(AutoClickEvent) + Send + Sync + 'static,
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

        let handle = thread::Builder::new()
            .name("AutoClickerThread".to_string())
            .spawn(move || {
                run_autoclicker(sender, stop_flag, config, &on_event);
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

impl Drop for AutoClickerEngine {
    fn drop(&mut self) {
        self.stop();
    }
}

fn run_autoclicker(
    sender: Arc<dyn InputSender>,
    stop_flag: Arc<AtomicBool>,
    config: AutoClickConfig,
    on_event: &(dyn Fn(AutoClickEvent) + Send + Sync),
) {
    let mut clicks_done = 0u64;
    let click_count = match config.click_type {
        ClickType::Single => 1,
        ClickType::Double => 2,
    };
    let base_ms = config.base_interval_ms() as i64;
    let pos = match config.cursor_mode {
        CursorMode::Fixed => Some((config.fixed_x, config.fixed_y)),
        CursorMode::Current => None,
    };
    let mut rng = rand::rng();

    {
        let _timer = HighResolutionTimer::new(1);
        while !stop_flag.load(Ordering::Acquire) {
            sender.mouse_click(config.button, click_count, pos);
            clicks_done += 1;
            on_event(AutoClickEvent::Tick(clicks_done));

            if config.repeat_mode == RepeatMode::Count
                && clicks_done >= u64::from(config.repeat_count)
            {
                break;
            }

            let delay_ms = if config.random_offset_ms > 0 {
                let off = i64::from(config.random_offset_ms);
                let jitter = rng.random_range(-off..=off);
                (base_ms + jitter).max(1) as f64
            } else {
                base_ms as f64
            };

            if !interruptible_sleep(&stop_flag, delay_ms) {
                break;
            }
        }
    }

    on_event(AutoClickEvent::Finished);
}
