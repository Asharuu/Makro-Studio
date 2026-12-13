//! Domain models and JSON-compatible configuration schemas for Makro Studio.

use serde::{Deserialize, Serialize};
use std::collections::HashSet;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum StepType {
    MouseMove,
    MouseDown,
    MouseUp,
    MouseClick,
    MouseScroll,
    KeyDown,
    KeyUp,
    KeyPress,
    Delay,
}

impl StepType {
    pub const ALL_DISPLAY: &'static [(&'static str, StepType)] = &[
        ("Mouse Click", StepType::MouseClick),
        ("Mouse Move", StepType::MouseMove),
        ("Mouse Down", StepType::MouseDown),
        ("Mouse Up", StepType::MouseUp),
        ("Mouse Scroll", StepType::MouseScroll),
        ("Key Press (Combo)", StepType::KeyPress),
        ("Key Down", StepType::KeyDown),
        ("Key Up", StepType::KeyUp),
        ("Wait / Delay", StepType::Delay),
    ];

    pub fn summary_label(self) -> &'static str {
        match self {
            StepType::MouseMove => "Mouse Move",
            StepType::MouseDown => "Mouse Down",
            StepType::MouseUp => "Mouse Up",
            StepType::MouseClick => "Mouse Click",
            StepType::MouseScroll => "Mouse Scroll",
            StepType::KeyDown => "Key Down",
            StepType::KeyUp => "Key Up",
            StepType::KeyPress => "Key Press",
            StepType::Delay => "Wait / Delay",
        }
    }

    pub fn has_button(self) -> bool {
        matches!(
            self,
            StepType::MouseClick | StepType::MouseDown | StepType::MouseUp
        )
    }

    pub fn has_coords(self) -> bool {
        matches!(
            self,
            StepType::MouseMove
                | StepType::MouseDown
                | StepType::MouseUp
                | StepType::MouseClick
                | StepType::MouseScroll
        )
    }

    pub fn has_key(self) -> bool {
        matches!(self, StepType::KeyPress | StepType::KeyDown | StepType::KeyUp)
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash, Serialize, Deserialize, Default)]
#[serde(rename_all = "snake_case")]
pub enum MouseButton {
    #[default]
    Left,
    Right,
    Middle,
}

impl MouseButton {
    pub fn label(self) -> &'static str {
        match self {
            MouseButton::Left => "Left",
            MouseButton::Right => "Right",
            MouseButton::Middle => "Middle",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, Default)]
#[serde(rename_all = "snake_case")]
pub enum ClickType {
    #[default]
    Single,
    Double,
}

impl ClickType {
    pub fn label(self) -> &'static str {
        match self {
            ClickType::Single => "Single",
            ClickType::Double => "Double",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, Default)]
#[serde(rename_all = "snake_case")]
pub enum RepeatMode {
    Count,
    #[default]
    UntilStopped,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, Default)]
#[serde(rename_all = "snake_case")]
pub enum CursorMode {
    #[default]
    Current,
    Fixed,
}

