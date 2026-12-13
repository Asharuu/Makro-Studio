//! Modal dialog states and egui renderers for Step Editor, New Configuration, and Confirmations.

use crate::core::keys::{
    get_scan_code, is_extended_vk, name_to_vk, selectable_key_names, vk_to_name,
};
use crate::core::models::{MODIFIER_ORDER, MacroStep, MouseButton, StepType};
use crate::ui::theme::{self, ACCENT_DANGER, ACCENT_PRIMARY, TEXT_SECONDARY};
use eframe::egui::{self, Color32, RichText, Vec2};
use std::path::PathBuf;

pub struct StepEditorModal {
    pub edit_index: Option<usize>,
    pub step_type: StepType,
    pub delay_ms: u32,
    pub button: MouseButton,
    pub click_count: u32,
    pub x: i32,
    pub y: i32,
    pub scroll_delta: i32,
    pub key_name: String,
    pub vk_code: u32,
    pub scan_code: u32,
    pub extended: bool,
    pub mod_ctrl: bool,
    pub mod_shift: bool,
    pub mod_alt: bool,
    pub mod_win: bool,
    pub key_options: Vec<String>,
    pub capturing_key: bool,
}

impl StepEditorModal {
    pub fn new(step: Option<&MacroStep>, edit_index: Option<usize>) -> Self {
        let mut key_options = selectable_key_names();
        if let Some(s) = step {
            let key_name = if !s.key_name.is_empty() {
                s.key_name.clone()
            } else if s.vk_code > 0 {
                vk_to_name(s.vk_code)
            } else {
                "A".to_string()
            };
            if !key_options.contains(&key_name) {
                key_options.push(key_name.clone());
            }
            let vk = if s.vk_code > 0 {
                s.vk_code
            } else {
                name_to_vk(&key_name)
            };
            Self {
                edit_index,
                step_type: s.step_type,
                delay_ms: s.delay_ms,
                button: s.button,
                click_count: s.click_count.clamp(1, 5),
                x: s.x,
                y: s.y,
                scroll_delta: if s.scroll_delta == 0 {
                    120
                } else {
                    s.scroll_delta
                },
                key_name,
                vk_code: vk,
                scan_code: s.scan_code,
                extended: s.extended,
                mod_ctrl: s.modifiers.iter().any(|m| m == "Ctrl"),
                mod_shift: s.modifiers.iter().any(|m| m == "Shift"),
                mod_alt: s.modifiers.iter().any(|m| m == "Alt"),
                mod_win: s.modifiers.iter().any(|m| m == "Win"),
                key_options,
                capturing_key: false,
            }
        } else {
            Self {
                edit_index: None,
                step_type: StepType::MouseClick,
                delay_ms: 50,
                button: MouseButton::Left,
                click_count: 1,
                x: 0,
                y: 0,
                scroll_delta: 120,
                key_name: "A".to_string(),
                vk_code: 0x41,
                scan_code: get_scan_code(0x41),
                extended: false,
                mod_ctrl: false,
                mod_shift: false,
                mod_alt: false,
                mod_win: false,
                key_options,
                capturing_key: false,
            }
        }
    }

    pub fn apply_captured_key(&mut self, vk: u32, scan: u32, extended: bool) {
        let name = vk_to_name(vk);
        if !self.key_options.contains(&name) {
            self.key_options.push(name.clone());
        }
        self.key_name = name;
        self.vk_code = vk;
        self.scan_code = if scan > 0 { scan } else { get_scan_code(vk) };
        self.extended = extended;
        self.capturing_key = false;
    }

