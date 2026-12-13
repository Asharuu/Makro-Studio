use makro_studio::core::autoclicker::{AutoClickEvent, AutoClickerEngine};
use makro_studio::core::keys::{format_hotkey, is_extended_vk, name_to_vk, vk_to_name};
use makro_studio::core::models::{
    AppConfig, AutoClickConfig, ClickType, CursorMode, HotkeyBinding, MacroDocument, MacroStep,
    MouseButton, PlaybackOptions, RepeatMode, StepType,
};
use makro_studio::core::player::{MacroPlayer, PlaybackEvent};
use makro_studio::core::recorder::MacroRecorder;
use makro_studio::core::storage::{load_config, load_macro, sanitize_macro_filename, save_macro};
use makro_studio::core::win32_hooks::{HotkeyMatcher, RawHookEvent, RawHookEventKind};
use makro_studio::core::win32_input::{InputSender, normalize_virtual_screen_coords};
use std::collections::HashMap;
use std::path::Path;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

#[derive(Default)]
struct FakeSender {
    log: Mutex<Vec<String>>,
}

impl FakeSender {
    fn events(&self) -> Vec<String> {
        self.log.lock().unwrap().clone()
    }
}

impl InputSender for FakeSender {
    fn get_cursor_pos(&self) -> (i32, i32) {
        (0, 0)
    }
    fn move_mouse(&self, x: i32, y: i32) {
        self.log.lock().unwrap().push(format!("move:{x},{y}"));
    }
    fn mouse_down(&self, button: MouseButton, pos: Option<(i32, i32)>) {
        self.log
            .lock()
            .unwrap()
            .push(format!("mdown:{:?}:{pos:?}", button));
    }
    fn mouse_up(&self, button: MouseButton, pos: Option<(i32, i32)>) {
        self.log
            .lock()
            .unwrap()
            .push(format!("mup:{:?}:{pos:?}", button));
    }
    fn mouse_click(&self, button: MouseButton, click_count: u32, pos: Option<(i32, i32)>) {
        self.log
            .lock()
            .unwrap()
            .push(format!("mclick:{:?}:{click_count}:{pos:?}", button));
    }
    fn mouse_scroll(&self, delta: i32, pos: Option<(i32, i32)>) {
        self.log
            .lock()
            .unwrap()
            .push(format!("mscroll:{delta}:{pos:?}"));
    }
    fn key_down(&self, vk_code: u32, _scan: u32, _ext: Option<bool>, _use_scan: bool) {
        self.log.lock().unwrap().push(format!("kdown:{vk_code}"));
    }
    fn key_up(&self, vk_code: u32, _scan: u32, _ext: Option<bool>, _use_scan: bool) {
        self.log.lock().unwrap().push(format!("kup:{vk_code}"));
    }
}

#[test]
fn keys_roundtrip_and_formatting() {
    assert_eq!(vk_to_name(0x75), "F6");
    assert_eq!(name_to_vk("F6"), 0x75);
    assert_eq!(name_to_vk("enter"), 0x0D);
    assert_eq!(name_to_vk("\\"), 0xDC);
    assert!(is_extended_vk(0x26)); // Up arrow
    assert!(!is_extended_vk(0x41)); // A

    let hk = HotkeyBinding::new(0x52, vec!["Shift".into(), "Ctrl".into()]);
    assert_eq!(format_hotkey(&hk), "Ctrl+Shift+R");
}

#[test]
fn sanitize_filename_handles_windows_chars() {
    assert_eq!(sanitize_macro_filename("Combo: A/B*C"), "Combo_ A_B_C.json");
    assert_eq!(sanitize_macro_filename("   "), "Untitled Macro.json");
    assert_eq!(sanitize_macro_filename("test.json"), "test.json");
}

#[test]
fn loads_existing_config_and_macros_from_disk() {
    let cfg_path = Path::new("makro_config.json");
    if cfg_path.exists() {
        let cfg: AppConfig = load_config(Some(cfg_path));
        assert_eq!(cfg.hotkeys.autoclicker_toggle.vk_code, 117);
        assert_eq!(cfg.autoclick.milliseconds, 100);
    }

    let sample = Path::new("macros/Kiri 3 Hit.json");
    if sample.exists() {
        let doc = load_macro(sample).expect("existing Python macro JSON should deserialize cleanly");
        assert!(!doc.steps.is_empty());
    }
}

#[test]
fn normalize_coords_maps_virtual_screen() {
    assert_eq!(normalize_virtual_screen_coords(0, 0, 0, 0, 1920, 1080), (0, 0));
    assert_eq!(
        normalize_virtual_screen_coords(1919, 1079, 0, 0, 1920, 1080),
        (65535, 65535)
    );
    assert_eq!(
        normalize_virtual_screen_coords(-1920, 0, -1920, 0, 3840, 1080),
        (0, 0)
    );
}

#[test]
fn hotkey_matcher_triggers_once_and_suppresses_repeats() {
    let mut matcher = HotkeyMatcher::new();
    let mut map = HashMap::new();
    map.insert(
        "record_toggle".to_string(),
        HotkeyBinding::new(0x76, vec!["Ctrl".into()]),
    );
    matcher.set_bindings(map);

    assert_eq!(matcher.process_key(0xA2, true, true), (None, false)); // LCtrl down
    assert_eq!(
        matcher.process_key(0x76, true, true),
        (Some("record_toggle".to_string()), true)
    );
    // Auto-repeat while held: suppressed, no duplicate trigger
    assert_eq!(matcher.process_key(0x76, true, true), (None, true));
    // Release F7: suppressed
    assert_eq!(matcher.process_key(0x76, false, true), (None, true));
    // Release LCtrl
    assert_eq!(matcher.process_key(0xA2, false, true), (None, false));
}

