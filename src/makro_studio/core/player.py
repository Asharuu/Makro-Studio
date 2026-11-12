"""Macro playback engine with speed scaling, looping, and anti-stuck-key cleanup."""

from __future__ import annotations

import contextlib
import ctypes
import sys
import threading
import time
from collections.abc import Callable, Iterator

from makro_studio.core.keys import MODIFIER_GROUP_TO_VK, get_scan_code, is_extended_vk
from makro_studio.core.models import MacroStep, MouseButton, PlaybackOptions, RepeatMode, StepType
from makro_studio.core.win32_input import InputSenderProtocol


@contextlib.contextmanager
def high_resolution_timer(period_ms: int = 1) -> Iterator[None]:
    """Request 1 ms Windows multimedia timer resolution while active playback runs."""
    enabled = False
    winmm = None
    if sys.platform == "win32":
        with contextlib.suppress(Exception):
            winmm = ctypes.windll.winmm
            enabled = winmm.timeBeginPeriod(period_ms) == 0
    try:
        yield
    finally:
        if enabled and winmm is not None:
            with contextlib.suppress(Exception):
                winmm.timeEndPeriod(period_ms)


def interruptible_sleep(stop_event: threading.Event, delay_ms: float) -> bool:
    """Wait for `delay_ms` unless `stop_event` is set. Returns False if interrupted."""
    if delay_ms <= 0:
        return not stop_event.is_set()

    target_ns = time.perf_counter_ns() + int(delay_ms * 1_000_000)
    while not stop_event.is_set():
        remaining_ns = target_ns - time.perf_counter_ns()
        if remaining_ns <= 0:
            return True
        if remaining_ns > 18_000_000:
            # Leave ~16 ms slack before target so OS scheduler jitter stays out of final edge.
            wait_sec = (remaining_ns - 16_000_000) / 1_000_000_000
            if stop_event.wait(timeout=wait_sec):
                return False
        elif remaining_ns > 2_000_000:
            time.sleep(0.001)
        else:
            # Sub-2ms final check keeps key holds and gaps consistent to <0.1 ms.
            while not stop_event.is_set() and time.perf_counter_ns() < target_ns:
                pass
            return not stop_event.is_set()
    return False