    pub fn build_step(&self) -> MacroStep {
        let mut step = MacroStep::new(self.step_type);
        match self.step_type {
            StepType::Delay => {
                step.delay_ms = self.delay_ms.max(1);
            }
            StepType::MouseMove
            | StepType::MouseDown
            | StepType::MouseUp
            | StepType::MouseClick
            | StepType::MouseScroll => {
                step.delay_ms = self.delay_ms;
                step.x = self.x;
                step.y = self.y;
                step.button = self.button;
                step.click_count = self.click_count.max(1);
                step.scroll_delta = if self.step_type == StepType::MouseScroll {
                    self.scroll_delta
                } else {
                    0
                };
            }
            StepType::KeyDown | StepType::KeyUp | StepType::KeyPress => {
                let vk = if self.vk_code > 0 {
                    self.vk_code
                } else {
                    name_to_vk(&self.key_name)
                };
                let scan = if self.scan_code > 0 {
                    self.scan_code
                } else {
                    get_scan_code(vk)
                };
                let mut mods = Vec::new();
                if self.step_type == StepType::KeyPress {
                    for (m, enabled) in [
                        (MODIFIER_ORDER[0], self.mod_ctrl),
                        (MODIFIER_ORDER[1], self.mod_shift),
                        (MODIFIER_ORDER[2], self.mod_alt),
                        (MODIFIER_ORDER[3], self.mod_win),
                    ] {
                        if enabled {
                            mods.push(m.to_string());
                        }
                    }
                }
                step.delay_ms = self.delay_ms;
                step.vk_code = vk;
                step.scan_code = scan;
                step.key_name = if vk > 0 {
                    vk_to_name(vk)
                } else {
                    self.key_name.clone()
                };
                step.extended = self.extended || is_extended_vk(vk);
                step.modifiers = mods;
            }
        }
        step
    }
}

pub enum StepModalAction {
    None,
    Save(Option<usize>, MacroStep),
    Cancel,
    RequestPickCoord,
    RequestCaptureKey,
    CancelCaptureKey,
}

pub fn show_step_editor_modal(
    ctx: &egui::Context,
    modal: &mut StepEditorModal,
) -> StepModalAction {
    let mut action = StepModalAction::None;
    let title = if modal.edit_index.is_some() {
        "Edit Step Makro"
    } else {
        "Tambah Step Makro"
    };

    egui::Window::new(title)
        .collapsible(false)
        .resizable(false)
        .anchor(egui::Align2::CENTER_CENTER, Vec2::ZERO)
        .min_width(430.0)
        .show(ctx, |ui| {
            egui::Grid::new("step_editor_grid")
                .num_columns(2)
                .spacing([12.0, 10.0])
                .show(ui, |ui| {
                    ui.label("Tipe Aksi:");
                    egui::ComboBox::from_id_salt("step_type_combo")
                        .selected_text(modal.step_type.summary_label())
                        .width(240.0)
                        .show_ui(ui, |ui| {
                            for &(label, stype) in StepType::ALL_DISPLAY {
                                ui.selectable_value(&mut modal.step_type, stype, label);
                            }
                        });
                    ui.end_row();

                    ui.label("Delay Sebelum Aksi:");
                    ui.add(
                        egui::DragValue::new(&mut modal.delay_ms)
                            .range(0..=3_600_000)
                            .speed(10)
                            .suffix(" ms"),
                    );
                    ui.end_row();

                    if modal.step_type.has_button() {
                        ui.label("Tombol Mouse:");
                        egui::ComboBox::from_id_salt("step_mouse_btn")
                            .selected_text(modal.button.label())
                            .show_ui(ui, |ui| {
                                ui.selectable_value(&mut modal.button, MouseButton::Left, "Left");
                                ui.selectable_value(&mut modal.button, MouseButton::Right, "Right");
                                ui.selectable_value(
                                    &mut modal.button,
                                    MouseButton::Middle,
                                    "Middle",
                                );
                            });
                        ui.end_row();
                    }

                    if modal.step_type == StepType::MouseClick {
                        ui.label("Jumlah Klik:");
                        ui.add(egui::DragValue::new(&mut modal.click_count).range(1..=5));
                        ui.end_row();
                    }

                    if modal.step_type.has_coords() {
                        ui.label("Koordinat:");
                        ui.horizontal(|ui| {
                            ui.add(
                                egui::DragValue::new(&mut modal.x)
                                    .range(-20_000..=20_000)
                                    .prefix("X: "),
                            );
                            ui.add(
                                egui::DragValue::new(&mut modal.y)
                                    .range(-20_000..=20_000)
                                    .prefix("Y: "),
                            );
                            if ui.button("Pick").clicked() {
                                action = StepModalAction::RequestPickCoord;
                            }
                        });
                        ui.end_row();
                    }

                    if modal.step_type == StepType::MouseScroll {
                        ui.label("Delta Scroll:");
                        ui.add(
                            egui::DragValue::new(&mut modal.scroll_delta)
                                .range(-2400..=2400)
                                .speed(120),
                        );
                        ui.end_row();
                    }

                    if modal.step_type.has_key() {
                        ui.label("Tombol Keyboard:");
                        ui.horizontal(|ui| {
                            let mut changed_key = false;
                            egui::ComboBox::from_id_salt("step_key_combo")
                                .selected_text(&modal.key_name)
                                .width(130.0)
                                .show_ui(ui, |ui| {
                                    for name in &modal.key_options {
                                        if ui
                                            .selectable_value(
                                                &mut modal.key_name,
                                                name.clone(),
                                                name,
                                            )
                                            .changed()
                                        {
                                            changed_key = true;
                                        }
                                    }
                                });
                            if changed_key {
                                let vk = name_to_vk(&modal.key_name);
                                if vk > 0 {
                                    modal.vk_code = vk;
                                    modal.scan_code = get_scan_code(vk);
                                    modal.extended = is_extended_vk(vk);
                                }
                            }
                            let cap_txt = if modal.capturing_key {
                                "Tekan tombol... (Esc batal)"
                            } else {
                                "Tangkap Tombol"
                            };
                            if ui.button(cap_txt).clicked() {
                                if modal.capturing_key {
                                    modal.capturing_key = false;
                                    action = StepModalAction::CancelCaptureKey;
                                } else {
                                    modal.capturing_key = true;
                                    action = StepModalAction::RequestCaptureKey;
                                }
                            }
                        });
                        ui.end_row();
                    }

                    if modal.step_type == StepType::KeyPress {
                        ui.label("Modifier:");
                        ui.horizontal(|ui| {
                            ui.checkbox(&mut modal.mod_ctrl, "Ctrl");
                            ui.checkbox(&mut modal.mod_shift, "Shift");
                            ui.checkbox(&mut modal.mod_alt, "Alt");
                            ui.checkbox(&mut modal.mod_win, "Win");
                        });
                        ui.end_row();
                    }
                });

            ui.add_space(10.0);
            ui.separator();
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    if theme::styled_button(
                        ui,
                        "Simpan",
                        ACCENT_PRIMARY,
                        theme::BORDER_FOCUS,
                        Vec2::new(90.0, 30.0),
                    )
                    .clicked()
                    {
                        action = StepModalAction::Save(modal.edit_index, modal.build_step());
                    }
                    if ui
                        .add_sized(Vec2::new(80.0, 30.0), egui::Button::new("Batal"))
                        .clicked()
                    {
                        action = StepModalAction::Cancel;
                    }
                });
            });
        });

    action
}

