#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use eframe::egui;
use makro_studio::ui::app::MakroStudioApp;

fn load_app_icon() -> Option<egui::IconData> {
    let bytes = include_bytes!("../assets/app.png");
    let img = image::load_from_memory(bytes).ok()?.into_rgba8();
    let (width, height) = img.dimensions();
    Some(egui::IconData {
        rgba: img.into_raw(),
        width,
        height,
    })
}

fn main() -> eframe::Result {
    let mut viewport = egui::ViewportBuilder::default()
        .with_inner_size([880.0, 650.0])
        .with_min_inner_size([760.0, 560.0])
        .with_title("Makro Studio — Auto Clicker & Macro Recorder");

    if let Some(icon) = load_app_icon() {
        viewport = viewport.with_icon(icon);
    }

    let options = eframe::NativeOptions {
        viewport,
        ..Default::default()
    };

    eframe::run_native(
        "Makro Studio",
        options,
        Box::new(|cc| Ok(Box::new(MakroStudioApp::new(cc)))),
    )
}