class MacroPlayer:
    """Executes MacroStep sequences on a background worker thread."""

    def __init__(self, sender: InputSenderProtocol) -> None:
        self._sender = sender
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    @property
    def is_playing(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def start(
        self,
        steps: list[MacroStep],
        options: PlaybackOptions,
        on_progress: Callable[[int, int, int], None] | None = None,
        on_finished: Callable[[bool], None] | None = None,
    ) -> None:
        """Start asynchronous playback of `steps`."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            steps_copy = list(steps)
            opts_copy = PlaybackOptions(
                speed_multiplier=options.speed_multiplier,
                repeat_mode=options.repeat_mode,
                repeat_count=options.repeat_count,
                loop_delay_ms=options.loop_delay_ms,
                use_scan_code=options.use_scan_code,
            )
            self._thread = threading.Thread(
                target=self._run,
                args=(steps_copy, opts_copy, on_progress, on_finished),
                name="MacroPlayerThread",
                daemon=True,
            )
            self._thread.start()

    def stop(self, join_timeout: float = 2.0) -> None:
        """Signal playback to abort immediately and wait for worker cleanup."""
        self._stop_event.set()
        with self._lock:
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=join_timeout)

    def _run(
        self,
        steps: list[MacroStep],
        options: PlaybackOptions,
        on_progress: Callable[[int, int, int], None] | None,
        on_finished: Callable[[bool], None] | None,
    ) -> None:
        if not steps:
            if on_finished is not None:
                on_finished(False)
            return

        held_keys: dict[int, tuple[int, bool]] = {}
        held_buttons: set[MouseButton] = set()
        completed_normally = True
        speed = max(0.1, options.speed_multiplier)
        loop_idx = 0

        try:
            with high_resolution_timer():
                while not self._stop_event.is_set():
                    loop_idx += 1
                    for step_idx, step in enumerate(steps):
                        if self._stop_event.is_set():
                            completed_normally = False
                            break

                        if step.delay_ms > 0:
                            scaled_delay = step.delay_ms / speed
                            if not interruptible_sleep(self._stop_event, scaled_delay):
                                completed_normally = False
                                break

                        if on_progress is not None:
                            on_progress(loop_idx, step_idx, len(steps))

                        self._execute_step(step, options, held_keys, held_buttons)

                    if not completed_normally or self._stop_event.is_set():
                        completed_normally = False
                        break

                    if options.repeat_mode == RepeatMode.COUNT and loop_idx >= options.repeat_count:
                        break

                    if options.loop_delay_ms > 0 and not interruptible_sleep(
                        self._stop_event, float(options.loop_delay_ms)
                    ):
                        completed_normally = False
                        break
        finally:
            self._release_all_held(held_keys, held_buttons, options.use_scan_code)
            if on_finished is not None:
                on_finished(completed_normally)

    def _execute_step(
        self,
        step: MacroStep,
        options: PlaybackOptions,
        held_keys: dict[int, tuple[int, bool]],
        held_buttons: set[MouseButton],
    ) -> None:
        match step.type:
            case StepType.DELAY:
                return
            case StepType.MOUSE_MOVE:
                self._sender.move_mouse(step.x, step.y)
            case StepType.MOUSE_DOWN:
                held_buttons.add(step.button)
                self._sender.mouse_down(step.button, step.x, step.y)
            case StepType.MOUSE_UP:
                held_buttons.discard(step.button)
                self._sender.mouse_up(step.button, step.x, step.y)
            case StepType.MOUSE_CLICK:
                self._sender.mouse_click(step.button, step.click_count, step.x, step.y)
            case StepType.MOUSE_SCROLL:
                self._sender.mouse_scroll(step.scroll_delta, step.x, step.y)
            case StepType.KEY_DOWN:
                if step.vk_code > 0:
                    held_keys[step.vk_code] = (step.scan_code, step.extended)
                    self._sender.key_down(
                        step.vk_code,
                        scan_code=step.scan_code,
                        extended=step.extended,
                        use_scan_code=options.use_scan_code,
                    )
            case StepType.KEY_UP:
                if step.vk_code > 0:
                    held_keys.pop(step.vk_code, None)
                    self._sender.key_up(
                        step.vk_code,
                        scan_code=step.scan_code,
                        extended=step.extended,
                        use_scan_code=options.use_scan_code,
                    )
            case StepType.KEY_PRESS:
                self._execute_key_press(step, options, held_keys)

    def _execute_key_press(
        self,
        step: MacroStep,
        options: PlaybackOptions,
        held_keys: dict[int, tuple[int, bool]],
    ) -> None:
        mod_vks: list[int] = []
        for mod in step.modifiers:
            mvk = MODIFIER_GROUP_TO_VK.get(mod)
            if mvk:
                mod_vks.append(mvk)
                mscan = get_scan_code(mvk)
                mext = is_extended_vk(mvk)
                held_keys[mvk] = (mscan, mext)
                self._sender.key_down(
                    mvk, scan_code=mscan, extended=mext, use_scan_code=options.use_scan_code
                )

        if step.vk_code > 0:
            held_keys[step.vk_code] = (step.scan_code, step.extended)
            self._sender.key_down(
                step.vk_code,
                scan_code=step.scan_code,
                extended=step.extended,
                use_scan_code=options.use_scan_code,
            )
            interruptible_sleep(self._stop_event, 15.0)
            held_keys.pop(step.vk_code, None)
            self._sender.key_up(
                step.vk_code,
                scan_code=step.scan_code,
                extended=step.extended,
                use_scan_code=options.use_scan_code,
            )

        for mvk in reversed(mod_vks):
            mscan, mext = held_keys.pop(mvk, (get_scan_code(mvk), is_extended_vk(mvk)))
            self._sender.key_up(
                mvk, scan_code=mscan, extended=mext, use_scan_code=options.use_scan_code
            )

    def _release_all_held(
        self,
        held_keys: dict[int, tuple[int, bool]],
        held_buttons: set[MouseButton],
        use_scan_code: bool,
    ) -> None:
        for button in list(held_buttons):
            with contextlib.suppress(Exception):
                self._sender.mouse_up(button)
        held_buttons.clear()

        for vk_code, (scan_code, extended) in list(held_keys.items()):
            with contextlib.suppress(Exception):
                self._sender.key_up(
                    vk_code,
                    scan_code=scan_code,
                    extended=extended,
                    use_scan_code=use_scan_code,
                )
        held_keys.clear()