pub struct NewConfigModal {
    pub name: String,
    pub current_macro_name: String,
    pub has_current_steps: bool,
    pub copy_steps: bool,
    pub show_empty_error: bool,
}

pub enum NewConfigAction {
    None,
    Create { name: String, copy_steps: bool },
    Cancel,
}

pub fn show_new_config_modal(
    ctx: &egui::Context,
    modal: &mut NewConfigModal,
) -> NewConfigAction {
    let mut action = NewConfigAction::None;

    egui::Window::new("Tambah Konfigurasi Baru")
        .collapsible(false)
        .resizable(false)
        .anchor(egui::Align2::CENTER_CENTER, Vec2::ZERO)
        .min_width(400.0)
        .show(ctx, |ui| {
            ui.label(
                RichText::new("Buat konfigurasi makro baru untuk rekaman atau step manual:")
                    .color(TEXT_SECONDARY),
            );
            ui.add_space(8.0);
            ui.label(RichText::new("Nama Konfigurasi:").strong());
            let resp = ui.add(
                egui::TextEdit::singleline(&mut modal.name)
                    .desired_width(370.0)
                    .hint_text("Contoh: Demo Kanan 3 Hit"),
            );
            if resp.changed() {
                modal.show_empty_error = false;
            }
            if modal.show_empty_error {
                ui.label(
                    RichText::new("Nama konfigurasi tidak boleh kosong.")
                        .color(Color32::from_rgb(0xEF, 0x44, 0x44))
                        .size(11.5),
                );
            }

            if modal.has_current_steps {
                ui.add_space(6.0);
                ui.checkbox(
                    &mut modal.copy_steps,
                    format!(
                        "Salin aksi ({}) ke konfigurasi baru",
                        modal.current_macro_name
                    ),
                );
            }

            ui.add_space(12.0);
            ui.horizontal(|ui| {
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    let create_clicked = theme::styled_button(
                        ui,
                        "Buat Konfigurasi",
                        ACCENT_PRIMARY,
                        theme::BORDER_FOCUS,
                        Vec2::new(130.0, 30.0),
                    )
                    .clicked()
                        || (resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)));

                    if create_clicked {
                        let trimmed = modal.name.trim().to_string();
                        if trimmed.is_empty() {
                            modal.show_empty_error = true;
                        } else {
                            action = NewConfigAction::Create {
                                name: trimmed,
                                copy_steps: modal.has_current_steps && modal.copy_steps,
                            };
                        }
                    }
                    if ui
                        .add_sized(Vec2::new(80.0, 30.0), egui::Button::new("Batal"))
                        .clicked()
                    {
                        action = NewConfigAction::Cancel;
                    }
                });
            });
        });

    action
}

