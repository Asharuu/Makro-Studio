"""Auto Clicker engine supporting interval, random offset, click types, and targets."""

from __future__ import annotations

import random
import threading
from collections.abc import Callable

from makro_studio.core.models import AutoClickConfig, ClickType, CursorMode, RepeatMode
from makro_studio.core.player import high_resolution_timer, interruptible_sleep
from makro_studio.core.win32_input import InputSenderProtocol


class AutoClickerEngine:
    """Runs periodic mouse clicks on a background worker thread."""

    def __init__(self, sender: InputSenderProtocol) -> None:
        self._sender = sender
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def start(
        self,
        config: AutoClickConfig,
        on_tick: Callable[[int], None] | None = None,
        on_finished: Callable[[], None] | None = None,
    ) -> None:
        """Start clicking asynchronously using a snapshot of `config`."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            cfg_copy = AutoClickConfig(
                hours=config.hours,
                minutes=config.minutes,
                seconds=config.seconds,
                milliseconds=config.milliseconds,
                random_offset_ms=config.random_offset_ms,
                button=config.button,
                click_type=config.click_type,
                repeat_mode=config.repeat_mode,
                repeat_count=config.repeat_count,
                cursor_mode=config.cursor_mode,
                fixed_x=config.fixed_x,
                fixed_y=config.fixed_y,
            )
            self._thread = threading.Thread(
                target=self._run,
                args=(cfg_copy, on_tick, on_finished),
                name="AutoClickerThread",
                daemon=True,
            )
            self._thread.start()

    def stop(self, join_timeout: float = 2.0) -> None:
        """Stop clicking immediately and wait for worker thread."""
        self._stop_event.set()
        with self._lock:
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=join_timeout)

    def _run(
        self,
        config: AutoClickConfig,
        on_tick: Callable[[int], None] | None,
        on_finished: Callable[[], None] | None,
    ) -> None:
        clicks_done = 0
        click_count = 2 if config.click_type == ClickType.DOUBLE else 1
        base_ms = config.base_interval_ms()
        tx = config.fixed_x if config.cursor_mode == CursorMode.FIXED else None
        ty = config.fixed_y if config.cursor_mode == CursorMode.FIXED else None

        try:
            with high_resolution_timer():
                while not self._stop_event.is_set():
                    self._sender.mouse_click(
                        button=config.button,
                        click_count=click_count,
                        x=tx,
                        y=ty,
                    )
                    clicks_done += 1
                    if on_tick is not None:
                        on_tick(clicks_done)

                    if (
                        config.repeat_mode == RepeatMode.COUNT
                        and clicks_done >= config.repeat_count
                    ):
                        break

                    delay_ms = float(base_ms)
                    if config.random_offset_ms > 0:
                        jitter = random.randint(-config.random_offset_ms, config.random_offset_ms)
                        delay_ms = float(max(1, base_ms + jitter))

                    if not interruptible_sleep(self._stop_event, delay_ms):
                        break
        finally:
            if on_finished is not None:
                on_finished()
