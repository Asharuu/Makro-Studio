//! HIG-aligned dark slate design tokens and egui theme helpers for Makro Studio.

use eframe::egui::{self, Color32, CornerRadius, Margin, RichText, Stroke, Vec2, Visuals};

pub const BG_WINDOW: Color32 = Color32::from_rgb(0x0F, 0x17, 0x2A);
pub const BG_SURFACE: Color32 = Color32::from_rgb(0x1E, 0x29, 0x3B);
pub const BG_SURFACE_ALT: Color32 = Color32::from_rgb(0x16, 0x20, 0x32);
pub const BG_INPUT: Color32 = Color32::from_rgb(0x0B, 0x12, 0x20);
pub const BORDER: Color32 = Color32::from_rgb(0x33, 0x41, 0x55);
pub const BORDER_FOCUS: Color32 = Color32::from_rgb(0x3B, 0x82, 0xF6);

pub const TEXT_PRIMARY: Color32 = Color32::from_rgb(0xF8, 0xFA, 0xFC);
pub const TEXT_SECONDARY: Color32 = Color32::from_rgb(0x94, 0xA3, 0xB8);
pub const TEXT_MUTED: Color32 = Color32::from_rgb(0x64, 0x74, 0x8B);

pub const ACCENT_PRIMARY: Color32 = Color32::from_rgb(0x25, 0x63, 0xEB);
pub const ACCENT_RECORD: Color32 = Color32::from_rgb(0xDC, 0x26, 0x26);
pub const ACCENT_PLAY: Color32 = Color32::from_rgb(0x05, 0x96, 0x69);
pub const ACCENT_WARN: Color32 = Color32::from_rgb(0xD9, 0x77, 0x06);
pub const ACCENT_DANGER: Color32 = Color32::from_rgb(0x7F, 0x1D, 0x1D);
pub const SELECTION_BG: Color32 = Color32::from_rgb(0x1E, 0x3A, 0x8A);

pub fn apply_theme(ctx: &egui::Context) {
    let mut visuals = Visuals::dark();
    visuals.panel_fill = BG_WINDOW;
    visuals.window_fill = BG_SURFACE;
    visuals.extreme_bg_color = BG_INPUT;
    visuals.faint_bg_color = BG_SURFACE_ALT;
    visuals.code_bg_color = BG_INPUT;

    visuals.window_stroke = Stroke::new(1.0_f32, BORDER);
    visuals.window_corner_radius = CornerRadius::same(10);

    visuals.selection.bg_fill = SELECTION_BG;
    visuals.selection.stroke = Stroke::new(1.0_f32, BORDER_FOCUS);

    visuals.widgets.noninteractive.bg_fill = BG_SURFACE;
    visuals.widgets.noninteractive.weak_bg_fill = BG_SURFACE_ALT;
    visuals.widgets.noninteractive.bg_stroke = Stroke::new(1.0_f32, BORDER);
    visuals.widgets.noninteractive.fg_stroke = Stroke::new(1.0_f32, TEXT_PRIMARY);
    visuals.widgets.noninteractive.corner_radius = CornerRadius::same(6);

    visuals.widgets.inactive.bg_fill = BG_SURFACE;
    visuals.widgets.inactive.weak_bg_fill = BG_SURFACE;
    visuals.widgets.inactive.bg_stroke = Stroke::new(1.0_f32, BORDER);
    visuals.widgets.inactive.fg_stroke = Stroke::new(1.0_f32, TEXT_PRIMARY);
    visuals.widgets.inactive.corner_radius = CornerRadius::same(6);

    visuals.widgets.hovered.bg_fill = Color32::from_rgb(0x28, 0x35, 0x48);
    visuals.widgets.hovered.weak_bg_fill = Color32::from_rgb(0x28, 0x35, 0x48);
    visuals.widgets.hovered.bg_stroke = Stroke::new(1.0_f32, Color32::from_rgb(0x47, 0x55, 0x69));
    visuals.widgets.hovered.fg_stroke = Stroke::new(1.0_f32, Color32::WHITE);
    visuals.widgets.hovered.corner_radius = CornerRadius::same(6);

    visuals.widgets.active.bg_fill = Color32::from_rgb(0x1A, 0x24, 0x36);
    visuals.widgets.active.weak_bg_fill = Color32::from_rgb(0x1A, 0x24, 0x36);
    visuals.widgets.active.bg_stroke = Stroke::new(1.0_f32, BORDER_FOCUS);
    visuals.widgets.active.fg_stroke = Stroke::new(1.0_f32, Color32::WHITE);
    visuals.widgets.active.corner_radius = CornerRadius::same(6);

    ctx.set_visuals(visuals);

    let mut style = (*ctx.style()).clone();
    style.spacing.item_spacing = Vec2::new(8.0, 8.0);
    style.spacing.button_padding = Vec2::new(12.0, 6.0);
    style.spacing.window_margin = Margin::same(14);
    ctx.set_style(style);
}

