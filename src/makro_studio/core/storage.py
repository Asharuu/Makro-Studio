"""JSON persistence for macro documents, macro library, and application configuration."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from makro_studio.core.models import AppConfig, MacroDocument

DEFAULT_CONFIG_FILENAME = "makro_config.json"
DEFAULT_MACROS_DIRNAME = "macros"


def default_app_dir() -> Path:
    """Return workspace root directory where config and macros folder reside."""
    return Path.cwd()


def default_config_path() -> Path:
    """Return default path to the application config JSON file."""
    return default_app_dir() / DEFAULT_CONFIG_FILENAME


def default_macros_dir() -> Path:
    """Return default directory for saved macro recordings."""
    return default_app_dir() / DEFAULT_MACROS_DIRNAME


def sanitize_macro_filename(name: str) -> str:
    """Convert a macro title into a safe Windows .json filename."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name).strip().rstrip(".")
    if not cleaned:
        cleaned = "Untitled Macro"
    if not cleaned.lower().endswith(".json"):
        cleaned = f"{cleaned}.json"
    return cleaned


def list_saved_macros(macros_dir: str | Path | None = None) -> list[Path]:
    """Return saved .json macro files sorted by newest modified time first."""
    target_dir = Path(macros_dir) if macros_dir is not None else default_macros_dir()
    if not target_dir.exists():
        return []
    files = [p for p in target_dir.iterdir() if p.is_file() and p.suffix.lower() == ".json"]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return files


def _atomic_write_json(path: Path, payload: dict) -> None:
    """Write JSON atomically via temporary sibling file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    content = json.dumps(payload, indent=2, ensure_ascii=False)
    tmp_path.write_text(content, encoding="utf-8")
    os.replace(tmp_path, path)


def save_macro(path: str | Path, document: MacroDocument) -> Path:
    """Persist a MacroDocument to JSON."""
    target = Path(path)
    _atomic_write_json(target, document.to_dict())
    return target


def load_macro(path: str | Path) -> MacroDocument:
    """Load a MacroDocument from JSON."""
    source = Path(path)
    raw = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Format file makro tidak valid (harus berupa JSON object).")
    return MacroDocument.from_dict(raw)


def save_config(config: AppConfig, path: str | Path | None = None) -> Path:
    """Persist AppConfig to JSON."""
    target = Path(path) if path is not None else default_config_path()
    _atomic_write_json(target, config.to_dict())
    return target


def load_config(path: str | Path | None = None) -> AppConfig:
    """Load AppConfig from disk, returning defaults if missing or unreadable."""
    target = Path(path) if path is not None else default_config_path()
    if not target.exists():
        return AppConfig()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return AppConfig.from_dict(raw)
    except (OSError, ValueError, TypeError):
        pass
    return AppConfig()
