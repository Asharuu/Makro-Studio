"""Domain models and configuration schemas for Makro Studio."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any


class StepType(StrEnum):
    """Supported macro action step types."""

    MOUSE_MOVE = "mouse_move"
    MOUSE_DOWN = "mouse_down"
    MOUSE_UP = "mouse_up"
    MOUSE_CLICK = "mouse_click"
    MOUSE_SCROLL = "mouse_scroll"
    KEY_DOWN = "key_down"
    KEY_UP = "key_up"
    KEY_PRESS = "key_press"
    DELAY = "delay"


class MouseButton(StrEnum):
    """Supported mouse buttons."""

    LEFT = "left"
    RIGHT = "right"
    MIDDLE = "middle"


class ClickType(StrEnum):
    """Auto-clicker click type."""

    SINGLE = "single"
    DOUBLE = "double"


class RepeatMode(StrEnum):
    """Repeat behavior for auto-clicker or macro playback."""

    COUNT = "count"
    UNTIL_STOPPED = "until_stopped"


class CursorMode(StrEnum):
    """Target cursor placement for auto-clicker."""

    CURRENT = "current"
    FIXED = "fixed"


@dataclass(slots=True)
class MacroStep:
    """Single action step inside a macro sequence.

    `delay_ms` specifies how long to wait *before* executing this step.
    For `StepType.DELAY`, waiting `delay_ms` is the sole action.
    """

    type: StepType
    delay_ms: int = 0
    x: int = 0
    y: int = 0
    button: MouseButton = MouseButton.LEFT
    click_count: int = 1
    scroll_delta: int = 0
    vk_code: int = 0
    scan_code: int = 0
    key_name: str = ""
    extended: bool = False
    modifiers: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize step into JSON-compatible dict."""
        data = asdict(self)
        data["type"] = str(self.type)
        data["button"] = str(self.button)
        return data

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> MacroStep:
        """Deserialize step from dictionary with safe defaults."""
        return cls(
            type=StepType(raw["type"]),
            delay_ms=max(0, int(raw.get("delay_ms", 0))),
            x=int(raw.get("x", 0)),
            y=int(raw.get("y", 0)),
            button=MouseButton(raw.get("button", MouseButton.LEFT)),
            click_count=max(1, int(raw.get("click_count", 1))),
            scroll_delta=int(raw.get("scroll_delta", 0)),
            vk_code=int(raw.get("vk_code", 0)),
            scan_code=int(raw.get("scan_code", 0)),
            key_name=str(raw.get("key_name", "")),
            extended=bool(raw.get("extended", False)),
            modifiers=[str(m) for m in raw.get("modifiers", [])],
        )

    def summary_label(self) -> str:
        """Human-readable label for the action column."""
        labels = {
            StepType.MOUSE_MOVE: "Mouse Move",
            StepType.MOUSE_DOWN: "Mouse Down",
            StepType.MOUSE_UP: "Mouse Up",
            StepType.MOUSE_CLICK: "Mouse Click",
            StepType.MOUSE_SCROLL: "Mouse Scroll",
            StepType.KEY_DOWN: "Key Down",
            StepType.KEY_UP: "Key Up",
            StepType.KEY_PRESS: "Key Press",
            StepType.DELAY: "Wait / Delay",
        }
        return labels[self.type]

    def detail_text(self) -> str:
        """Human-readable detail string for the editor table."""
        match self.type:
            case StepType.MOUSE_MOVE:
                return "Move cursor"
            case StepType.MOUSE_DOWN | StepType.MOUSE_UP:
                return f"{self.button.value.capitalize()} button"
            case StepType.MOUSE_CLICK:
                kind = "Double" if self.click_count >= 2 else "Single"
                return f"{self.button.value.capitalize()} ({kind})"
            case StepType.MOUSE_SCROLL:
                direction = "Up" if self.scroll_delta >= 0 else "Down"
                return f"Wheel {direction} ({self.scroll_delta:+d})"
            case StepType.KEY_DOWN | StepType.KEY_UP:
                return self.key_name or f"VK 0x{self.vk_code:02X}"
            case StepType.KEY_PRESS:
                parts = [*self.modifiers, self.key_name or f"VK 0x{self.vk_code:02X}"]
                return "+".join(parts)
            case StepType.DELAY:
                return f"Pause {self.delay_ms} ms"
        return ""

    def coord_text(self) -> str:
        """Human-readable coordinate text if relevant to this step."""
        if self.type in {
            StepType.MOUSE_MOVE,
            StepType.MOUSE_DOWN,
            StepType.MOUSE_UP,
            StepType.MOUSE_CLICK,
            StepType.MOUSE_SCROLL,
        }:
            return f"{self.x}, {self.y}"
        return "-"


