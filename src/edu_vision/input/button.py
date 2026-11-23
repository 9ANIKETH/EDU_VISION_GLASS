"""Button state machine: 1/2/3 presses and long press, with debounce."""

from __future__ import annotations

import queue
import threading
import time
from enum import Enum
from typing import Any, Dict, Optional

from ..hal.base import GPIO


class ButtonEvent(Enum):
    SINGLE = "single"
    DOUBLE = "double"
    TRIPLE = "triple"
    LONG = "long"
    QUAD = "quad"   # 4 quick presses -> SOS (see sos.enabled)


class ButtonStateMachine:
    """Polls a GPIO button and emits semantic events.

    Debounce and long-press detection are handled here, not in the HAL.
    Timings come from config and can be shortened in tests.
    """

    def __init__(self, gpio: GPIO, cfg: Dict[str, Any], log: Any) -> None:
        self.gpio = gpio
        self.log = log
        gcfg = cfg["gpio"]
        self.debounce_s = float(gcfg.get("button_debounce_ms", 60)) / 1000.0
        self.long_s = float(gcfg.get("button_long_press_ms", 900)) / 1000.0
        self.multi_s = float(gcfg.get("button_multi_click_window_ms", 450)) / 1000.0
        self.events: "queue.Queue[ButtonEvent]" = queue.Queue()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._gpio_error_logged = False
        self._thread = threading.Thread(target=self._run, name="button-state", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        self._thread = None

    def poll(self, timeout_s: float = 0.2) -> Optional[ButtonEvent]:
        try:
            return self.events.get(timeout=timeout_s)
        except queue.Empty:
            return None

    def _read(self, now: float) -> tuple[bool, float]:
        """GPIO reads must never kill the polling thread."""
        try:
            return bool(self.gpio.button_pressed()), now
        except Exception as exc:
            if not getattr(self, "_gpio_error_logged", False):
                self.log.warning("GPIO button read failed: %s", exc)
                self._gpio_error_logged = True
            return False, now

    def _run(self) -> None:
        now = time.monotonic()
        raw_state, _ = self._read(now)
        stable_since = now
        pressed = raw_state
        # If the button is already held at startup, time the hold correctly.
        press_started: Optional[float] = now if pressed else None
        long_emitted = False
        pending_clicks = 0
        click_deadline: Optional[float] = None

        while not self._stop.is_set():
            now = time.monotonic()
            raw, _ = self._read(now)

            if raw != pressed and (now - stable_since) >= self.debounce_s:
                pressed = raw
                stable_since = now
                if pressed:
                    press_started = now
                    long_emitted = False
                else:
                    duration = now - press_started if press_started is not None else 0.0
                    if not long_emitted:
                        if duration >= self.long_s:
                            self.events.put(ButtonEvent.LONG)
                            long_emitted = True
                            # A long press must not leave a stale tap queued.
                            pending_clicks = 0
                            click_deadline = None
                        else:
                            pending_clicks += 1
                            click_deadline = now + self.multi_s
                    press_started = None

            if pressed and press_started is not None and not long_emitted:
                if (now - press_started) >= self.long_s:
                    self.events.put(ButtonEvent.LONG)
                    long_emitted = True
                    pending_clicks = 0
                    click_deadline = None

            if not pressed and pending_clicks and click_deadline is not None and now >= click_deadline:
                if pending_clicks == 1:
                    self.events.put(ButtonEvent.SINGLE)
                elif pending_clicks == 2:
                    self.events.put(ButtonEvent.DOUBLE)
                elif pending_clicks == 4:
                    self.events.put(ButtonEvent.QUAD)
                else:
                    self.events.put(ButtonEvent.TRIPLE)
                pending_clicks = 0
                click_deadline = None

            time.sleep(0.005)

        self.log.debug("Button state machine stopped")
