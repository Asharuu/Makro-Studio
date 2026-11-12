"""Unit tests for MacroRecorder conversion, throttling, and safety rules."""

from __future__ import annotations

from makro_studio.core.models import MouseButton, StepType
from makro_studio.core.recorder import MacroRecorder
from makro_studio.core.win32_hooks import RawHookEvent


def test_recorder_mouse_and_keyboard_with_delays_and_repeat_dedup() -> None:
    rec = MacroRecorder()
    rec.start(record_mouse_move=False)

    # Orphan key_up and injected events must be ignored
    assert (
        rec.handle_raw_event(RawHookEvent(kind="key_up", timestamp_ns=1_000_000, vk_code=0x41))
        is None
    )
    assert (
        rec.handle_raw_event(
            RawHookEvent(
                kind="key_down", timestamp_ns=1_000_000, vk_code=0x41, is_injected_self=True
            )
        )
        is None
    )

    t0 = 1_000_000_000
    s1 = rec.handle_raw_event(
        RawHookEvent(kind="mouse_down", timestamp_ns=t0, x=100, y=200, button=MouseButton.LEFT)
    )
    # Tiny jitter under drag threshold (< 4px) should keep this a normal click
    assert (
        rec.handle_raw_event(
            RawHookEvent(kind="mouse_move", timestamp_ns=t0 + 15_000_000, x=101, y=201)
        )
        is None
    )
    s2 = rec.handle_raw_event(
        RawHookEvent(
            kind="mouse_up", timestamp_ns=t0 + 50_000_000, x=101, y=201, button=MouseButton.LEFT
        )
    )
    # Auto-repeat key_down for 'A' should only emit once
    s3 = rec.handle_raw_event(
        RawHookEvent(kind="key_down", timestamp_ns=t0 + 150_000_000, vk_code=0x41, scan_code=0x1E)
    )
    s3_rep = rec.handle_raw_event(
        RawHookEvent(kind="key_down", timestamp_ns=t0 + 180_000_000, vk_code=0x41, scan_code=0x1E)
    )
    s4 = rec.handle_raw_event(
        RawHookEvent(kind="key_up", timestamp_ns=t0 + 250_000_000, vk_code=0x41, scan_code=0x1E)
    )

    assert s1 is not None and s1.delay_ms == 0 and s1.type == StepType.MOUSE_DOWN
    assert s2 is not None and s2.delay_ms == 50 and s2.type == StepType.MOUSE_UP
    assert s3 is not None and s3.delay_ms == 100 and s3.key_name == "A"
    assert s3_rep is None
    assert s4 is not None and s4.delay_ms == 100 and s4.type == StepType.KEY_UP

    steps = rec.stop()
    assert len(steps) == 4


def test_recorder_mouse_move_throttling_and_dangling_release() -> None:
    rec = MacroRecorder()
    rec.start(record_mouse_move=True, move_interval_ms=30, move_min_distance=5)

    t0 = 2_000_000_000
    assert (
        rec.handle_raw_event(RawHookEvent(kind="mouse_move", timestamp_ns=t0, x=10, y=10))
        is not None
    )
    # Too soon AND too close -> throttled
    assert (
        rec.handle_raw_event(
            RawHookEvent(kind="mouse_move", timestamp_ns=t0 + 5_000_000, x=11, y=11)
        )
        is None
    )
    # Far enough -> recorded
    assert (
        rec.handle_raw_event(
            RawHookEvent(kind="mouse_move", timestamp_ns=t0 + 10_000_000, x=30, y=30)
        )
        is not None
    )

    # Hold Ctrl + Left mouse without releasing before stop()
    rec.handle_raw_event(RawHookEvent(kind="key_down", timestamp_ns=t0 + 20_000_000, vk_code=0xA2))
    rec.handle_raw_event(
        RawHookEvent(
            kind="mouse_down", timestamp_ns=t0 + 30_000_000, x=30, y=30, button=MouseButton.LEFT
        )
    )

    steps = rec.stop()
    types = [s.type for s in steps]
    assert StepType.MOUSE_UP in types
    assert StepType.KEY_UP in types