pub enum ConfirmModal {
    UnsavedBeforeNew { macro_name: String },
    OverwriteFile { target: PathBuf },
    DeleteSavedFile { target: PathBuf },
    ClearAllSteps,
}

pub enum ConfirmAction {
    None,
    Yes,
    No,
    Cancel,
}

pub fn show_confirm_modal(ctx: &egui::Context, modal: &ConfirmModal) -> ConfirmAction {
    let mut action = ConfirmAction::None;

    let (title, body, yes_label, no_label, has_cancel, danger_yes) = match modal {
        ConfirmModal::UnsavedBeforeNew { macro_name } => (
            "Konfigurasi Belum Disimpan",
            format!(
                "Ada perubahan yang belum disimpan pada makro '{macro_name}'.\n\n\
                 Apakah Anda ingin menyimpan perubahan sebelum membuat konfigurasi baru?"
            ),
            "Simpan Dulu",
            "Abaikan",
            true,
            false,
        ),
        ConfirmModal::OverwriteFile { target } => (
            "File Sudah Ada",
            format!(
                "File '{}' sudah ada di folder macros.\nTimpa file ini?",
                target
                    .file_name()
                    .and_then(|n| n.to_str())
                    .unwrap_or("macro.json")
            ),
            "Timpa",
            "Save As...",
            true,
            false,
        ),
        ConfirmModal::DeleteSavedFile { target } => (
            "Hapus File Rekaman",
            format!(
                "Hapus file '{}' dari folder macros?",
                target
                    .file_name()
                    .and_then(|n| n.to_str())
                    .unwrap_or("macro.json")
            ),
            "Hapus",
            "Batal",
            false,
            true,
        ),
        ConfirmModal::ClearAllSteps => (
            "Hapus Semua Step",
            "Yakin ingin menghapus seluruh daftar step makro ini?".to_string(),
            "Hapus Semua",
            "Batal",
            false,
            true,
        ),
    };

    egui::Window::new(title)
        .collapsible(false)
        .resizable(false)
        .anchor(egui::Align2::CENTER_CENTER, Vec2::ZERO)
        .min_width(380.0)
        .show(ctx, |ui| {
            ui.label(body);
            ui.add_space(14.0);
            ui.horizontal(|ui| {
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    let (fill, border) = if danger_yes {
                        (ACCENT_DANGER, theme::ACCENT_RECORD)
                    } else {
                        (ACCENT_PRIMARY, theme::BORDER_FOCUS)
                    };
                    if theme::styled_button(ui, yes_label, fill, border, Vec2::new(96.0, 30.0))
                        .clicked()
                    {
                        action = ConfirmAction::Yes;
                    }
                    if ui
                        .add_sized(Vec2::new(86.0, 30.0), egui::Button::new(no_label))
                        .clicked()
                    {
                        action = ConfirmAction::No;
                    }
                    if has_cancel
                        && ui
                            .add_sized(Vec2::new(76.0, 30.0), egui::Button::new("Batal"))
                            .clicked()
                    {
                        action = ConfirmAction::Cancel;
                    }
                });
            });
        });

    action
}