@dataclass(slots=True)
class PlaybackOptions:
    """Playback speed and repeat configuration."""

    speed_multiplier: float = 1.0
    repeat_mode: RepeatMode = RepeatMode.COUNT
    repeat_count: int = 1
    loop_delay_ms: int = 0
    use_scan_code: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "speed_multiplier": float(self.speed_multiplier),
            "repeat_mode": str(self.repeat_mode),
            "repeat_count": int(self.repeat_count),
            "loop_delay_ms": int(self.loop_delay_ms),
            "use_scan_code": bool(self.use_scan_code),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> PlaybackOptions:
        return cls(
            speed_multiplier=max(0.1, min(10.0, float(raw.get("speed_multiplier", 1.0)))),
            repeat_mode=RepeatMode(raw.get("repeat_mode", RepeatMode.COUNT)),
            repeat_count=max(1, int(raw.get("repeat_count", 1))),
            loop_delay_ms=max(0, int(raw.get("loop_delay_ms", 0))),
            use_scan_code=bool(raw.get("use_scan_code", False)),
        )


@dataclass(slots=True)
class MacroDocument:
    """Serializable macro file structure."""

    version: int = 1
    name: str = "Untitled Macro"
    steps: list[MacroStep] = field(default_factory=list)
    playback: PlaybackOptions = field(default_factory=PlaybackOptions)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "name": self.name,
            "playback": self.playback.to_dict(),
            "steps": [step.to_dict() for step in self.steps],
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> MacroDocument:
        steps = [MacroStep.from_dict(item) for item in raw.get("steps", [])]
        playback = PlaybackOptions.from_dict(raw.get("playback", {}))
        return cls(
            version=int(raw.get("version", 1)),
            name=str(raw.get("name", "Untitled Macro")),
            steps=steps,
            playback=playback,
        )


@dataclass(slots=True)
class AutoClickConfig:
    """Configuration for the Auto Clicker mode."""

    hours: int = 0
    minutes: int = 0
    seconds: int = 0
    milliseconds: int = 100
    random_offset_ms: int = 0
    button: MouseButton = MouseButton.LEFT
    click_type: ClickType = ClickType.SINGLE
    repeat_mode: RepeatMode = RepeatMode.UNTIL_STOPPED
    repeat_count: int = 10
    cursor_mode: CursorMode = CursorMode.CURRENT
    fixed_x: int = 0
    fixed_y: int = 0

    def base_interval_ms(self) -> int:
        """Return configured click interval in milliseconds (minimum 1 ms)."""
        total = (
            max(0, self.hours) * 3_600_000
            + max(0, self.minutes) * 60_000
            + max(0, self.seconds) * 1_000
            + max(0, self.milliseconds)
        )
        return max(1, total)

    def to_dict(self) -> dict[str, Any]:
        return {
            "hours": int(self.hours),
            "minutes": int(self.minutes),
            "seconds": int(self.seconds),
            "milliseconds": int(self.milliseconds),
            "random_offset_ms": int(self.random_offset_ms),
            "button": str(self.button),
            "click_type": str(self.click_type),
            "repeat_mode": str(self.repeat_mode),
            "repeat_count": int(self.repeat_count),
            "cursor_mode": str(self.cursor_mode),
            "fixed_x": int(self.fixed_x),
            "fixed_y": int(self.fixed_y),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> AutoClickConfig:
        return cls(
            hours=max(0, int(raw.get("hours", 0))),
            minutes=max(0, int(raw.get("minutes", 0))),
            seconds=max(0, int(raw.get("seconds", 0))),
            milliseconds=max(0, int(raw.get("milliseconds", 100))),
            random_offset_ms=max(0, int(raw.get("random_offset_ms", 0))),
            button=MouseButton(raw.get("button", MouseButton.LEFT)),
            click_type=ClickType(raw.get("click_type", ClickType.SINGLE)),
            repeat_mode=RepeatMode(raw.get("repeat_mode", RepeatMode.UNTIL_STOPPED)),
            repeat_count=max(1, int(raw.get("repeat_count", 10))),
            cursor_mode=CursorMode(raw.get("cursor_mode", CursorMode.CURRENT)),
            fixed_x=int(raw.get("fixed_x", 0)),
            fixed_y=int(raw.get("fixed_y", 0)),
        )


@dataclass(frozen=True, slots=True)
class HotkeyBinding:
    """Global hotkey combination binding."""

    vk_code: int
    modifiers: tuple[str, ...] = ()

    def canonical_modifiers(self) -> tuple[str, ...]:
        order = ("Ctrl", "Shift", "Alt", "Win")
        mod_set = set(self.modifiers)
        return tuple(m for m in order if m in mod_set)

    def to_dict(self) -> dict[str, Any]:
        return {
            "vk_code": int(self.vk_code),
            "modifiers": list(self.canonical_modifiers()),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any], default: HotkeyBinding) -> HotkeyBinding:
        if not raw or "vk_code" not in raw:
            return default
        vk = int(raw["vk_code"])
        if vk <= 0:
            return default
        order = ("Ctrl", "Shift", "Alt", "Win")
        mods_in = {str(m) for m in raw.get("modifiers", [])}
        mods = tuple(m for m in order if m in mods_in)
        return cls(vk_code=vk, modifiers=mods)