fn default_click_count() -> u32 {
    1
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct MacroStep {
    #[serde(rename = "type")]
    pub step_type: StepType,
    #[serde(default)]
    pub delay_ms: u32,
    #[serde(default)]
    pub x: i32,
    #[serde(default)]
    pub y: i32,
    #[serde(default)]
    pub button: MouseButton,
    #[serde(default = "default_click_count")]
    pub click_count: u32,
    #[serde(default)]
    pub scroll_delta: i32,
    #[serde(default)]
    pub vk_code: u32,
    #[serde(default)]
    pub scan_code: u32,
    #[serde(default)]
    pub key_name: String,
    #[serde(default)]
    pub extended: bool,
    #[serde(default)]
    pub modifiers: Vec<String>,
}

impl MacroStep {
    pub fn new(step_type: StepType) -> Self {
        Self {
            step_type,
            delay_ms: 0,
            x: 0,
            y: 0,
            button: MouseButton::Left,
            click_count: 1,
            scroll_delta: 0,
            vk_code: 0,
            scan_code: 0,
            key_name: String::new(),
            extended: false,
            modifiers: Vec::new(),
        }
    }

    pub fn summary_label(&self) -> &'static str {
        self.step_type.summary_label()
    }

    pub fn detail_text(&self) -> String {
        match self.step_type {
            StepType::MouseMove => "Move cursor".to_string(),
            StepType::MouseDown | StepType::MouseUp => {
                format!("{} button", self.button.label())
            }
            StepType::MouseClick => {
                let kind = if self.click_count >= 2 {
                    "Double"
                } else {
                    "Single"
                };
                format!("{} ({kind})", self.button.label())
            }
            StepType::MouseScroll => {
                let direction = if self.scroll_delta >= 0 { "Up" } else { "Down" };
                format!("Wheel {direction} ({:+})", self.scroll_delta)
            }
            StepType::KeyDown | StepType::KeyUp => {
                if self.key_name.is_empty() {
                    format!("VK 0x{:02X}", self.vk_code)
                } else {
                    self.key_name.clone()
                }
            }
            StepType::KeyPress => {
                let mut parts = self.modifiers.clone();
                if self.key_name.is_empty() {
                    parts.push(format!("VK 0x{:02X}", self.vk_code));
                } else {
                    parts.push(self.key_name.clone());
                }
                parts.join("+")
            }
            StepType::Delay => format!("Pause {} ms", self.delay_ms),
        }
    }

    pub fn coord_text(&self) -> String {
        if self.step_type.has_coords() {
            format!("{}, {}", self.x, self.y)
        } else {
            "-".to_string()
        }
    }
}

fn default_speed() -> f64 {
    1.0
}

fn default_repeat_mode_count() -> RepeatMode {
    RepeatMode::Count
}