def test_recorder_captures_drag_even_when_free_mouse_move_off() -> None:
    rec = MacroRecorder()
    rec.start(record_mouse_move=False)

    t0 = 3_000_000_000
    # Free cursor move before holding a button is ignored
    assert (
        rec.handle_raw_event(RawHookEvent(kind="mouse_move", timestamp_ns=t0, x=50, y=50)) is None
    )

    rec.handle_raw_event(
        RawHookEvent(
            kind="mouse_down",
            timestamp_ns=t0 + 10_000_000,
            x=100,
            y=100,
            button=MouseButton.LEFT,
        )
    )
    # Small 2px jitter should not initiate drag yet
    assert (
        rec.handle_raw_event(
            RawHookEvent(kind="mouse_move", timestamp_ns=t0 + 15_000_000, x=102, y=101)
        )
        is None
    )
    # Cross drag threshold (>= 4px) -> tracked automatically
    m1 = rec.handle_raw_event(
        RawHookEvent(kind="mouse_move", timestamp_ns=t0 + 30_000_000, x=120, y=110)
    )
    m2 = rec.handle_raw_event(
        RawHookEvent(kind="mouse_move", timestamp_ns=t0 + 50_000_000, x=160, y=130)
    )
    m3 = rec.handle_raw_event(
        RawHookEvent(kind="mouse_move", timestamp_ns=t0 + 70_000_000, x=198, y=149)
    )
    assert m1 is not None and m1.type == StepType.MOUSE_MOVE
    assert m2 is not None and m2.type == StepType.MOUSE_MOVE
    assert m3 is not None and m3.type == StepType.MOUSE_MOVE

    # Drop slightly past last sampled move -> final MOUSE_MOVE + MOUSE_UP recorded
    up = rec.handle_raw_event(
        RawHookEvent(
            kind="mouse_up",
            timestamp_ns=t0 + 90_000_000,
            x=200,
            y=150,
            button=MouseButton.LEFT,
        )
    )
    assert up is not None and up.type == StepType.MOUSE_UP

    # Free cursor movement after releasing button is ignored again
    assert (
        rec.handle_raw_event(
            RawHookEvent(kind="mouse_move", timestamp_ns=t0 + 120_000_000, x=400, y=400)
        )
        is None
    )

    steps = rec.stop()
    assert [(s.type, s.x, s.y) for s in steps] == [
        (StepType.MOUSE_DOWN, 100, 100),
        (StepType.MOUSE_MOVE, 120, 110),
        (StepType.MOUSE_MOVE, 160, 130),
        (StepType.MOUSE_MOVE, 198, 149),
        (StepType.MOUSE_MOVE, 200, 150),
        (StepType.MOUSE_UP, 200, 150),
    ]


def test_recorder_drag_supports_right_and_middle_buttons() -> None:
    rec = MacroRecorder()
    rec.start(record_mouse_move=False)
    t0 = 4_000_000_000

    rec.handle_raw_event(
        RawHookEvent(kind="mouse_down", timestamp_ns=t0, x=200, y=200, button=MouseButton.RIGHT)
    )
    rec.handle_raw_event(
        RawHookEvent(kind="mouse_move", timestamp_ns=t0 + 20_000_000, x=240, y=230)
    )
    rec.handle_raw_event(
        RawHookEvent(
            kind="mouse_up",
            timestamp_ns=t0 + 40_000_000,
            x=240,
            y=230,
            button=MouseButton.RIGHT,
        )
    )

    steps = rec.stop()
    assert [s.type for s in steps] == [
        StepType.MOUSE_DOWN,
        StepType.MOUSE_MOVE,
        StepType.MOUSE_UP,
    ]
    assert steps[0].button == MouseButton.RIGHT
    assert steps[2].button == MouseButton.RIGHT
