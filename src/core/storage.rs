//! JSON persistence for macro documents, macro library, and application configuration.

use crate::core::models::{AppConfig, MacroDocument};
use std::fs;
use std::path::{Path, PathBuf};
use thiserror::Error;

pub const DEFAULT_CONFIG_FILENAME: &str = "makro_config.json";
pub const DEFAULT_MACROS_DIRNAME: &str = "macros";

#[derive(Debug, Error)]
pub enum StorageError {
    #[error("I/O error: {0}")]
    Io(#[from] std::io::Error),
    #[error("Format file JSON tidak valid: {0}")]
    Json(#[from] serde_json::Error),
}

pub fn default_app_dir() -> PathBuf {
    std::env::current_dir().unwrap_or_else(|_| PathBuf::from("."))
}

pub fn default_config_path() -> PathBuf {
    default_app_dir().join(DEFAULT_CONFIG_FILENAME)
}

pub fn default_macros_dir() -> PathBuf {
    default_app_dir().join(DEFAULT_MACROS_DIRNAME)
}

pub fn sanitize_macro_filename(name: &str) -> String {
    let mut cleaned = String::with_capacity(name.len());
    let mut prev_underscore = false;
    for ch in name.chars() {
        let invalid = matches!(
            ch,
            '<' | '>' | ':' | '"' | '/' | '\\' | '|' | '?' | '*' | '\x00'..='\x1f'
        );
        if invalid {
            if !prev_underscore {
                cleaned.push('_');
                prev_underscore = true;
            }
        } else {
            cleaned.push(ch);
            prev_underscore = false;
        }
    }
    let mut trimmed = cleaned.trim().trim_end_matches('.').to_string();
    if trimmed.is_empty() {
        trimmed = "Untitled Macro".to_string();
    }
    if !trimmed.to_ascii_lowercase().ends_with(".json") {
        trimmed.push_str(".json");
    }
    trimmed
}

pub fn list_saved_macros(macros_dir: Option<&Path>) -> Vec<PathBuf> {
    let target_dir = macros_dir
        .map(PathBuf::from)
        .unwrap_or_else(default_macros_dir);
    let Ok(entries) = fs::read_dir(&target_dir) else {
        return Vec::new();
    };
    let mut files: Vec<(PathBuf, std::time::SystemTime)> = entries
        .flatten()
        .map(|e| e.path())
        .filter(|p| {
            p.is_file()
                && p.extension()
                    .and_then(|e| e.to_str())
                    .is_some_and(|e| e.eq_ignore_ascii_case("json"))
        })
        .map(|p| {
            let mtime = p
                .metadata()
                .and_then(|m| m.modified())
                .unwrap_or(std::time::UNIX_EPOCH);
            (p, mtime)
        })
        .collect();

    files.sort_by(|a, b| b.1.cmp(&a.1));
    files.into_iter().map(|(p, _)| p).collect()
}

fn atomic_write_json<T: serde::Serialize>(path: &Path, payload: &T) -> Result<(), StorageError> {
    if let Some(parent) = path.parent()
        && !parent.as_os_str().is_empty()
    {
        fs::create_dir_all(parent)?;
    }
    let mut tmp_os = path.as_os_str().to_os_string();
    tmp_os.push(".tmp");
    let tmp_path = PathBuf::from(tmp_os);
    let content = serde_json::to_string_pretty(payload)?;
    fs::write(&tmp_path, content.as_bytes())?;
    if path.exists() {
        let _ = fs::remove_file(path);
    }
    fs::rename(&tmp_path, path)?;
    Ok(())
}

pub fn save_macro(path: &Path, document: &MacroDocument) -> Result<PathBuf, StorageError> {
    atomic_write_json(path, document)?;
    Ok(path.to_path_buf())
}

pub fn load_macro(path: &Path) -> Result<MacroDocument, StorageError> {
    let content = fs::read_to_string(path)?;
    let mut doc: MacroDocument = serde_json::from_str(&content)?;
    doc.playback = doc.playback.sanitized();
    for step in &mut doc.steps {
        step.click_count = step.click_count.max(1);
    }
    Ok(doc)
}

pub fn save_config(config: &AppConfig, path: Option<&Path>) -> Result<PathBuf, StorageError> {
    let target = path.map(PathBuf::from).unwrap_or_else(default_config_path);
    atomic_write_json(&target, config)?;
    Ok(target)
}

pub fn load_config(path: Option<&Path>) -> AppConfig {
    let target = path.map(PathBuf::from).unwrap_or_else(default_config_path);
    let Ok(content) = fs::read_to_string(&target) else {
        return AppConfig::default();
    };
    serde_json::from_str::<AppConfig>(&content)
        .map(AppConfig::sanitized)
        .unwrap_or_default()
}
