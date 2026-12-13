//! Main egui application coordinating engines, global hooks, tabs, and modals.

use crate::core::autoclicker::{AutoClickEvent, AutoClickerEngine};
use crate::core::keys::format_hotkey;
use crate::core::models::{
    AppConfig, ClickType, CursorMode, HotkeyBinding, HotkeyConfig, MacroDocument, MacroStep,
    MouseButton, PlaybackOptions, RepeatMode,
};
use crate::core::player::{MacroPlayer, PlaybackEvent};
use crate::core::recorder::MacroRecorder;
use crate::core::storage::{
    default_macros_dir, list_saved_macros, load_config, load_macro, sanitize_macro_filename,
    save_config, save_macro,
};
use crate::core::win32_hooks::{
    CapturedKey, HookNotification, KeyCaptureMode, Win32HookManager,
};
use crate::core::win32_input::Win32InputSender;
use crate::ui::dialogs::{
    ConfirmAction, ConfirmModal, NewConfigAction, NewConfigModal, StepEditorModal, StepModalAction,
    show_confirm_modal, show_new_config_modal, show_step_editor_modal,
};
use crate::ui::theme::{
    self, ACCENT_DANGER, ACCENT_PLAY, ACCENT_PRIMARY, ACCENT_RECORD, BG_INPUT, BG_SURFACE,
    BG_SURFACE_ALT, BORDER, BORDER_FOCUS, BadgeState, SELECTION_BG, TEXT_PRIMARY, TEXT_SECONDARY,
};
use chrono::Local;
use eframe::egui::{self, Color32, RichText, Stroke, Vec2};
use egui_extras::{Column, TableBuilder};
use std::collections::{BTreeSet, HashMap, HashSet};
use std::path::{Path, PathBuf};
use std::sync::{Arc, mpsc};
use std::time::{Duration, Instant};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum ActiveTab {
    AutoClicker,
    Recorder,
    Hotkeys,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum HotkeySlot {
    AutoClicker,
    Record,
    Playback,
    EmergencyStop,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum PickTarget {
    AutoClicker,
    StepDialog,
}

enum AppEvent {
    Hook(HookNotification),
    AutoClick(AutoClickEvent),
    Playback(PlaybackEvent),
}

pub struct MakroStudioApp {
    config: AppConfig,
    macros_dir: PathBuf,
    active_tab: ActiveTab,

    // Core engines
    recorder: Arc<MacroRecorder>,
    player: MacroPlayer,
    autoclicker: AutoClickerEngine,
    hooks: Win32HookManager,
    event_tx: mpsc::Sender<AppEvent>,
    event_rx: mpsc::Receiver<AppEvent>,
    repaint_ctx: Option<egui::Context>,

    // Runtime UI state
    status_message: String,
    ac_click_count: u64,
    playing_step_idx: Option<usize>,
    last_play_ui_update: Instant,
    last_record_poll: Instant,

    // Interactive pick / capture state
    pick_target: Option<PickTarget>,
    capturing_hotkey_slot: Option<HotkeySlot>,

    // Recorder & Editor state
    macro_name: String,
    steps: Vec<MacroStep>,
    playback_opts: PlaybackOptions,
    current_file_path: Option<PathBuf>,
    is_dirty: bool,
    saved_macros: Vec<PathBuf>,
    selected_saved_idx: Option<usize>,
    selected_rows: BTreeSet<usize>,
    selection_anchor: Option<usize>,

    // Modals
    step_modal: Option<StepEditorModal>,
    new_config_modal: Option<NewConfigModal>,
    confirm_modal: Option<ConfirmModal>,

    // Window level sync
    applied_always_on_top: bool,
}

impl MakroStudioApp {
    pub fn new(cc: &eframe::CreationContext<'_>) -> Self {
        theme::apply_theme(&cc.egui_ctx);

        let mut config = load_config(None);
        let macros_dir = default_macros_dir();
        let _ = std::fs::create_dir_all(&macros_dir);

        let sender: Arc<dyn crate::core::win32_input::InputSender> = Arc::new(Win32InputSender);
        let recorder = Arc::new(MacroRecorder::new());
        let player = MacroPlayer::new(Arc::clone(&sender));
        let autoclicker = AutoClickerEngine::new(sender);

        let (event_tx, event_rx) = mpsc::channel::<AppEvent>();
        let (hook_tx, hook_rx) = mpsc::channel::<HookNotification>();

        // Bridge hook notifications into unified AppEvent channel
        let bridge_tx = event_tx.clone();
        let bridge_ctx = cc.egui_ctx.clone();
        std::thread::Builder::new()
            .name("HookEventBridge".to_string())
            .spawn(move || {
                while let Ok(notif) = hook_rx.recv() {
                    if bridge_tx.send(AppEvent::Hook(notif)).is_err() {
                        break;
                    }
                    bridge_ctx.request_repaint();
                }
            })
            .ok();

        let rec_clone = Arc::clone(&recorder);
        let mut hooks = Win32HookManager::new(hook_tx, move |ev| {
            rec_clone.handle_raw_event(&ev);
        });
        let repaint_for_hook = cc.egui_ctx.clone();
        hooks.set_repaint_callback(move || repaint_for_hook.request_repaint());
        hooks.set_hotkeys(Self::hotkey_map(&config.hotkeys));

        let mut status_message = "Siap digunakan.".to_string();
        if let Err(err) = hooks.start() {
            status_message = format!("Peringatan Global Hook gagal dimulai: {err}");
        }

        if config.always_on_top {
            cc.egui_ctx
                .send_viewport_cmd(egui::ViewportCommand::WindowLevel(
                    egui::WindowLevel::AlwaysOnTop,
                ));
        }

        let applied_always_on_top = config.always_on_top;
        let last_macro_path_str = config.last_macro_path.clone();

        // Update stale last_macro_dir if moved
        if config.last_macro_dir.is_empty() || !Path::new(&config.last_macro_dir).exists() {
            config.last_macro_dir = macros_dir.to_string_lossy().to_string();
        }

        let mut app = Self {
            config,
            macros_dir,
            active_tab: ActiveTab::AutoClicker,
            recorder,
            player,
            autoclicker,
            hooks,
            event_tx,
            event_rx,
            repaint_ctx: Some(cc.egui_ctx.clone()),
            status_message,
            ac_click_count: 0,
            playing_step_idx: None,
            last_play_ui_update: Instant::now(),
            last_record_poll: Instant::now(),
            pick_target: None,
            capturing_hotkey_slot: None,
            macro_name: "Untitled Macro".to_string(),
            steps: Vec::new(),
            playback_opts: PlaybackOptions::default(),
            current_file_path: None,
            is_dirty: false,
            saved_macros: Vec::new(),
            selected_saved_idx: None,
            selected_rows: BTreeSet::new(),
            selection_anchor: None,
            step_modal: None,
            new_config_modal: None,
            confirm_modal: None,
            applied_always_on_top,
        };

        app.refresh_saved_list(None);
        app.restore_last_macro(&last_macro_path_str);
        app
    }

    fn hotkey_map(cfg: &HotkeyConfig) -> HashMap<String, HotkeyBinding> {
        let mut map = HashMap::new();
        map.insert(
            "autoclicker_toggle".to_string(),
            cfg.autoclicker_toggle.clone(),
        );
        map.insert("record_toggle".to_string(), cfg.record_toggle.clone());
        map.insert("playback_toggle".to_string(), cfg.playback_toggle.clone());
        map.insert("emergency_stop".to_string(), cfg.emergency_stop.clone());
        map
    }

    fn save_app_config(&self) {
        let _ = save_config(&self.config, None);
    }

    fn is_recording(&self) -> bool {
        self.recorder.is_recording()
    }

    fn is_playing(&self) -> bool {
        self.player.is_playing()
    }

    fn is_clicking(&self) -> bool {
        self.autoclicker.is_running()
    }

    fn is_idle(&self) -> bool {
        !self.is_recording() && !self.is_playing() && !self.is_clicking()
    }

    fn current_badge_state(&self) -> BadgeState {
        if self.pick_target.is_some() {
            BadgeState::Picking
        } else if self.is_recording() {
            BadgeState::Recording
        } else if self.is_playing() {
            BadgeState::Playing
        } else if self.is_clicking() {
            BadgeState::Clicking
        } else {
            BadgeState::Idle
        }
    }

    fn restore_last_macro(&mut self, raw_path: &str) {
        if raw_path.is_empty() {
            return;
        }
        let candidate = PathBuf::from(raw_path);
        let resolved = if candidate.exists() {
            Some(candidate)
        } else {
            // Fallback to local macros/<filename> if folder was moved
            candidate
                .file_name()
                .map(|name| self.macros_dir.join(name))
                .filter(|p| p.exists())
        };

        if let Some(path) = resolved {
            if self.load_macro_file(&path, true) {
                return;
            }
        }
        self.config.last_macro_path.clear();
        self.save_app_config();
    }

    fn process_events(&mut self, ctx: &egui::Context) {
        while let Ok(ev) = self.event_rx.try_recv() {
            match ev {
                AppEvent::Hook(HookNotification::Hotkey(action)) => {
                    self.handle_hotkey_action(&action);
                }
                AppEvent::Hook(HookNotification::CoordPicked(coords)) => {
                    self.handle_coord_picked(ctx, coords);
                }
                AppEvent::Hook(HookNotification::KeyCaptured(captured)) => {
                    self.handle_key_captured(captured);
                }
                AppEvent::AutoClick(AutoClickEvent::Tick(count)) => {
                    self.ac_click_count = count;
                }
                AppEvent::AutoClick(AutoClickEvent::Finished) => {
                    if self.status_message.starts_with("Auto Clicker") {
                        self.status_message = "Siap digunakan.".to_string();
                    }
                }
                AppEvent::Playback(PlaybackEvent::Progress {
                    loop_idx,
                    step_idx,
                    total_steps,
                }) => {
                    self.playing_step_idx = Some(step_idx);
                    if self.last_play_ui_update.elapsed() >= Duration::from_millis(60)
                        || step_idx + 1 == total_steps
                    {
                        self.last_play_ui_update = Instant::now();
                        self.status_message = format!(
                            "Memutar makro — Loop #{loop_idx} • Step {}/{total_steps}",
                            step_idx + 1
                        );
                    }
                }
                AppEvent::Playback(PlaybackEvent::Finished { completed_normally }) => {
                    self.playing_step_idx = None;
                    if completed_normally {
                        self.status_message = "Playback makro selesai.".to_string();
                    } else {
                        self.status_message =
                            "Playback makro dihentikan (semua tombol dilepas aman).".to_string();
                    }
                }
            }
        }

        if self.is_recording() && self.last_record_poll.elapsed() >= Duration::from_millis(120) {
            self.last_record_poll = Instant::now();
            let count = self.recorder.step_count();
            let rec_key = format_hotkey(&self.config.hotkeys.record_toggle);
            self.status_message = format!(
                "Merekam mouse & keyboard... {count} event tercatat (Tekan {rec_key} untuk Stop)"
            );
            ctx.request_repaint_after(Duration::from_millis(120));
        }
    }

    fn handle_hotkey_action(&mut self, action: &str) {
        match action {
            "emergency_stop" => self.emergency_stop_all(),
            "autoclicker_toggle" => {
                if self.is_clicking() {
                    self.stop_autoclicker();
                } else {
                    self.start_autoclicker();
                }
            }
            "record_toggle" => {
                if self.is_recording() {
                    self.stop_recording();
                } else {
                    self.start_recording();
                }
            }
            "playback_toggle" => {
                if self.is_playing() {
                    self.stop_playback();
                } else {
                    self.start_playback();
                }
            }
            _ => {}
        }
    }

    fn start_autoclicker(&mut self) {
        if !self.is_idle() {
            return;
        }
        self.save_app_config();
        self.ac_click_count = 0;
        let tx = self.event_tx.clone();
        let ctx = self.repaint_ctx.clone();
        self.autoclicker.start(self.config.autoclick.clone(), move |ev| {
            let _ = tx.send(AppEvent::AutoClick(ev));
            if let Some(c) = ctx.as_ref() {
                c.request_repaint();
            }
        });
        self.status_message = "Auto Clicker berjalan...".to_string();
    }

    fn stop_autoclicker(&mut self) {
        if self.is_clicking() {
            self.autoclicker.stop();
        }
        self.status_message = "Auto Clicker dihentikan.".to_string();
    }

    fn start_recording(&mut self) {
        if !self.is_idle() {
            return;
        }
        self.recorder.start(
            self.config.record_mouse_move,
            self.config.mouse_move_interval_ms,
            self.config.mouse_move_min_distance,
        );
        self.hooks.set_recording_active(true);
        let rec_key = format_hotkey(&self.config.hotkeys.record_toggle);
        self.status_message =
            format!("Merekam mouse & keyboard... 0 event tercatat (Tekan {rec_key} untuk Stop)");
    }

    fn stop_recording(&mut self) {
        if !self.is_recording() {
            return;
        }
        self.hooks.set_recording_active(false);
        let steps = self.recorder.stop();
        let step_count = steps.len();

        let was_bound = self.current_file_path.is_some();
        self.current_file_path = None;
        let cur_name = self.macro_name.trim().to_string();

        let target = if !steps.is_empty()
            && (self.config.auto_save_after_record
                || was_bound
                || cur_name.is_empty()
                || cur_name == "Untitled Macro"
                || cur_name.starts_with("Record_"))
        {
            let stamp = Local::now().format("%Y%m%d_%H%M%S");
            let (auto_name, path) = self.next_unique_macro_target(&format!("Record_{stamp}"));
            self.macro_name = auto_name;
            path
        } else {
            let fallback = if cur_name.is_empty() {
                "Untitled Macro"
            } else {
                &cur_name
            };
            self.macros_dir.join(sanitize_macro_filename(fallback))
        };

        self.steps = steps;
        self.selected_rows.clear();
        self.selection_anchor = None;

        if self.config.auto_save_after_record && !self.steps.is_empty() {
            if let Some(saved) = self.save_to_path(&target) {
                self.status_message = format!(
                    "Rekaman selesai ({step_count} step) & otomatis tersimpan ke {}.",
                    saved.file_name().and_then(|n| n.to_str()).unwrap_or("")
                );
                return;
            }
        }

        self.is_dirty = !self.steps.is_empty();
        self.status_message = format!("Rekaman selesai: {step_count} step berhasil direkam.");
    }

    fn start_playback(&mut self) {
        if !self.is_idle() {
            return;
        }
        if self.steps.is_empty() {
            self.status_message = "Belum ada step makro untuk diputar.".to_string();
            return;
        }
        let tx = self.event_tx.clone();
        let ctx = self.repaint_ctx.clone();
        self.playing_step_idx = None;
        self.player
            .start(self.steps.clone(), self.playback_opts.clone(), move |ev| {
                let _ = tx.send(AppEvent::Playback(ev));
                if let Some(c) = ctx.as_ref() {
                    c.request_repaint();
                }
            });
    }

    fn stop_playback(&mut self) {
        if self.is_playing() {
            self.player.stop();
        }
        self.playing_step_idx = None;
    }

    fn emergency_stop_all(&mut self) {
        if self.pick_target.is_some() {
            self.hooks.cancel_coordinate_pick();
            self.pick_target = None;
        }
        if self.capturing_hotkey_slot.is_some() {
            self.hooks.cancel_key_capture();
            self.capturing_hotkey_slot = None;
        }
        if self.is_recording() {
            self.stop_recording();
        }
        if self.is_playing() {
            self.stop_playback();
        }
        if self.is_clicking() {
            self.stop_autoclicker();
        }
        self.status_message = "Semua proses dihentikan.".to_string();
    }

    fn begin_pick(&mut self, ctx: &egui::Context, target: PickTarget) {
        if !self.is_idle() {
            return;
        }
        self.pick_target = Some(target);
        if target == PickTarget::AutoClicker {
            ctx.send_viewport_cmd(egui::ViewportCommand::Minimized(true));
        }
        self.status_message =
            "Klik KIRI di mana saja pada layar untuk pilih koordinat (Klik KANAN / Esc untuk batal)."
                .to_string();
        self.hooks.begin_coordinate_pick();
    }

    fn handle_coord_picked(&mut self, ctx: &egui::Context, coords: Option<(i32, i32)>) {
        let Some(target) = self.pick_target.take() else {
            return;
        };
        if target == PickTarget::AutoClicker {
            ctx.send_viewport_cmd(egui::ViewportCommand::Minimized(false));
            ctx.send_viewport_cmd(egui::ViewportCommand::Focus);
        }
        match (target, coords) {
            (PickTarget::AutoClicker, Some((x, y))) => {
                self.config.autoclick.cursor_mode = CursorMode::Fixed;
                self.config.autoclick.fixed_x = x;
                self.config.autoclick.fixed_y = y;
                self.save_app_config();
                self.status_message = format!("Koordinat target diatur ke ({x}, {y}).");
            }
            (PickTarget::StepDialog, Some((x, y))) => {
                if let Some(modal) = self.step_modal.as_mut() {
                    modal.x = x;
                    modal.y = y;
                }
                self.status_message = format!("Koordinat step diatur ke ({x}, {y}).");
            }
            (_, None) => {
                self.status_message = "Pemilihan koordinat dibatalkan.".to_string();
            }
        }
    }

    fn handle_key_captured(&mut self, captured: Option<CapturedKey>) {
        // 1. Hotkeys tab capture
        if let Some(slot) = self.capturing_hotkey_slot.take() {
            if let Some(cap) = captured {
                let binding = HotkeyBinding::new(cap.vk_code, cap.modifiers);
                match slot {
                    HotkeySlot::AutoClicker => self.config.hotkeys.autoclicker_toggle = binding,
                    HotkeySlot::Record => self.config.hotkeys.record_toggle = binding,
                    HotkeySlot::Playback => self.config.hotkeys.playback_toggle = binding,
                    HotkeySlot::EmergencyStop => self.config.hotkeys.emergency_stop = binding,
                }
                self.hooks.set_hotkeys(Self::hotkey_map(&self.config.hotkeys));
                self.save_app_config();
            }
            return;
        }

        // 2. StepEditorDialog single key capture
        if let Some(modal) = self.step_modal.as_mut()
            && modal.capturing_key
        {
            if let Some(cap) = captured {
                modal.apply_captured_key(cap.vk_code, cap.scan_code, cap.extended);
            } else {
                modal.capturing_key = false;
            }
        }
    }

    fn next_unique_macro_target(&self, base_name: &str) -> (String, PathBuf) {
        let mut candidate = base_name.to_string();
        let mut target = self.macros_dir.join(sanitize_macro_filename(&candidate));
        let mut suffix = 2u32;
        while target.exists() {
            candidate = format!("{base_name}_{suffix}");
            target = self.macros_dir.join(sanitize_macro_filename(&candidate));
            suffix += 1;
        }
        (candidate, target)
    }

    fn suggest_new_macro_name(&self) -> String {
        let base = "Konfigurasi Baru";
        let mut candidate = base.to_string();
        let mut target = self.macros_dir.join(sanitize_macro_filename(&candidate));
        let mut suffix = 2u32;
        while target.exists() {
            candidate = format!("{base} {suffix}");
            target = self.macros_dir.join(sanitize_macro_filename(&candidate));
            suffix += 1;
        }
        candidate
    }

    fn refresh_saved_list(&mut self, select_path: Option<&Path>) {
        let target_sel = select_path
            .map(PathBuf::from)
            .or_else(|| self.current_file_path.clone());
        let mut files = list_saved_macros(Some(&self.macros_dir));
        let mut sel_idx = None;

        if let Some(ref want) = target_sel {
            if let Some(pos) = files.iter().position(|p| p == want) {
                sel_idx = Some(pos);
            } else if want.exists() {
                files.push(want.clone());
                sel_idx = Some(files.len() - 1);
            }
        }

        self.saved_macros = files;
        self.selected_saved_idx = sel_idx;
    }

    fn refresh_all(&mut self) {
        self.refresh_saved_list(None);
        if let Some(path) = self.current_file_path.clone()
            && path.exists()
            && self.load_macro_file(&path, true)
        {
            self.status_message = format!(
                "File dimuat ulang dari disk: {}",
                path.file_name().and_then(|n| n.to_str()).unwrap_or("")
            );
            return;
        }
        self.status_message = "Daftar rekaman di folder macros/ diperbarui.".to_string();
    }

    fn build_document(&self) -> MacroDocument {
        let name = self.macro_name.trim();
        MacroDocument {
            version: 1,
            name: if name.is_empty() {
                "Untitled Macro".to_string()
            } else {
                name.to_string()
            },
            playback: self.playback_opts.clone().sanitized(),
            steps: self.steps.clone(),
        }
    }

    fn load_macro_file(&mut self, path: &Path, quiet: bool) -> bool {
        match load_macro(path) {
            Ok(doc) => {
                self.macro_name = doc.name;
                self.playback_opts = doc.playback;
                self.steps = doc.steps;
                self.current_file_path = Some(path.to_path_buf());
                self.is_dirty = false;
                self.selected_rows.clear();
                self.selection_anchor = None;
                self.refresh_saved_list(Some(path));
                self.config.last_macro_path = path.to_string_lossy().to_string();
                self.save_app_config();
                self.status_message = format!(
                    "Makro dimuat: {} ({} step)",
                    path.file_name().and_then(|n| n.to_str()).unwrap_or(""),
                    self.steps.len()
                );
                true
            }
            Err(err) => {
                if !quiet {
                    self.status_message = format!("Gagal membuka makro: {err}");
                }
                false
            }
        }
    }

    fn save_to_path(&mut self, path: &Path) -> Option<PathBuf> {
        let doc = self.build_document();
        match save_macro(path, &doc) {
            Ok(saved) => {
                self.current_file_path = Some(saved.clone());
                self.is_dirty = false;
                self.refresh_saved_list(Some(&saved));
                self.config.last_macro_path = saved.to_string_lossy().to_string();
                self.save_app_config();
                self.status_message = format!(
                    "Makro tersimpan: {}",
                    saved.file_name().and_then(|n| n.to_str()).unwrap_or("")
                );
                Some(saved)
            }
            Err(err) => {
                self.status_message = format!("Gagal menyimpan makro: {err}");
                None
            }
        }
    }

    fn quick_save(&mut self) -> bool {
        if self.steps.is_empty() {
            self.status_message = "Rekam atau tambah minimal 1 step dulu sebelum menyimpan.".to_string();
            return false;
        }
        if let Some(path) = self.current_file_path.clone() {
            return self.save_to_path(&path).is_some();
        }
        let filename = sanitize_macro_filename(&self.macro_name);
        let target = self.macros_dir.join(filename);
        if target.exists() {
            self.confirm_modal = Some(ConfirmModal::OverwriteFile { target });
            return false;
        }
        self.save_to_path(&target).is_some()
    }

    fn save_as_dialog(&mut self) -> bool {
        let _ = std::fs::create_dir_all(&self.macros_dir);
        let start_dir = if !self.config.last_macro_dir.is_empty()
            && Path::new(&self.config.last_macro_dir).exists()
        {
            PathBuf::from(&self.config.last_macro_dir)
        } else {
            self.macros_dir.clone()
        };
        let suggested = sanitize_macro_filename(&self.macro_name);
        if let Some(path) = rfd::FileDialog::new()
            .set_title("Simpan File Makro")
            .set_directory(&start_dir)
            .set_file_name(&suggested)
            .add_filter("Makro JSON", &["json"])
            .save_file()
        {
            if let Some(saved) = self.save_to_path(&path) {
                if let Some(parent) = saved.parent() {
                    self.config.last_macro_dir = parent.to_string_lossy().to_string();
                    self.save_app_config();
                }
                return true;
            }
        }
        false
    }

    fn import_dialog(&mut self) {
        let _ = std::fs::create_dir_all(&self.macros_dir);
        let start_dir = if !self.config.last_macro_dir.is_empty()
            && Path::new(&self.config.last_macro_dir).exists()
        {
            PathBuf::from(&self.config.last_macro_dir)
        } else {
            self.macros_dir.clone()
        };
        if let Some(path) = rfd::FileDialog::new()
            .set_title("Buka File Makro")
            .set_directory(&start_dir)
            .add_filter("Makro JSON", &["json"])
            .pick_file()
        {
            if self.load_macro_file(&path, false)
                && let Some(parent) = path.parent()
            {
                self.config.last_macro_dir = parent.to_string_lossy().to_string();
                self.save_app_config();
            }
        }
    }

    fn request_new_configuration(&mut self) {
        if !self.is_idle() {
            return;
        }
        if self.is_dirty && !self.steps.is_empty() {
            let name = if self.macro_name.trim().is_empty() {
                "Untitled Macro".to_string()
            } else {
                self.macro_name.trim().to_string()
            };
            self.confirm_modal = Some(ConfirmModal::UnsavedBeforeNew { macro_name: name });
            return;
        }
        self.open_new_config_modal();
    }

    fn open_new_config_modal(&mut self) {
        self.new_config_modal = Some(NewConfigModal {
            name: self.suggest_new_macro_name(),
            current_macro_name: if self.macro_name.trim().is_empty() {
                "Untitled Macro".to_string()
            } else {
                self.macro_name.trim().to_string()
            },
            has_current_steps: !self.steps.is_empty(),
            copy_steps: false,
            show_empty_error: false,
        });
    }

    fn apply_new_configuration(&mut self, name: String, copy_steps: bool) {
        if copy_steps {
            self.is_dirty = true;
        } else {
            self.steps.clear();
            self.is_dirty = false;
            self.playback_opts = PlaybackOptions::default();
        }
        self.current_file_path = None;
        self.macro_name = name.clone();
        self.selected_rows.clear();
        self.selection_anchor = None;
        self.selected_saved_idx = None;
        self.config.last_macro_path.clear();
        self.save_app_config();
        self.status_message = format!("Konfigurasi baru '{name}' siap digunakan.");
    }

    fn duplicate_selected_steps(&mut self) {
        if self.selected_rows.is_empty() {
            return;
        }
        let rows: Vec<usize> = self
            .selected_rows
            .iter()
            .copied()
            .filter(|&r| r < self.steps.len())
            .collect();
        if rows.is_empty() {
            return;
        }
        let clones: Vec<MacroStep> = rows.iter().map(|&r| self.steps[r].clone()).collect();
        let insert_at = *rows.last().unwrap() + 1;
        for (i, clone) in clones.iter().enumerate() {
            self.steps.insert(insert_at + i, clone.clone());
        }
        self.selected_rows.clear();
        for idx in insert_at..(insert_at + clones.len()) {
            self.selected_rows.insert(idx);
        }
        self.is_dirty = true;
    }

    fn move_selected_steps(&mut self, delta: i32) {
        let rows: Vec<usize> = self
            .selected_rows
            .iter()
            .copied()
            .filter(|&r| r < self.steps.len())
            .collect();
        if rows.is_empty() {
            return;
        }
        let mut new_sel = BTreeSet::new();
        if delta < 0 {
            if rows[0] == 0 {
                return;
            }
            for r in rows {
                self.steps.swap(r, r - 1);
                new_sel.insert(r - 1);
            }
        } else {
            if *rows.last().unwrap() + 1 >= self.steps.len() {
                return;
            }
            for r in rows.into_iter().rev() {
                self.steps.swap(r, r + 1);
                new_sel.insert(r + 1);
            }
        }
        self.selected_rows = new_sel;
        self.is_dirty = true;
    }

    fn delete_selected_steps(&mut self) {
        let rows: Vec<usize> = self
            .selected_rows
            .iter()
            .copied()
            .filter(|&r| r < self.steps.len())
            .collect();
        if rows.is_empty() {
            return;
        }
        let first = rows[0];
        for r in rows.into_iter().rev() {
            self.steps.remove(r);
        }
        self.selected_rows.clear();
        if !self.steps.is_empty() {
            self.selected_rows.insert(first.min(self.steps.len() - 1));
        }
        self.is_dirty = true;
    }

    fn has_hotkey_conflict(&self) -> bool {
        let hk = &self.config.hotkeys;
        let bindings = [
            &hk.autoclicker_toggle,
            &hk.record_toggle,
            &hk.playback_toggle,
            &hk.emergency_stop,
        ];
        let mut seen = HashSet::new();
        for b in bindings {
            if !seen.insert((b.vk_code, b.canonical_modifiers())) {
                return true;
            }
        }
        false
    }

    fn open_macros_folder(&mut self) {
        let _ = std::fs::create_dir_all(&self.macros_dir);
        #[cfg(windows)]
        {
            let _ = std::process::Command::new("explorer")
                .arg(&self.macros_dir)
                .spawn();
        }
    }

    fn handle_keyboard_shortcuts(&mut self, ctx: &egui::Context) {
        if self.active_tab != ActiveTab::Recorder
            || !self.is_idle()
            || self.step_modal.is_some()
            || self.new_config_modal.is_some()
            || self.confirm_modal.is_some()
        {
            return;
        }
        let text_editing = ctx.wants_keyboard_input();

        let (ctrl_s, ctrl_n, ctrl_d, f5, del) = ctx.input(|i| {
            (
                i.modifiers.ctrl && i.key_pressed(egui::Key::S),
                i.modifiers.ctrl && i.key_pressed(egui::Key::N),
                i.modifiers.ctrl && i.key_pressed(egui::Key::D),
                i.key_pressed(egui::Key::F5),
                i.key_pressed(egui::Key::Delete),
            )
        });

        if ctrl_s && !self.steps.is_empty() {
            self.quick_save();
        } else if ctrl_n {
            self.request_new_configuration();
        } else if f5 {
            self.refresh_all();
        } else if !text_editing && ctrl_d {
            self.duplicate_selected_steps();
        } else if !text_editing && del {
            self.delete_selected_steps();
        }
    }

    fn draw_header(&mut self, ui: &mut egui::Ui) {
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(
                    RichText::new("Makro Studio")
                        .size(18.0)
                        .strong()
                        .color(TEXT_PRIMARY),
                );
                ui.label(
                    RichText::new(
                        "Auto Clicker, Global Mouse & Keyboard Macro Recorder, dan Step Editor (Rust)",
                    )
                    .size(12.0)
                    .color(TEXT_SECONDARY),
                );
            });
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                theme::draw_status_badge(ui, self.current_badge_state());
            });
        });
    }

    fn draw_tab_bar(&mut self, ui: &mut egui::Ui) {
        ui.horizontal(|ui| {
            for (tab, label) in [
                (ActiveTab::AutoClicker, "Auto Clicker"),
                (ActiveTab::Recorder, "Macro Recorder & Editor"),
                (ActiveTab::Hotkeys, "Hotkey & Pengaturan"),
            ] {
                let selected = self.active_tab == tab;
                let fill = if selected { BG_SURFACE } else { BG_SURFACE_ALT };
                let border = if selected { BORDER_FOCUS } else { BORDER };
                let text_col = if selected {
                    TEXT_PRIMARY
                } else {
                    TEXT_SECONDARY
                };
                if ui
                    .add(
                        egui::Button::new(RichText::new(label).strong().color(text_col))
                            .fill(fill)
                            .stroke(Stroke::new(1.0_f32, border))
                            .min_size(Vec2::new(140.0, 32.0)),
                    )
                    .clicked()
                {
                    self.active_tab = tab;
                }
            }
        });
    }

    fn draw_autoclicker_tab(&mut self, ui: &mut egui::Ui, ctx: &egui::Context) {
        let running = self.is_clicking();
        let controls_enabled = self.is_idle();
        let mut changed = false;

        // 1. Interval Klik
        theme::card_frame().show(ui, |ui| {
            theme::card_title(ui, "Interval Klik");
            ui.add_enabled_ui(controls_enabled, |ui| {
                egui::Grid::new("ac_interval_grid")
                    .num_columns(5)
                    .spacing([14.0, 6.0])
                    .show(ui, |ui| {
                        ui.label(RichText::new("Jam").color(TEXT_SECONDARY));
                        ui.label(RichText::new("Menit").color(TEXT_SECONDARY));
                        ui.label(RichText::new("Detik").color(TEXT_SECONDARY));
                        ui.label(RichText::new("Milidetik").color(TEXT_SECONDARY));
                        ui.label(RichText::new("Random Offset (±)").color(TEXT_SECONDARY));
                        ui.end_row();

                        changed |= ui
                            .add(
                                egui::DragValue::new(&mut self.config.autoclick.hours)
                                    .range(0..=24)
                                    .suffix(" jam"),
                            )
                            .changed();
                        changed |= ui
                            .add(
                                egui::DragValue::new(&mut self.config.autoclick.minutes)
                                    .range(0..=59)
                                    .suffix(" mnt"),
                            )
                            .changed();
                        changed |= ui
                            .add(
                                egui::DragValue::new(&mut self.config.autoclick.seconds)
                                    .range(0..=59)
                                    .suffix(" dtk"),
                            )
                            .changed();
                        changed |= ui
                            .add(
                                egui::DragValue::new(&mut self.config.autoclick.milliseconds)
                                    .range(0..=999)
                                    .suffix(" ms"),
                            )
                            .changed();
                        changed |= ui
                            .add(
                                egui::DragValue::new(&mut self.config.autoclick.random_offset_ms)
                                    .range(0..=10_000)
                                    .suffix(" ms"),
                            )
                            .changed();
                        ui.end_row();
                    });
            });
        });

        ui.add_space(4.0);

        // 2. Opsi Klik & Pengulangan (2 columns)
        ui.columns(2, |cols| {
            theme::card_frame().show(&mut cols[0], |ui| {
                theme::card_title(ui, "Opsi Klik");
                ui.add_enabled_ui(controls_enabled, |ui| {
                    egui::Grid::new("ac_opts_grid")
                        .num_columns(2)
                        .spacing([12.0, 10.0])
                        .show(ui, |ui| {
                            ui.label("Tombol Mouse:");
                            egui::ComboBox::from_id_salt("ac_btn_combo")
                                .selected_text(self.config.autoclick.button.label())
                                .show_ui(ui, |ui| {
                                    changed |= ui
                                        .selectable_value(
                                            &mut self.config.autoclick.button,
                                            MouseButton::Left,
                                            "Left",
                                        )
                                        .changed();
                                    changed |= ui
                                        .selectable_value(
                                            &mut self.config.autoclick.button,
                                            MouseButton::Right,
                                            "Right",
                                        )
                                        .changed();
                                    changed |= ui
                                        .selectable_value(
                                            &mut self.config.autoclick.button,
                                            MouseButton::Middle,
                                            "Middle",
                                        )
                                        .changed();
                                });
                            ui.end_row();

                            ui.label("Tipe Klik:");
                            egui::ComboBox::from_id_salt("ac_type_combo")
                                .selected_text(self.config.autoclick.click_type.label())
                                .show_ui(ui, |ui| {
                                    changed |= ui
                                        .selectable_value(
                                            &mut self.config.autoclick.click_type,
                                            ClickType::Single,
                                            "Single",
                                        )
                                        .changed();
                                    changed |= ui
                                        .selectable_value(
                                            &mut self.config.autoclick.click_type,
                                            ClickType::Double,
                                            "Double",
                                        )
                                        .changed();
                                });
                            ui.end_row();
                        });
                });
            });

            theme::card_frame().show(&mut cols[1], |ui| {
                theme::card_title(ui, "Pengulangan (Repeat)");
                ui.add_enabled_ui(controls_enabled, |ui| {
                    ui.horizontal(|ui| {
                        changed |= ui
                            .radio_value(
                                &mut self.config.autoclick.repeat_mode,
                                RepeatMode::Count,
                                "Ulang sebanyak:",
                            )
                            .changed();
                        ui.add_enabled_ui(
                            self.config.autoclick.repeat_mode == RepeatMode::Count,
                            |ui| {
                                changed |= ui
                                    .add(
                                        egui::DragValue::new(
                                            &mut self.config.autoclick.repeat_count,
                                        )
                                        .range(1..=1_000_000)
                                        .suffix(" kali"),
                                    )
                                    .changed();
                            },
                        );
                    });
                    changed |= ui
                        .radio_value(
                            &mut self.config.autoclick.repeat_mode,
                            RepeatMode::UntilStopped,
                            "Ulang terus sampai Stop",
                        )
                        .changed();
                });
            });
        });

        ui.add_space(4.0);

        // 3. Posisi Kursor Target
        let mut pick_clicked = false;
        theme::card_frame().show(ui, |ui| {
            theme::card_title(ui, "Posisi Kursor Target");
            ui.add_enabled_ui(controls_enabled, |ui| {
                changed |= ui
                    .radio_value(
                        &mut self.config.autoclick.cursor_mode,
                        CursorMode::Current,
                        "Ikuti posisi kursor saat ini (Current location)",
                    )
                    .changed();
                ui.horizontal(|ui| {
                    changed |= ui
                        .radio_value(
                            &mut self.config.autoclick.cursor_mode,
                            CursorMode::Fixed,
                            "Lokasi tetap (Pick location):",
                        )
                        .changed();
                    ui.add_enabled_ui(
                        self.config.autoclick.cursor_mode == CursorMode::Fixed,
                        |ui| {
                            changed |= ui
                                .add(
                                    egui::DragValue::new(&mut self.config.autoclick.fixed_x)
                                        .range(-20_000..=20_000)
                                        .prefix("X: "),
                                )
                                .changed();
                            changed |= ui
                                .add(
                                    egui::DragValue::new(&mut self.config.autoclick.fixed_y)
                                        .range(-20_000..=20_000)
                                        .prefix("Y: "),
                                )
                                .changed();
                        },
                    );
                    if ui.button("Pick Location").clicked() {
                        pick_clicked = true;
                    }
                });
            });
        });

        if pick_clicked {
            self.begin_pick(ctx, PickTarget::AutoClicker);
        }
        if changed {
            self.save_app_config();
        }

        ui.add_space(10.0);

        // 4. Bottom CTA Bar
        let hk_label = format_hotkey(&self.config.hotkeys.autoclicker_toggle);
        ui.horizontal(|ui| {
            ui.label(
                RichText::new(format!("Total Klik: {}", self.ac_click_count))
                    .size(13.0)
                    .color(TEXT_SECONDARY),
            );
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                let stop_clicked = ui
                    .add_enabled_ui(running, |ui| {
                        theme::styled_button(
                            ui,
                            &format!("Stop ({hk_label})"),
                            ACCENT_DANGER,
                            ACCENT_RECORD,
                            Vec2::new(140.0, 38.0),
                        )
                    })
                    .inner
                    .clicked();

                let start_clicked = ui
                    .add_enabled_ui(controls_enabled, |ui| {
                        theme::styled_button(
                            ui,
                            &format!("Start ({hk_label})"),
                            ACCENT_PRIMARY,
                            BORDER_FOCUS,
                            Vec2::new(160.0, 38.0),
                        )
                    })
                    .inner
                    .clicked();

                if start_clicked {
                    self.start_autoclicker();
                }
                if stop_clicked {
                    self.stop_autoclicker();
                }
            });
        });
    }

    fn draw_recorder_tab(&mut self, ui: &mut egui::Ui) {
        let recording = self.is_recording();
        let playing = self.is_playing();
        let idle = self.is_idle();
        let rec_hk = format_hotkey(&self.config.hotkeys.record_toggle);
        let play_hk = format_hotkey(&self.config.hotkeys.playback_toggle);
        let stop_hk = format_hotkey(&self.config.hotkeys.emergency_stop);

        // 1. Control Card
        theme::card_frame().show(ui, |ui| {
            theme::card_title(ui, "Kontrol Recorder & Playback");

            ui.horizontal_wrapped(|ui| {
                let rec_text = if recording {
                    format!("Stop Record ({rec_hk})")
                } else {
                    format!("Record ({rec_hk})")
                };
                if ui
                    .add_enabled_ui(!playing && !self.is_clicking(), |ui| {
                        theme::styled_button(
                            ui,
                            &rec_text,
                            ACCENT_RECORD,
                            Color32::from_rgb(0xEF, 0x44, 0x44),
                            Vec2::new(126.0, 34.0),
                        )
                    })
                    .inner
                    .clicked()
                {
                    if recording {
                        self.stop_recording();
                    } else {
                        self.start_recording();
                    }
                }

                let play_text = if playing {
                    format!("Stop Play ({play_hk})")
                } else {
                    format!("Play ({play_hk})")
                };
                if ui
                    .add_enabled_ui(!recording && !self.is_clicking() && !self.steps.is_empty(), |ui| {
                        theme::styled_button(
                            ui,
                            &play_text,
                            ACCENT_PLAY,
                            Color32::from_rgb(0x10, 0xB9, 0x81),
                            Vec2::new(112.0, 34.0),
                        )
                    })
                    .inner
                    .clicked()
                {
                    if playing {
                        self.stop_playback();
                    } else {
                        self.start_playback();
                    }
                }

                if ui
                    .add_enabled_ui(recording || playing, |ui| {
                        theme::styled_button(
                            ui,
                            &format!("Stop ({stop_hk})"),
                            ACCENT_DANGER,
                            ACCENT_RECORD,
                            Vec2::new(98.0, 34.0),
                        )
                    })
                    .inner
                    .clicked()
                {
                    self.emergency_stop_all();
                }

                ui.add_space(12.0);

                ui.add_enabled_ui(idle, |ui| {
                    if ui.button("+ Konfigurasi Baru").clicked() {
                        self.request_new_configuration();
                    }
                    if ui.button("Import File...").clicked() {
                        self.import_dialog();
                    }
                    if ui.button("Save As...").clicked() {
                        self.save_as_dialog();
                    }
                    if theme::styled_button(
                        ui,
                        "Simpan (Ctrl+S)",
                        ACCENT_PRIMARY,
                        BORDER_FOCUS,
                        Vec2::new(116.0, 28.0),
                    )
                    .clicked()
                    {
                        self.quick_save();
                    }
                });
            });

            ui.add_space(4.0);
            ui.add_enabled_ui(idle, |ui| {
                ui.horizontal_wrapped(|ui| {
                    if ui
                        .checkbox(
                            &mut self.config.record_mouse_move,
                            "Rekam gerakan kursor bebas",
                        )
                        .changed()
                    {
                        self.save_app_config();
                    }
                    if ui
                        .checkbox(
                            &mut self.config.auto_save_after_record,
                            "Auto-save hasil rekam",
                        )
                        .changed()
                    {
                        self.save_app_config();
                    }
                    if ui
                        .checkbox(
                            &mut self.playback_opts.use_scan_code,
                            "Scan-code mode (Game)",
                        )
                        .changed()
                    {
                        self.is_dirty = true;
                    }
                });

                ui.horizontal_wrapped(|ui| {
                    if ui
                        .add(
                            egui::DragValue::new(&mut self.playback_opts.speed_multiplier)
                                .range(0.1..=10.0)
                                .speed(0.05)
                                .prefix("Speed: ")
                                .suffix("x"),
                        )
                        .changed()
                    {
                        self.is_dirty = true;
                    }

                    let mut loop_inf = self.playback_opts.repeat_mode == RepeatMode::UntilStopped;
                    ui.add_enabled_ui(!loop_inf, |ui| {
                        if ui
                            .add(
                                egui::DragValue::new(&mut self.playback_opts.repeat_count)
                                    .range(1..=100_000)
                                    .prefix("Loop: "),
                            )
                            .changed()
                        {
                            self.is_dirty = true;
                        }
                    });
                    if ui.checkbox(&mut loop_inf, "Loop terus").changed() {
                        self.playback_opts.repeat_mode = if loop_inf {
                            RepeatMode::UntilStopped
                        } else {
                            RepeatMode::Count
                        };
                        self.is_dirty = true;
                    }
                    if ui
                        .add(
                            egui::DragValue::new(&mut self.playback_opts.loop_delay_ms)
                                .range(0..=3_600_000)
                                .speed(50)
                                .prefix("Jeda Loop: ")
                                .suffix(" ms"),
                        )
                        .changed()
                    {
                        self.is_dirty = true;
                    }
                });
            });
        });

        ui.add_space(4.0);

        // 2. Saved Records Library Bar
        theme::card_frame().show(ui, |ui| {
            theme::card_title(ui, "Rekaman Tersimpan (Saved Records)");
            ui.add_enabled_ui(idle, |ui| {
                ui.horizontal_wrapped(|ui| {
                    let selected_label = self
                        .selected_saved_idx
                        .and_then(|idx| self.saved_macros.get(idx))
                        .and_then(|p| p.file_stem())
                        .and_then(|s| s.to_str())
                        .unwrap_or("Pilih rekaman di folder macros/")
                        .to_string();

                    let mut load_idx: Option<usize> = None;
                    egui::ComboBox::from_id_salt("saved_macros_combo")
                        .selected_text(selected_label)
                        .width(240.0)
                        .show_ui(ui, |ui| {
                            for (idx, path) in self.saved_macros.iter().enumerate() {
                                let name = path
                                    .file_stem()
                                    .and_then(|s| s.to_str())
                                    .unwrap_or("macro");
                                if ui
                                    .selectable_value(&mut self.selected_saved_idx, Some(idx), name)
                                    .clicked()
                                {
                                    load_idx = Some(idx);
                                }
                            }
                        });

                    if let Some(idx) = load_idx
                        && let Some(path) = self.saved_macros.get(idx).cloned()
                    {
                        self.load_macro_file(&path, false);
                    }

                    let has_sel = self
                        .selected_saved_idx
                        .and_then(|i| self.saved_macros.get(i))
                        .is_some();

                    if ui
                        .add_enabled(has_sel, egui::Button::new("Muat Rekaman"))
                        .clicked()
                        && let Some(path) = self
                            .selected_saved_idx
                            .and_then(|i| self.saved_macros.get(i))
                            .cloned()
                    {
                        self.load_macro_file(&path, false);
                    }

                    if ui.button("Refresh (F5)").clicked() {
                        self.refresh_all();
                    }
                    if ui.button("Buka Folder").clicked() {
                        self.open_macros_folder();
                    }
                    if ui
                        .add_enabled_ui(has_sel, |ui| {
                            theme::styled_button(
                                ui,
                                "Hapus File",
                                ACCENT_DANGER,
                                ACCENT_RECORD,
                                Vec2::new(82.0, 26.0),
                            )
                        })
                        .inner
                        .clicked()
                        && let Some(target) = self
                            .selected_saved_idx
                            .and_then(|i| self.saved_macros.get(i))
                            .cloned()
                    {
                        self.confirm_modal = Some(ConfirmModal::DeleteSavedFile { target });
                    }
                });
            });
        });

        ui.add_space(4.0);

        // 3. Step Editor Table
        theme::card_frame().show(ui, |ui| {
            theme::card_title(ui, "Editor Daftar Step Makro");

            // Name & Stats Row
            ui.horizontal(|ui| {
                ui.label("Nama Makro:");
                ui.add_enabled_ui(idle, |ui| {
                    if ui
                        .add(egui::TextEdit::singleline(&mut self.macro_name).desired_width(220.0))
                        .changed()
                    {
                        self.is_dirty = true;
                    }
                });

                let file_status = match (&self.current_file_path, self.is_dirty) {
                    (None, _) if !self.steps.is_empty() => "Belum disimpan *".to_string(),
                    (None, _) => "Belum disimpan".to_string(),
                    (Some(p), true) => format!(
                        "{} *",
                        p.file_name().and_then(|n| n.to_str()).unwrap_or("")
                    ),
                    (Some(p), false) => format!(
                        "Tersimpan: {}",
                        p.file_name().and_then(|n| n.to_str()).unwrap_or("")
                    ),
                };
                ui.label(RichText::new(file_status).size(12.0).color(TEXT_SECONDARY));

                let total_delay: u64 = self.steps.iter().map(|s| u64::from(s.delay_ms)).sum();
                let stats = if self.selected_rows.len() > 1 {
                    let sel_delay: u64 = self
                        .selected_rows
                        .iter()
                        .filter_map(|&r| self.steps.get(r))
                        .map(|s| u64::from(s.delay_ms))
                        .sum();
                    format!(
                        "{} dipilih ({sel_delay} ms) • {} step • {:.2} dtk",
                        self.selected_rows.len(),
                        self.steps.len(),
                        total_delay as f64 / 1000.0
                    )
                } else {
                    format!(
                        "{} step • Total delay {} ms ({:.2} dtk)",
                        self.steps.len(),
                        total_delay,
                        total_delay as f64 / 1000.0
                    )
                };
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    ui.label(RichText::new(stats).size(12.0).color(TEXT_SECONDARY));
                });
            });

            ui.add_space(6.0);

            // Table + Tools Side-by-Side
            let avail_height = (ui.available_height() - 6.0).max(160.0);
            let mut open_edit_row: Option<usize> = None;

            ui.horizontal_top(|ui| {
                // Table container
                let table_width = (ui.available_width() - 114.0).max(320.0);
                egui::Frame::new()
                    .fill(BG_INPUT)
                    .stroke(Stroke::new(1.0_f32, BORDER))
                    .corner_radius(egui::CornerRadius::same(8))
                    .show(ui, |ui| {
                        ui.set_min_width(table_width);
                        ui.set_max_width(table_width);
                        ui.set_min_height(avail_height);
                        ui.set_max_height(avail_height);

                        let ctrl_held = ui.input(|i| i.modifiers.ctrl);
                        let shift_held = ui.input(|i| i.modifiers.shift);

                        TableBuilder::new(ui)
                            .striped(true)
                            .resizable(false)
                            .cell_layout(egui::Layout::left_to_right(egui::Align::Center))
                            .sense(egui::Sense::click())
                            .column(Column::exact(42.0))
                            .column(Column::exact(105.0))
                            .column(Column::remainder().at_least(140.0))
                            .column(Column::exact(96.0))
                            .column(Column::exact(84.0))
                            .header(24.0, |mut header| {
                                for title in ["#", "Aksi", "Detail / Tombol", "Koordinat", "Delay (ms)"] {
                                    header.col(|ui| {
                                        ui.label(
                                            RichText::new(title)
                                                .strong()
                                                .size(12.0)
                                                .color(Color32::from_rgb(0xCB, 0xD5, 0xE1)),
                                        );
                                    });
                                }
                            })
                            .body(|body| {
                                body.rows(24.0, self.steps.len(), |mut row| {
                                    let idx = row.index();
                                    let is_selected = self.selected_rows.contains(&idx)
                                        || self.playing_step_idx == Some(idx);
                                    row.set_selected(is_selected);

                                    let step = &self.steps[idx];
                                    let idx_txt = format!("{}", idx + 1);
                                    let action_txt = step.summary_label();
                                    let detail_txt = step.detail_text();
                                    let coord_txt = step.coord_text();
                                    let delay_txt = format!("{}", step.delay_ms);

                                    row.col(|ui| {
                                        ui.label(idx_txt);
                                    });
                                    row.col(|ui| {
                                        ui.label(action_txt);
                                    });
                                    row.col(|ui| {
                                        ui.label(detail_txt);
                                    });
                                    row.col(|ui| {
                                        ui.label(coord_txt);
                                    });
                                    row.col(|ui| {
                                        ui.label(delay_txt);
                                    });

                                    let resp = row.response();
                                    if resp.double_clicked() && idle {
                                        open_edit_row = Some(idx);
                                    } else if resp.clicked() && idle {
                                        if shift_held && let Some(anchor) = self.selection_anchor {
                                            let lo = anchor.min(idx);
                                            let hi = anchor.max(idx);
                                            self.selected_rows.clear();
                                            for r in lo..=hi {
                                                self.selected_rows.insert(r);
                                            }
                                        } else if ctrl_held {
                                            if !self.selected_rows.remove(&idx) {
                                                self.selected_rows.insert(idx);
                                            }
                                            self.selection_anchor = Some(idx);
                                        } else {
                                            self.selected_rows.clear();
                                            self.selected_rows.insert(idx);
                                            self.selection_anchor = Some(idx);
                                        }
                                    }
                                });
                            });
                    });

                // Tools column
                ui.add_enabled_ui(idle, |ui| {
                    ui.vertical(|ui| {
                        let btn_size = Vec2::new(100.0, 28.0);
                        if ui.add_sized(btn_size, egui::Button::new("+ Tambah")).clicked() {
                            self.step_modal = Some(StepEditorModal::new(None, None));
                        }
                        if ui.add_sized(btn_size, egui::Button::new("Edit")).clicked()
                            && let Some(&first) = self.selected_rows.iter().next()
                            && first < self.steps.len()
                        {
                            open_edit_row = Some(first);
                        }
                        if ui.add_sized(btn_size, egui::Button::new("Duplikat")).clicked() {
                            self.duplicate_selected_steps();
                        }
                        if ui.add_sized(btn_size, egui::Button::new("Naik ↑")).clicked() {
                            self.move_selected_steps(-1);
                        }
                        if ui.add_sized(btn_size, egui::Button::new("Turun ↓")).clicked() {
                            self.move_selected_steps(1);
                        }
                        if ui.add_sized(btn_size, egui::Button::new("Hapus")).clicked() {
                            self.delete_selected_steps();
                        }
                        if theme::styled_button(
                            ui,
                            "Clear All",
                            ACCENT_DANGER,
                            ACCENT_RECORD,
                            btn_size,
                        )
                        .clicked()
                            && !self.steps.is_empty()
                        {
                            self.confirm_modal = Some(ConfirmModal::ClearAllSteps);
                        }
                    });
                });
            });

            if let Some(row_idx) = open_edit_row
                && let Some(step) = self.steps.get(row_idx)
            {
                self.step_modal = Some(StepEditorModal::new(Some(step), Some(row_idx)));
            }
        });
    }

    fn draw_hotkeys_tab(&mut self, ui: &mut egui::Ui, ctx: &egui::Context) {
        theme::card_frame().show(ui, |ui| {
            theme::card_title(ui, "Pengaturan Global Hotkey");
            ui.label(
                RichText::new(
                    "Klik tombol di bawah lalu tekan tombol/kombinasi baru (contoh: F6, \\, Ctrl+Shift+R). \
                     Hotkey tetap aktif walaupun aplikasi di-minimize.",
                )
                .size(12.0)
                .color(TEXT_SECONDARY),
            );
            ui.add_space(8.0);

            egui::Grid::new("hotkeys_grid")
                .num_columns(2)
                .spacing([16.0, 10.0])
                .show(ui, |ui| {
                    let rows = [
                        (
                            "Auto Clicker Start / Stop:",
                            HotkeySlot::AutoClicker,
                            format_hotkey(&self.config.hotkeys.autoclicker_toggle),
                        ),
                        (
                            "Macro Record Start / Stop:",
                            HotkeySlot::Record,
                            format_hotkey(&self.config.hotkeys.record_toggle),
                        ),
                        (
                            "Macro Play / Stop:",
                            HotkeySlot::Playback,
                            format_hotkey(&self.config.hotkeys.playback_toggle),
                        ),
                        (
                            "Emergency Stop Semua:",
                            HotkeySlot::EmergencyStop,
                            format_hotkey(&self.config.hotkeys.emergency_stop),
                        ),
                    ];

                    for (label, slot, current_txt) in rows {
                        ui.label(label);
                        let is_listening = self.capturing_hotkey_slot == Some(slot);
                        let btn_text = if is_listening {
                            "Tekan tombol... (Esc batal)".to_string()
                        } else {
                            current_txt
                        };
                        let fill = if is_listening {
                            SELECTION_BG
                        } else {
                            BG_SURFACE
                        };
                        let border = if is_listening { BORDER_FOCUS } else { BORDER };

                        if ui
                            .add(
                                egui::Button::new(RichText::new(btn_text).strong())
                                    .fill(fill)
                                    .stroke(Stroke::new(1.0_f32, border))
                                    .min_size(Vec2::new(200.0, 30.0)),
                            )
                            .clicked()
                        {
                            if is_listening {
                                self.capturing_hotkey_slot = None;
                                self.hooks.cancel_key_capture();
                            } else {
                                self.capturing_hotkey_slot = Some(slot);
                                self.hooks.begin_key_capture(KeyCaptureMode::Hotkey);
                            }
                        }
                        ui.end_row();
                    }
                });

            if self.has_hotkey_conflict() {
                ui.add_space(6.0);
                ui.label(
                    RichText::new(
                        "Peringatan: Ada dua aksi yang memakai hotkey sama; ubah salah satu agar tidak bentrok.",
                    )
                    .strong()
                    .color(Color32::from_rgb(0xF5, 0x9E, 0x0B)),
                );
            }

            ui.add_space(8.0);
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Min), |ui| {
                if ui.button("Reset Hotkey Default (F6–F9)").clicked() {
                    self.capturing_hotkey_slot = None;
                    self.hooks.cancel_key_capture();
                    self.config.hotkeys = HotkeyConfig::default();
                    self.hooks.set_hotkeys(Self::hotkey_map(&self.config.hotkeys));
                    self.save_app_config();
                    self.status_message = "Hotkey dikembalikan ke default (F6–F9).".to_string();
                }
            });
        });

        ui.add_space(4.0);

        theme::card_frame().show(ui, |ui| {
            theme::card_title(ui, "Preferensi Jendela & Perekaman");
            let mut changed = false;

            if ui
                .checkbox(
                    &mut self.config.always_on_top,
                    "Always on Top (selalu tampil di atas jendela lain)",
                )
                .changed()
            {
                changed = true;
                self.applied_always_on_top = self.config.always_on_top;
                let level = if self.config.always_on_top {
                    egui::WindowLevel::AlwaysOnTop
                } else {
                    egui::WindowLevel::Normal
                };
                ctx.send_viewport_cmd(egui::ViewportCommand::WindowLevel(level));
            }

            ui.horizontal(|ui| {
                ui.label("Filter Gerakan Mouse — Interval min:");
                changed |= ui
                    .add(
                        egui::DragValue::new(&mut self.config.mouse_move_interval_ms)
                            .range(5..=500)
                            .suffix(" ms"),
                    )
                    .changed();
                ui.label("Jarak min:");
                changed |= ui
                    .add(
                        egui::DragValue::new(&mut self.config.mouse_move_min_distance)
                            .range(1..=100)
                            .suffix(" px"),
                    )
                    .changed();
            });

            if changed {
                self.save_app_config();
            }
        });

        ui.add_space(8.0);
        ui.label(
            RichText::new(
                "Tips: Jika target adalah game atau aplikasi yang berjalan sebagai Administrator, \
                 jalankan Makro Studio dengan 'Run as administrator' agar simulasi input & hotkey diizinkan.",
            )
            .size(12.0)
            .color(TEXT_SECONDARY),
        );
    }

    fn draw_modals(&mut self, ctx: &egui::Context) {
        // 1. Step Editor Modal
        if let Some(mut modal) = self.step_modal.take() {
            let action = show_step_editor_modal(ctx, &mut modal);
            match action {
                StepModalAction::None => {
                    self.step_modal = Some(modal);
                }
                StepModalAction::Save(edit_idx, step) => {
                    self.hooks.cancel_key_capture();
                    if let Some(idx) = edit_idx {
                        if idx < self.steps.len() {
                            self.steps[idx] = step;
                            self.selected_rows.clear();
                            self.selected_rows.insert(idx);
                        }
                    } else {
                        let insert_at = self
                            .selected_rows
                            .iter()
                            .copied()
                            .max()
                            .map(|m| m + 1)
                            .unwrap_or(self.steps.len())
                            .min(self.steps.len());
                        self.steps.insert(insert_at, step);
                        self.selected_rows.clear();
                        self.selected_rows.insert(insert_at);
                    }
                    self.is_dirty = true;
                }
                StepModalAction::Cancel => {
                    self.hooks.cancel_key_capture();
                }
                StepModalAction::RequestPickCoord => {
                    self.step_modal = Some(modal);
                    self.begin_pick(ctx, PickTarget::StepDialog);
                }
                StepModalAction::RequestCaptureKey => {
                    self.step_modal = Some(modal);
                    self.hooks.begin_key_capture(KeyCaptureMode::SingleKey);
                }
                StepModalAction::CancelCaptureKey => {
                    self.step_modal = Some(modal);
                    self.hooks.cancel_key_capture();
                }
            }
        }

        // 2. New Configuration Modal
        if let Some(mut modal) = self.new_config_modal.take() {
            match show_new_config_modal(ctx, &mut modal) {
                NewConfigAction::None => {
                    self.new_config_modal = Some(modal);
                }
                NewConfigAction::Create { name, copy_steps } => {
                    self.apply_new_configuration(name, copy_steps);
                }
                NewConfigAction::Cancel => {}
            }
        }

        // 3. Confirmation Modal
        if let Some(modal) = self.confirm_modal.take() {
            match show_confirm_modal(ctx, &modal) {
                ConfirmAction::None => {
                    self.confirm_modal = Some(modal);
                }
                ConfirmAction::Yes => match modal {
                    ConfirmModal::UnsavedBeforeNew { .. } => {
                        if self.quick_save() {
                            self.open_new_config_modal();
                        }
                    }
                    ConfirmModal::OverwriteFile { target } => {
                        self.save_to_path(&target);
                    }
                    ConfirmModal::DeleteSavedFile { target } => {
                        if let Err(err) = std::fs::remove_file(&target) {
                            self.status_message = format!("Gagal menghapus file: {err}");
                        } else {
                            if self.current_file_path.as_ref() == Some(&target) {
                                self.current_file_path = None;
                                self.is_dirty = !self.steps.is_empty();
                                self.config.last_macro_path.clear();
                                self.save_app_config();
                            }
                            self.refresh_saved_list(None);
                            self.status_message = format!(
                                "File rekaman dihapus: {}",
                                target.file_name().and_then(|n| n.to_str()).unwrap_or("")
                            );
                        }
                    }
                    ConfirmModal::ClearAllSteps => {
                        self.steps.clear();
                        self.selected_rows.clear();
                        self.selection_anchor = None;
                        self.current_file_path = None;
                        self.is_dirty = false;
                        self.status_message = "Semua step dihapus.".to_string();
                    }
                },
                ConfirmAction::No => match modal {
                    ConfirmModal::UnsavedBeforeNew { .. } => {
                        self.open_new_config_modal();
                    }
                    ConfirmModal::OverwriteFile { .. } => {
                        self.save_as_dialog();
                    }
                    ConfirmModal::DeleteSavedFile { .. } | ConfirmModal::ClearAllSteps => {}
                },
                ConfirmAction::Cancel => {}
            }
        }
    }
}