pub fn card_frame() -> egui::Frame {
    egui::Frame::new()
        .fill(BG_SURFACE)
        .stroke(Stroke::new(1.0_f32, BORDER))
        .corner_radius(CornerRadius::same(10))
        .inner_margin(Margin::symmetric(14, 12))
}

pub fn card_title(ui: &mut egui::Ui, title: &str) {
    ui.label(
        RichText::new(title)
            .strong()
            .size(13.5)
            .color(Color32::from_rgb(0xCB, 0xD5, 0xE1)),
    );
    ui.add_space(4.0);
}

pub fn styled_button(
    ui: &mut egui::Ui,
    text: &str,
    fill: Color32,
    border: Color32,
    min_size: Vec2,
) -> egui::Response {
    ui.add(
        egui::Button::new(RichText::new(text).strong().color(Color32::WHITE))
            .fill(fill)
            .stroke(Stroke::new(1.0_f32, border))
            .min_size(min_size),
    )
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BadgeState {
    Idle,
    Recording,
    Playing,
    Clicking,
    Picking,
}

pub fn draw_status_badge(ui: &mut egui::Ui, state: BadgeState) {
    let (label, bg, border, fg) = match state {
        BadgeState::Idle => ("IDLE", BG_SURFACE, BORDER, TEXT_SECONDARY),
        BadgeState::Recording => (
            "RECORDING",
            Color32::from_rgba_unmultiplied(220, 38, 38, 52),
            Color32::from_rgb(0xEF, 0x44, 0x44),
            Color32::from_rgb(0xFC, 0xA5, 0xA5),
        ),
        BadgeState::Playing => (
            "PLAYING",
            Color32::from_rgba_unmultiplied(5, 150, 105, 52),
            Color32::from_rgb(0x10, 0xB9, 0x81),
            Color32::from_rgb(0x6E, 0xE7, 0xB7),
        ),
        BadgeState::Clicking => (
            "AUTO CLICKING",
            Color32::from_rgba_unmultiplied(37, 99, 235, 56),
            Color32::from_rgb(0x60, 0xA5, 0xFA),
            Color32::from_rgb(0x93, 0xC5, 0xFD),
        ),
        BadgeState::Picking => (
            "PICKING",
            Color32::from_rgba_unmultiplied(217, 119, 6, 56),
            Color32::from_rgb(0xF5, 0x9E, 0x0B),
            Color32::from_rgb(0xFC, 0xD3, 0x4D),
        ),
    };

    egui::Frame::new()
        .fill(bg)
        .stroke(Stroke::new(1.0_f32, border))
        .corner_radius(CornerRadius::same(12))
        .inner_margin(Margin::symmetric(12, 4))
        .show(ui, |ui| {
            ui.label(RichText::new(label).strong().size(12.0).color(fg));
        });
}