@dataclass(slots=True)
class HotkeyConfig:
    """All global hotkey assignments for the application."""

    autoclicker_toggle: HotkeyBinding = field(default_factory=lambda: HotkeyBinding(vk_code=0x75))
    record_toggle: HotkeyBinding = field(default_factory=lambda: HotkeyBinding(vk_code=0x76))
    playback_toggle: HotkeyBinding = field(default_factory=lambda: HotkeyBinding(vk_code=0x77))
    emergency_stop: HotkeyBinding = field(default_factory=lambda: HotkeyBinding(vk_code=0x78))

    def to_dict(self) -> dict[str, Any]:
        return {
            "autoclicker_toggle": self.autoclicker_toggle.to_dict(),
            "record_toggle": self.record_toggle.to_dict(),
            "playback_toggle": self.playback_toggle.to_dict(),
            "emergency_stop": self.emergency_stop.to_dict(),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> HotkeyConfig:
        defaults = cls()
        return cls(
            autoclicker_toggle=HotkeyBinding.from_dict(
                raw.get("autoclicker_toggle", {}), defaults.autoclicker_toggle
            ),
            record_toggle=HotkeyBinding.from_dict(
                raw.get("record_toggle", {}), defaults.record_toggle
            ),
            playback_toggle=HotkeyBinding.from_dict(
                raw.get("playback_toggle", {}), defaults.playback_toggle
            ),
            emergency_stop=HotkeyBinding.from_dict(
                raw.get("emergency_stop", {}), defaults.emergency_stop
            ),
        )


@dataclass(slots=True)
class AppConfig:
    """Persisted application preferences."""

    always_on_top: bool = False
    minimize_to_tray: bool = False
    record_mouse_move: bool = False
    mouse_move_interval_ms: int = 25
    mouse_move_min_distance: int = 4
    autoclick: AutoClickConfig = field(default_factory=AutoClickConfig)
    hotkeys: HotkeyConfig = field(default_factory=HotkeyConfig)
    last_macro_dir: str = ""
    last_macro_path: str = ""
    auto_save_after_record: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "always_on_top": self.always_on_top,
            "minimize_to_tray": self.minimize_to_tray,
            "record_mouse_move": self.record_mouse_move,
            "mouse_move_interval_ms": self.mouse_move_interval_ms,
            "mouse_move_min_distance": self.mouse_move_min_distance,
            "autoclick": self.autoclick.to_dict(),
            "hotkeys": self.hotkeys.to_dict(),
            "last_macro_dir": self.last_macro_dir,
            "last_macro_path": self.last_macro_path,
            "auto_save_after_record": self.auto_save_after_record,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> AppConfig:
        return cls(
            always_on_top=bool(raw.get("always_on_top", False)),
            minimize_to_tray=bool(raw.get("minimize_to_tray", False)),
            record_mouse_move=bool(raw.get("record_mouse_move", False)),
            mouse_move_interval_ms=max(5, int(raw.get("mouse_move_interval_ms", 25))),
            mouse_move_min_distance=max(1, int(raw.get("mouse_move_min_distance", 4))),
            autoclick=AutoClickConfig.from_dict(raw.get("autoclick", {})),
            hotkeys=HotkeyConfig.from_dict(raw.get("hotkeys", {})),
            last_macro_dir=str(raw.get("last_macro_dir", "")),
            last_macro_path=str(raw.get("last_macro_path", "")),
            auto_save_after_record=bool(raw.get("auto_save_after_record", False)),
        )
