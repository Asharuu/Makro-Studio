"""Unit tests for MacroPlayer and AutoClickerEngine with fake InputSender."""

from __future__ import annotations

import threading
import time

from makro_studio.core.autoclicker import AutoClickerEngine
from makro_studio.core.models import (
    AutoClickConfig,
    ClickType,
    CursorMode,
    MacroStep,
    MouseButton,
    PlaybackOptions,
    RepeatMode,
    StepType,
)
from makro_studio.core.player import MacroPlayer, high_resolution_timer, interruptible_sleep


class FakeSender:
    """Thread-safe mock sender capturing all injected calls."""

    def __init__(self) -> None:
        self.events: list[tuple] = []
        self._lock = threading.Lock()

    def get_cursor_pos(self) -> tuple[int, int]:
        return (500, 500)

    def move_mouse(self, x: int, y: int) -> None:
        with self._lock:
            self.events.append(("move", x, y))

    def mouse_down(self, button: MouseButton, x: int | None = None, y: int | None = None) -> None:
        with self._lock:
            self.events.append(("mouse_down", button, x, y))

    def mouse_up(self, button: MouseButton, x: int | None = None, y: int | None = None) -> None:
        with self._lock:
            self.events.append(("mouse_up", button, x, y))

    def mouse_click(
        self,
        button: MouseButton,
        click_count: int = 1,
        x: int | None = None,
        y: int | None = None,
    ) -> None:
        with self._lock:
            self.events.append(("click", button, click_count, x, y))

    def mouse_scroll(self, delta: int, x: int | None = None, y: int | None = None) -> None:
        with self._lock:
            self.events.append(("scroll", delta, x, y))

    def key_down(
        self,
        vk_code: int,
        scan_code: int = 0,
        extended: bool | None = None,
        use_scan_code: bool = False,
    ) -> None:
        with self._lock:
            self.events.append(("key_down", vk_code, use_scan_code))

    def key_up(
        self,
        vk_code: int,
        scan_code: int = 0,
        extended: bool | None = None,
        use_scan_code: bool = False,
    ) -> None:
        with self._lock:
            self.events.append(("key_up", vk_code, use_scan_code))


def test_macro_player_executes_combo_and_loops() -> None:
    sender = FakeSender()
    player = MacroPlayer(sender)
    done = threading.Event()
    completed_flag: list[bool] = []

    steps = [
        MacroStep(type=StepType.MOUSE_CLICK, delay_ms=0, x=10, y=20, button=MouseButton.LEFT),
        MacroStep(
            type=StepType.KEY_PRESS, delay_ms=5, vk_code=0x43, key_name="C", modifiers=["Ctrl"]
        ),
    ]
    opts = PlaybackOptions(speed_multiplier=2.0, repeat_mode=RepeatMode.COUNT, repeat_count=2)

    player.start(steps, opts, on_finished=lambda ok: (completed_flag.append(ok), done.set()))
    assert done.wait(timeout=3.0)
    assert completed_flag == [True]

    # Two loops * (1 click + Ctrl down + C down + C up + Ctrl up)
    clicks = [e for e in sender.events if e[0] == "click"]
    key_downs = [e for e in sender.events if e[0] == "key_down"]
    key_ups = [e for e in sender.events if e[0] == "key_up"]
    assert len(clicks) == 2
    assert len(key_downs) == 4
    assert len(key_ups) == 4


def test_macro_player_auto_releases_held_keys_when_aborted() -> None:
    sender = FakeSender()
    player = MacroPlayer(sender)
    done = threading.Event()

    steps = [
        MacroStep(type=StepType.KEY_DOWN, delay_ms=0, vk_code=0xA2, key_name="LCtrl"),
        MacroStep(type=StepType.MOUSE_DOWN, delay_ms=0, x=50, y=50, button=MouseButton.LEFT),
        MacroStep(type=StepType.DELAY, delay_ms=5_000),
        MacroStep(type=StepType.KEY_UP, delay_ms=0, vk_code=0xA2, key_name="LCtrl"),
    ]
    player.start(steps, PlaybackOptions(), on_finished=lambda _: done.set())

    # Wait briefly until both down events have fired, then abort mid-delay
    deadline = time.monotonic() + 1.5
    while time.monotonic() < deadline:
        if any(e[0] == "mouse_down" for e in sender.events):
            break
        time.sleep(0.01)

    player.stop(join_timeout=1.5)
    assert done.wait(timeout=1.0)
    assert ("key_up", 0xA2, False) in sender.events
    assert ("mouse_up", MouseButton.LEFT, None, None) in sender.events


def test_autoclicker_count_and_fixed_coords() -> None:
    sender = FakeSender()
    engine = AutoClickerEngine(sender)
    done = threading.Event()
    ticks: list[int] = []

    cfg = AutoClickConfig(
        milliseconds=2,
        button=MouseButton.RIGHT,
        click_type=ClickType.DOUBLE,
        repeat_mode=RepeatMode.COUNT,
        repeat_count=4,
        cursor_mode=CursorMode.FIXED,
        fixed_x=300,
        fixed_y=400,
    )
    engine.start(cfg, on_tick=ticks.append, on_finished=done.set)
    assert done.wait(timeout=3.0)
    assert ticks == [1, 2, 3, 4]
    assert len(sender.events) == 4
    assert sender.events[0] == ("click", MouseButton.RIGHT, 2, 300, 400)


def test_macro_player_replays_drag_sequence() -> None:
    sender = FakeSender()
    player = MacroPlayer(sender)
    done = threading.Event()
    completed: list[bool] = []

    steps = [
        MacroStep(type=StepType.MOUSE_DOWN, delay_ms=0, x=100, y=100, button=MouseButton.LEFT),
        MacroStep(type=StepType.MOUSE_MOVE, delay_ms=5, x=140, y=120),
        MacroStep(type=StepType.MOUSE_MOVE, delay_ms=5, x=180, y=140),
        MacroStep(type=StepType.MOUSE_UP, delay_ms=5, x=180, y=140, button=MouseButton.LEFT),
    ]
    player.start(
        steps,
        PlaybackOptions(speed_multiplier=2.0),
        on_finished=lambda ok: (completed.append(ok), done.set()),
    )
    assert done.wait(timeout=3.0)
    assert completed == [True]
    assert sender.events == [
        ("mouse_down", MouseButton.LEFT, 100, 100),
        ("move", 140, 120),
        ("move", 180, 140),
        ("mouse_up", MouseButton.LEFT, 180, 140),
    ]


def test_high_resolution_sleep_precision_and_abort() -> None:
    ev = threading.Event()
    with high_resolution_timer():
        t0 = time.perf_counter_ns()
        assert interruptible_sleep(ev, 25.0) is True
        elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000
        assert 24.0 <= elapsed_ms <= 32.0

    ev.set()
    assert interruptible_sleep(ev, 50.0) is False