#[test]
fn recorder_captures_drag_and_balances_dangling_inputs() {
    let rec = MacroRecorder::new();
    rec.start(false, 25, 4);

    // Mouse down at (100, 100)
    rec.handle_raw_event(&RawHookEvent::mouse(
        RawHookEventKind::MouseDown,
        10_000_000,
        100,
        100,
        MouseButton::Left,
        0,
    ));
    // Tiny jitter (2px) ignored
    assert!(
        rec.handle_raw_event(&RawHookEvent::mouse(
            RawHookEventKind::MouseMove,
            20_000_000,
            102,
            101,
            MouseButton::Left,
            0,
        ))
        .is_none()
    );
    // Real drag past 4px threshold
    assert!(
        rec.handle_raw_event(&RawHookEvent::mouse(
            RawHookEventKind::MouseMove,
            40_000_000,
            120,
            130,
            MouseButton::Left,
            0,
        ))
        .is_some()
    );
    // Key down left dangling on stop
    rec.handle_raw_event(&RawHookEvent::key(
        RawHookEventKind::KeyDown,
        50_000_000,
        0x41,
        30,
        false,
    ));

    let steps = rec.stop();
    assert!(steps.iter().any(|s| s.step_type == StepType::MouseMove));
    assert!(steps.iter().any(|s| s.step_type == StepType::MouseUp));
    assert!(steps.iter().any(|s| s.step_type == StepType::KeyUp && s.vk_code == 0x41));
}

#[test]
fn player_executes_steps_and_releases_held_keys() {
    let sender = Arc::new(FakeSender::default());
    let player = MacroPlayer::new(sender.clone());

    let mut down = MacroStep::new(StepType::KeyDown);
    down.vk_code = 0x41;
    down.key_name = "A".to_string();

    let mut click = MacroStep::new(StepType::MouseClick);
    click.x = 50;
    click.y = 60;
    click.button = MouseButton::Right;

    let finished = Arc::new(Mutex::new(false));
    let fin_clone = Arc::clone(&finished);

    player.start(
        vec![down, click],
        PlaybackOptions {
            speed_multiplier: 1.0,
            repeat_mode: RepeatMode::Count,
            repeat_count: 1,
            loop_delay_ms: 0,
            use_scan_code: false,
        },
        move |ev| {
            if let PlaybackEvent::Finished { completed_normally } = ev {
                *fin_clone.lock().unwrap() = completed_normally;
            }
        },
    );

    let start = Instant::now();
    while player.is_playing() && start.elapsed() < Duration::from_secs(2) {
        std::thread::sleep(Duration::from_millis(10));
    }
    player.stop();

    assert!(*finished.lock().unwrap());
    let evs = sender.events();
    assert!(evs.contains(&"kdown:65".to_string()));
    assert!(evs.contains(&"kup:65".to_string())); // auto-released dangling key!
    assert!(evs.contains(&"mclick:Right:1:Some((50, 60))".to_string()));
}

#[test]
fn autoclicker_runs_exact_repeat_count() {
    let sender = Arc::new(FakeSender::default());
    let ac = AutoClickerEngine::new(sender.clone());
    let ticks = Arc::new(Mutex::new(0u64));
    let ticks_c = Arc::clone(&ticks);

    ac.start(
        AutoClickConfig {
            milliseconds: 1,
            button: MouseButton::Left,
            click_type: ClickType::Double,
            repeat_mode: RepeatMode::Count,
            repeat_count: 3,
            cursor_mode: CursorMode::Fixed,
            fixed_x: 10,
            fixed_y: 20,
            ..Default::default()
        },
        move |ev| {
            if let AutoClickEvent::Tick(n) = ev {
                *ticks_c.lock().unwrap() = n;
            }
        },
    );

    let start = Instant::now();
    while ac.is_running() && start.elapsed() < Duration::from_secs(2) {
        std::thread::sleep(Duration::from_millis(10));
    }
    ac.stop();

    assert_eq!(*ticks.lock().unwrap(), 3);
    assert_eq!(sender.events().len(), 3);
}

#[test]
fn macro_document_save_and_load_roundtrip() {
    let tmp = std::env::temp_dir().join("makro_studio_rust_roundtrip_test.json");
    let mut step = MacroStep::new(StepType::KeyPress);
    step.delay_ms = 25;
    step.vk_code = 0x43;
    step.key_name = "C".to_string();
    step.modifiers = vec!["Ctrl".to_string()];

    let doc = MacroDocument {
        version: 1,
        name: "Copy Test".to_string(),
        playback: PlaybackOptions::default(),
        steps: vec![step],
    };

    save_macro(&tmp, &doc).unwrap();
    let loaded = load_macro(&tmp).unwrap();
    let _ = std::fs::remove_file(&tmp);

    assert_eq!(loaded.name, "Copy Test");
    assert_eq!(loaded.steps.len(), 1);
    assert_eq!(loaded.steps[0].detail_text(), "Ctrl+C");
}
