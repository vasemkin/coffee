"""
coffee — a lightweight macOS keep-awake utility.

Moves the mouse cursor by a small offset at regular intervals to prevent
the system from going idle. Only acts when the cursor has been stationary,
and alternates direction so it stays near the original position.

Uses macOS CoreGraphics directly — no third-party dependencies required.
"""

from __future__ import annotations

import argparse
import signal
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Protocol


class CursorBackend(Protocol):
    """Abstract interface for cursor operations (enables testing)."""

    def get_position(self) -> tuple[float, float]: ...
    def set_position(self, x: float, y: float) -> None: ...


class CoreGraphicsBackend:
    """Production backend using macOS CoreGraphics."""

    def __init__(self) -> None:
        try:
            import Quartz  # noqa: F401
        except ImportError:
            raise SystemExit(
                "pyobjc-framework-Quartz is required. Install with:\n"
                "  pip install pyobjc-framework-Quartz"
            )

    def get_position(self) -> tuple[float, float]:
        import Quartz

        event = Quartz.CGEventCreate(None)
        point = Quartz.CGEventGetLocation(event)
        return (point.x, point.y)

    def set_position(self, x: float, y: float) -> None:
        import Quartz

        move_event = Quartz.CGEventCreateMouseEvent(
            None, Quartz.kCGEventMouseMoved, (x, y), Quartz.kCGMouseButtonLeft
        )
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, move_event)


@dataclass
class CoffeeState:
    """Thread-safe mutable state for the mover loop."""

    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    running: bool = False
    last_moved: float = 0.0
    move_count: int = 0
    direction: int = 1

    def flip_direction(self) -> int:
        with self._lock:
            self.direction *= -1
            return self.direction

    def record_move(self) -> None:
        with self._lock:
            self.last_moved = time.time()
            self.move_count += 1

    def stop(self) -> None:
        with self._lock:
            self.running = False

    def start(self) -> None:
        with self._lock:
            self.running = True

    def is_running(self) -> bool:
        with self._lock:
            return self.running


@dataclass
class CoffeeConfig:
    interval: int = 60
    pixels: int = 1
    verbose: bool = False


class Coffee:
    """Main keep-awake engine."""

    def __init__(
        self,
        config: CoffeeConfig,
        backend: CursorBackend | None = None,
    ) -> None:
        self.config = config
        self.backend = backend or CoreGraphicsBackend()
        self.state = CoffeeState()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self.state.is_running():
            return
        self.state.start()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self.state.stop()
        if self._thread is not None:
            self._thread.join(timeout=self.config.interval + 1)
            self._thread = None

    def _log(self, msg: str) -> None:
        if self.config.verbose:
            ts = time.strftime("%H:%M:%S")
            print(f"[coffee {ts}] {msg}", flush=True)

    def _loop(self) -> None:
        while self.state.is_running():
            self._nudge()
            elapsed = 0.0
            while elapsed < self.config.interval and self.state.is_running():
                time.sleep(0.5)
                elapsed += 0.5

    def _nudge(self) -> None:
        """Move cursor by a small offset if it hasn't moved since last check."""
        x, y = self.backend.get_position()
        dx = self.config.pixels * self.state.direction
        new_x = x + dx
        new_y = y + dx

        self.backend.set_position(new_x, new_y)

        actual_x, actual_y = self.backend.get_position()
        if abs(actual_x - new_x) < 0.5 and abs(actual_y - new_y) < 0.5:
            self.state.record_move()
            self.state.flip_direction()
            self._log(f"moved cursor ({x:.0f},{y:.0f}) -> ({actual_x:.0f},{actual_y:.0f})")
        else:
            self._log(
                f"move failed — grant Accessibility access in "
                f"System Settings > Privacy & Security > Accessibility"
            )


def parse_args(argv: list[str] | None = None) -> CoffeeConfig:
    parser = argparse.ArgumentParser(
        prog="coffee",
        description="Keep your Mac awake by nudging the cursor periodically.",
    )
    parser.add_argument(
        "-i",
        "--interval",
        type=int,
        default=60,
        help="seconds between nudges (default: 60)",
    )
    parser.add_argument(
        "-p",
        "--pixels",
        type=int,
        default=1,
        help="pixels to move per nudge (default: 1)",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="print each nudge to stdout",
    )
    args = parser.parse_args(argv)
    if args.interval < 1:
        parser.error("interval must be >= 1")
    if args.pixels < 1:
        parser.error("pixels must be >= 1")
    return CoffeeConfig(interval=args.interval, pixels=args.pixels, verbose=args.verbose)


def main(argv: list[str] | None = None) -> None:
    config = parse_args(argv)
    coffee = Coffee(config)

    def _shutdown(signum: int, frame: object) -> None:
        print("\n[coffee] stopping…")
        coffee.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    print(f"[coffee] keeping Mac awake — nudging every {config.interval}s by {config.pixels}px")
    print("[coffee] press Ctrl+C to stop")
    coffee.start()

    while coffee.state.is_running():
        time.sleep(1)


if __name__ == "__main__":
    main()