fn default_repeat_count_one() -> u32 {
    1
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct PlaybackOptions {
    #[serde(default = "default_speed")]
    pub speed_multiplier: f64,
    #[serde(default = "default_repeat_mode_count")]
    pub repeat_mode: RepeatMode,
    #[serde(default = "default_repeat_count_one")]
    pub repeat_count: u32,
    #[serde(default)]
    pub loop_delay_ms: u32,
    #[serde(default)]
    pub use_scan_code: bool,
}

impl Default for PlaybackOptions {
    fn default() -> Self {
        Self {
            speed_multiplier: 1.0,
            repeat_mode: RepeatMode::Count,
            repeat_count: 1,
            loop_delay_ms: 0,
            use_scan_code: false,
        }
    }
}

impl PlaybackOptions {
    pub fn sanitized(mut self) -> Self {
        self.speed_multiplier = self.speed_multiplier.clamp(0.1, 10.0);
        self.repeat_count = self.repeat_count.max(1);
        self
    }
}

fn default_doc_version() -> u32 {
    1
}

fn default_doc_name() -> String {
    "Untitled Macro".to_string()
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct MacroDocument {
    #[serde(default = "default_doc_version")]
    pub version: u32,
    #[serde(default = "default_doc_name")]
    pub name: String,
    #[serde(default)]
    pub playback: PlaybackOptions,
    #[serde(default)]
    pub steps: Vec<MacroStep>,
}

impl Default for MacroDocument {
    fn default() -> Self {
        Self {
            version: 1,
            name: "Untitled Macro".to_string(),
            playback: PlaybackOptions::default(),
            steps: Vec::new(),
        }
    }
}

fn default_ac_ms() -> u32 {
    100
}

fn default_ac_repeat_count() -> u32 {
    10
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct AutoClickConfig {
    #[serde(default)]
    pub hours: u32,
    #[serde(default)]
    pub minutes: u32,
    #[serde(default)]
    pub seconds: u32,
    #[serde(default = "default_ac_ms")]
    pub milliseconds: u32,
    #[serde(default)]
    pub random_offset_ms: u32,
    #[serde(default)]
    pub button: MouseButton,
    #[serde(default)]
    pub click_type: ClickType,
    #[serde(default)]
    pub repeat_mode: RepeatMode,
    #[serde(default = "default_ac_repeat_count")]
    pub repeat_count: u32,
    #[serde(default)]
    pub cursor_mode: CursorMode,
    #[serde(default)]
    pub fixed_x: i32,
    #[serde(default)]
    pub fixed_y: i32,
}

impl Default for AutoClickConfig {
    fn default() -> Self {
        Self {
            hours: 0,
            minutes: 0,
            seconds: 0,
            milliseconds: 100,
            random_offset_ms: 0,
            button: MouseButton::Left,
            click_type: ClickType::Single,
            repeat_mode: RepeatMode::UntilStopped,
            repeat_count: 10,
            cursor_mode: CursorMode::Current,
            fixed_x: 0,
            fixed_y: 0,
        }
    }
}

impl AutoClickConfig {
    pub fn base_interval_ms(&self) -> u64 {
        let total = u64::from(self.hours) * 3_600_000
            + u64::from(self.minutes) * 60_000
            + u64::from(self.seconds) * 1_000
            + u64::from(self.milliseconds);
        total.max(1)
    }
}

pub const MODIFIER_ORDER: &[&str] = &["Ctrl", "Shift", "Alt", "Win"];

#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct HotkeyBinding {
    pub vk_code: u32,
    #[serde(default)]
    pub modifiers: Vec<String>,
}

impl HotkeyBinding {
    pub fn new(vk_code: u32, modifiers: Vec<String>) -> Self {
        let mut binding = Self { vk_code, modifiers };
        binding.modifiers = binding.canonical_modifiers();
        binding
    }

    pub fn canonical_modifiers(&self) -> Vec<String> {
        let mod_set: HashSet<&str> = self.modifiers.iter().map(String::as_str).collect();
        MODIFIER_ORDER
            .iter()
            .filter(|m| mod_set.contains(**m))
            .map(|m| (*m).to_string())
            .collect()
    }
}

fn default_hk_ac() -> HotkeyBinding {
    HotkeyBinding::new(0x75, vec![]) // F6
}
fn default_hk_rec() -> HotkeyBinding {
    HotkeyBinding::new(0x76, vec![]) // F7
}
fn default_hk_play() -> HotkeyBinding {
    HotkeyBinding::new(0x77, vec![]) // F8
}
fn default_hk_stop() -> HotkeyBinding {
    HotkeyBinding::new(0x78, vec![]) // F9
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct HotkeyConfig {
    #[serde(default = "default_hk_ac")]
    pub autoclicker_toggle: HotkeyBinding,
    #[serde(default = "default_hk_rec")]
    pub record_toggle: HotkeyBinding,
    #[serde(default = "default_hk_play")]
    pub playback_toggle: HotkeyBinding,
    #[serde(default = "default_hk_stop")]
    pub emergency_stop: HotkeyBinding,
}

impl Default for HotkeyConfig {
    fn default() -> Self {
        Self {
            autoclicker_toggle: default_hk_ac(),
            record_toggle: default_hk_rec(),
            playback_toggle: default_hk_play(),
            emergency_stop: default_hk_stop(),
        }
    }
}

fn default_move_interval_ms() -> u32 {
    25
}

fn default_move_min_distance() -> u32 {
    4
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct AppConfig {
    #[serde(default)]
    pub always_on_top: bool,
    #[serde(default)]
    pub minimize_to_tray: bool,
    #[serde(default)]
    pub record_mouse_move: bool,
    #[serde(default = "default_move_interval_ms")]
    pub mouse_move_interval_ms: u32,
    #[serde(default = "default_move_min_distance")]
    pub mouse_move_min_distance: u32,
    #[serde(default)]
    pub autoclick: AutoClickConfig,
    #[serde(default)]
    pub hotkeys: HotkeyConfig,
    #[serde(default)]
    pub last_macro_dir: String,
    #[serde(default)]
    pub last_macro_path: String,
    #[serde(default)]
    pub auto_save_after_record: bool,
}

impl Default for AppConfig {
    fn default() -> Self {
        Self {
            always_on_top: false,
            minimize_to_tray: false,
            record_mouse_move: false,
            mouse_move_interval_ms: 25,
            mouse_move_min_distance: 4,
            autoclick: AutoClickConfig::default(),
            hotkeys: HotkeyConfig::default(),
            last_macro_dir: String::new(),
            last_macro_path: String::new(),
            auto_save_after_record: false,
        }
    }
}

impl AppConfig {
    pub fn sanitized(mut self) -> Self {
        self.mouse_move_interval_ms = self.mouse_move_interval_ms.clamp(5, 500);
        self.mouse_move_min_distance = self.mouse_move_min_distance.clamp(1, 100);
        self.autoclick.repeat_count = self.autoclick.repeat_count.max(1);
        self
    }
}
