"""Macro event recorder converting low-level Win32 hook events into MacroStep items."""

from __future__ import annotations

import threading
import time

from makro_studio.core.keys import vk_to_name
from makro_studio.core.models import MacroStep, MouseButton, StepType
from makro_studio.core.win32_hooks import RawHookEvent

DRAG_THRESHOLD_PX = 4
DRAG_MOVE_INTERVAL_MS = 16
DRAG_MOVE_MIN_DISTANCE = 3


class MacroRecorder:
    """Thread-safe recorder that captures mouse (including drag) and keyboard transitions."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._recording = False
        self._record_mouse_move = False
        self._move_interval_ms = 25
        self._move_min_distance = 4

        self._steps: list[MacroStep] = []
        self._last_event_ns: int = 0
        self._last_move_ns: int = 0
        self._last_move_pos: tuple[int, int] | None = None

        self._pressed_vks: dict[int, tuple[int, bool]] = {}
        self._pressed_buttons: set[MouseButton] = set()
        self._drag_origin: tuple[int, int] | None = None
        self._is_dragging = False

    @property
    def is_recording(self) -> bool:
        with self._lock:
            return self._recording

    def start(
        self,
        record_mouse_move: bool = False,
        move_interval_ms: int = 25,
        move_min_distance: int = 4,
    ) -> None:
        """Reset state and start capturing events."""
        with self._lock:
            self._recording = True
            self._record_mouse_move = record_mouse_move
            self._move_interval_ms = max(5, move_interval_ms)
            self._move_min_distance = max(1, move_min_distance)
            self._steps = []
            self._last_event_ns = time.perf_counter_ns()
            self._last_move_ns = 0
            self._last_move_pos = None
            self._pressed_vks.clear()
            self._pressed_buttons.clear()
            self._drag_origin = None
            self._is_dragging = False

    def stop(self) -> list[MacroStep]:
        """Stop capturing and auto-balance any dangling pressed keys or mouse buttons."""
        with self._lock:
            if not self._recording:
                return list(self._steps)
            self._recording = False

            for button in sorted(self._pressed_buttons, key=lambda b: b.value):
                x, y = self._last_move_pos if self._last_move_pos is not None else (0, 0)
                self._steps.append(
                    MacroStep(
                        type=StepType.MOUSE_UP,
                        delay_ms=10,
                        x=x,
                        y=y,
                        button=button,
                    )
                )
            self._pressed_buttons.clear()
            self._drag_origin = None
            self._is_dragging = False

            for vk_code, (scan_code, extended) in list(self._pressed_vks.items()):
                self._steps.append(
                    MacroStep(
                        type=StepType.KEY_UP,
                        delay_ms=10,
                        vk_code=vk_code,
                        scan_code=scan_code,
                        key_name=vk_to_name(vk_code),
                        extended=extended,
                    )
                )
            self._pressed_vks.clear()
            return list(self._steps)

    def snapshot_steps(self) -> list[MacroStep]:
        """Return a thread-safe copy of steps recorded so far."""
        with self._lock:
            return list(self._steps)

    def step_count(self) -> int:
        with self._lock:
            return len(self._steps)

    def handle_raw_event(self, event: RawHookEvent) -> MacroStep | None:
        """Process a single raw hook event; returns the last appended MacroStep or None."""
        if event.is_injected_self:
            return None

        with self._lock:
            if not self._recording:
                return None

            steps = self._convert_event_locked(event)
            if not steps:
                return None

            self._steps.extend(steps)
            self._last_event_ns = event.timestamp_ns
            return steps[-1]

    def _compute_delay_ms(self, timestamp_ns: int) -> int:
        if not self._steps:
            return 0
        return max(0, round((timestamp_ns - self._last_event_ns) / 1_000_000))

    def _convert_event_locked(self, event: RawHookEvent) -> list[MacroStep]:
        delay_ms = self._compute_delay_ms(event.timestamp_ns)

        if event.kind == "mouse_move":
            dragging_now = bool(self._pressed_buttons)
            if not self._record_mouse_move and not dragging_now:
                return []

            # Require standard drag threshold before emitting drag moves so tiny click jitter
            # does not pollute normal clicks when "Rekam gerakan mouse" is off.
            if dragging_now and not self._record_mouse_move and not self._is_dragging:
                if self._drag_origin is None:
                    self._drag_origin = (event.x, event.y)
                    return []
                if (
                    abs(event.x - self._drag_origin[0]) < DRAG_THRESHOLD_PX
                    and abs(event.y - self._drag_origin[1]) < DRAG_THRESHOLD_PX
                ):
                    return []
                self._is_dragging = True

            interval_limit = (
                min(self._move_interval_ms, DRAG_MOVE_INTERVAL_MS)
                if dragging_now
                else self._move_interval_ms
            )
            dist_limit = (
                min(self._move_min_distance, DRAG_MOVE_MIN_DISTANCE)
                if dragging_now
                else self._move_min_distance
            )

            if self._last_move_pos is not None:
                dx = abs(event.x - self._last_move_pos[0])
                dy = abs(event.y - self._last_move_pos[1])
                if dx == 0 and dy == 0:
                    return []
                move_elapsed_ms = (event.timestamp_ns - self._last_move_ns) / 1_000_000
                if move_elapsed_ms < interval_limit and (dx + dy) < dist_limit:
                    return []

            self._last_move_ns = event.timestamp_ns
            self._last_move_pos = (event.x, event.y)
            return [
                MacroStep(
                    type=StepType.MOUSE_MOVE,
                    delay_ms=delay_ms,
                    x=event.x,
                    y=event.y,
                )
            ]

        if event.kind == "mouse_down":
            was_empty = not self._pressed_buttons
            self._pressed_buttons.add(event.button)
            self._last_move_pos = (event.x, event.y)
            self._last_move_ns = event.timestamp_ns
            if was_empty:
                self._drag_origin = (event.x, event.y)
                self._is_dragging = False
            return [
                MacroStep(
                    type=StepType.MOUSE_DOWN,
                    delay_ms=delay_ms,
                    x=event.x,
                    y=event.y,
                    button=event.button,
                )
            ]

        if event.kind == "mouse_up":
            if event.button not in self._pressed_buttons:
                return []
            emitted: list[MacroStep] = []
            # If user dragged past threshold or moved before release, ensure drop position is
            # explicitly visited with a move event before releasing the button.
            moved_from_origin = self._drag_origin is not None and (
                abs(event.x - self._drag_origin[0]) >= DRAG_THRESHOLD_PX
                or abs(event.y - self._drag_origin[1]) >= DRAG_THRESHOLD_PX
            )
            if (self._is_dragging or moved_from_origin) and self._last_move_pos != (
                event.x,
                event.y,
            ):
                emitted.append(
                    MacroStep(
                        type=StepType.MOUSE_MOVE,
                        delay_ms=delay_ms,
                        x=event.x,
                        y=event.y,
                    )
                )
                release_delay = 10
            else:
                release_delay = delay_ms

            self._pressed_buttons.discard(event.button)
            if not self._pressed_buttons:
                self._drag_origin = None
                self._is_dragging = False
            self._last_move_pos = (event.x, event.y)
            emitted.append(
                MacroStep(
                    type=StepType.MOUSE_UP,
                    delay_ms=release_delay,
                    x=event.x,
                    y=event.y,
                    button=event.button,
                )
            )
            return emitted

        if event.kind == "mouse_scroll":
            self._last_move_pos = (event.x, event.y)
            return [
                MacroStep(
                    type=StepType.MOUSE_SCROLL,
                    delay_ms=delay_ms,
                    x=event.x,
                    y=event.y,
                    scroll_delta=event.scroll_delta,
                )
            ]

        if event.kind == "key_down":
            if event.vk_code in self._pressed_vks:
                return []
            self._pressed_vks[event.vk_code] = (event.scan_code, event.extended)
            return [
                MacroStep(
                    type=StepType.KEY_DOWN,
                    delay_ms=delay_ms,
                    vk_code=event.vk_code,
                    scan_code=event.scan_code,
                    key_name=vk_to_name(event.vk_code),
                    extended=event.extended,
                )
            ]

        if event.kind == "key_up":
            if event.vk_code not in self._pressed_vks:
                return []
            self._pressed_vks.pop(event.vk_code, None)
            return [
                MacroStep(
                    type=StepType.KEY_UP,
                    delay_ms=delay_ms,
                    vk_code=event.vk_code,
                    scan_code=event.scan_code,
                    key_name=vk_to_name(event.vk_code),
                    extended=event.extended,
                )
            ]

        return []