impl eframe::App for MakroStudioApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.process_events(ctx);
        self.handle_keyboard_shortcuts(ctx);

        // Bottom Status Bar
        egui::TopBottomPanel::bottom("status_bar")
            .frame(
                egui::Frame::new()
                    .fill(BG_SURFACE_ALT)
                    .stroke(Stroke::new(1.0_f32, BORDER))
                    .inner_margin(egui::Margin::symmetric(14, 6)),
            )
            .show(ctx, |ui| {
                ui.label(
                    RichText::new(&self.status_message)
                        .size(12.0)
                        .color(TEXT_SECONDARY),
                );
            });

        // Main Content
        egui::CentralPanel::default()
            .frame(
                egui::Frame::new()
                    .fill(theme::BG_WINDOW)
                    .inner_margin(egui::Margin::symmetric(14, 12)),
            )
            .show(ctx, |ui| {
                self.draw_header(ui);
                ui.add_space(10.0);
                self.draw_tab_bar(ui);
                ui.add_space(8.0);

                match self.active_tab {
                    ActiveTab::AutoClicker => self.draw_autoclicker_tab(ui, ctx),
                    ActiveTab::Recorder => self.draw_recorder_tab(ui),
                    ActiveTab::Hotkeys => self.draw_hotkeys_tab(ui, ctx),
                }
            });

        self.draw_modals(ctx);
    }

    fn on_exit(&mut self, _gl: Option<&eframe::glow::Context>) {
        self.emergency_stop_all();
        self.save_app_config();
        self.hooks.stop();
    }
}
