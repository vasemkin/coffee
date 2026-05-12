"""
Unit and smoke tests for the coffee keep-awake utility.

Uses a fake cursor backend so tests run without Accessibility permissions
and without actually moving the real cursor.
"""

from __future__ import annotations

import subprocess
import sys
import time

import pytest

from coffee import Coffee, CoffeeConfig, CoffeeState, CursorBackend, parse_args


# ---------------------------------------------------------------------------
# Fake backend for deterministic testing
# ---------------------------------------------------------------------------


class FakeBackend:
    """In-memory cursor backend that records all operations."""

    def __init__(self, x: float = 100.0, y: float = 200.0) -> None:
        self.x = x
        self.y = y
        self.moves: list[tuple[float, float]] = []
        self.fail_moves = False

    def get_position(self) -> tuple[float, float]:
        return (self.x, self.y)

    def set_position(self, x: float, y: float) -> None:
        self.moves.append((x, y))
        if not self.fail_moves:
            self.x = x
            self.y = y


# ---------------------------------------------------------------------------
# Unit tests: CoffeeState
# ---------------------------------------------------------------------------


class TestCoffeeState:
    def test_initial_state(self) -> None:
        state = CoffeeState()
        assert state.is_running() is False
        assert state.move_count == 0
        assert state.direction == 1

    def test_start_stop(self) -> None:
        state = CoffeeState()
        state.start()
        assert state.is_running() is True
        state.stop()
        assert state.is_running() is False

    def test_flip_direction(self) -> None:
        state = CoffeeState()
        assert state.direction == 1
        result = state.flip_direction()
        assert result == -1
        assert state.direction == -1
        result = state.flip_direction()
        assert result == 1

    def test_record_move(self) -> None:
        state = CoffeeState()
        before = time.time()
        state.record_move()
        after = time.time()
        assert state.move_count == 1
        assert before <= state.last_moved <= after


# ---------------------------------------------------------------------------
# Unit tests: Coffee engine
# ---------------------------------------------------------------------------


class TestCoffeeNudge:
    def test_nudge_moves_cursor_by_configured_pixels(self) -> None:
        backend = FakeBackend(x=100.0, y=200.0)
        config = CoffeeConfig(interval=60, pixels=5)
        c = Coffee(config, backend=backend)
        c.state.start()

        c._nudge()

        assert len(backend.moves) == 1
        assert backend.moves[0] == (105.0, 205.0)
        assert backend.x == 105.0
        assert backend.y == 205.0

    def test_nudge_alternates_direction(self) -> None:
        backend = FakeBackend(x=100.0, y=200.0)
        config = CoffeeConfig(interval=60, pixels=3)
        c = Coffee(config, backend=backend)
        c.state.start()

        c._nudge()
        assert backend.x == 103.0
        assert backend.y == 203.0

        c._nudge()
        assert backend.x == 100.0
        assert backend.y == 200.0

    def test_nudge_records_state_on_success(self) -> None:
        backend = FakeBackend(x=50.0, y=50.0)
        config = CoffeeConfig(interval=60, pixels=1)
        c = Coffee(config, backend=backend)
        c.state.start()

        c._nudge()

        assert c.state.move_count == 1
        assert c.state.last_moved > 0

    def test_nudge_does_not_record_on_failure(self) -> None:
        backend = FakeBackend(x=50.0, y=50.0)
        backend.fail_moves = True
        config = CoffeeConfig(interval=60, pixels=1)
        c = Coffee(config, backend=backend)
        c.state.start()

        c._nudge()

        assert c.state.move_count == 0

    def test_default_pixel_movement_is_1(self) -> None:
        backend = FakeBackend(x=0.0, y=0.0)
        config = CoffeeConfig()
        c = Coffee(config, backend=backend)
        c.state.start()

        c._nudge()
        assert backend.moves[0] == (1.0, 1.0)


# ---------------------------------------------------------------------------
# Unit tests: start/stop lifecycle
# ---------------------------------------------------------------------------


class TestCoffeeLifecycle:
    def test_start_and_stop(self) -> None:
        backend = FakeBackend()
        config = CoffeeConfig(interval=1, pixels=1)
        c = Coffee(config, backend=backend)

        c.start()
        assert c.state.is_running() is True
        time.sleep(1.8)
        c.stop()

        assert c.state.is_running() is False
        assert c.state.move_count >= 1

    def test_double_start_is_idempotent(self) -> None:
        backend = FakeBackend()
        config = CoffeeConfig(interval=60, pixels=1)
        c = Coffee(config, backend=backend)

        c.start()
        c.start()
        assert c.state.is_running() is True
        c.stop()

    def test_stop_without_start(self) -> None:
        backend = FakeBackend()
        config = CoffeeConfig(interval=60, pixels=1)
        c = Coffee(config, backend=backend)
        c.stop()
        assert c.state.is_running() is False


# ---------------------------------------------------------------------------
# Unit tests: argument parsing
# ---------------------------------------------------------------------------


class TestParseArgs:
    def test_defaults(self) -> None:
        config = parse_args([])
        assert config.interval == 60
        assert config.pixels == 1
        assert config.verbose is False

    def test_custom_values(self) -> None:
        config = parse_args(["-i", "30", "-p", "5", "-v"])
        assert config.interval == 30
        assert config.pixels == 5
        assert config.verbose is True

    def test_long_flags(self) -> None:
        config = parse_args(["--interval", "120", "--pixels", "2", "--verbose"])
        assert config.interval == 120
        assert config.pixels == 2
        assert config.verbose is True

    def test_invalid_interval_exits(self) -> None:
        with pytest.raises(SystemExit):
            parse_args(["-i", "0"])

    def test_invalid_pixels_exits(self) -> None:
        with pytest.raises(SystemExit):
            parse_args(["-p", "0"])


# ---------------------------------------------------------------------------
# Smoke test: verify the script is importable and runnable
# ---------------------------------------------------------------------------


class TestSmoke:
    def test_module_import(self) -> None:
        import coffee  # noqa: F401

        assert hasattr(coffee, "Coffee")
        assert hasattr(coffee, "main")

    def test_help_flag(self) -> None:
        result = subprocess.run(
            [sys.executable, "-m", "coffee", "--help"],
            capture_output=True,
            text=True,
            cwd=str(__file__).rsplit("/", 1)[0],
        )
        assert result.returncode == 0
        assert "keep your mac awake" in result.stdout.lower()

    def test_script_starts_and_stops(self) -> None:
        """Verify the script can start, run briefly, and be terminated cleanly."""
        proc = subprocess.Popen(
            [sys.executable, "coffee.py", "-i", "1", "-v"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(__file__).rsplit("/", 1)[0],
        )
        time.sleep(0.5)
        proc.terminate()
        proc.wait(timeout=5)
        assert proc.returncode in (0, -15, 15)


# ---------------------------------------------------------------------------
# Integration-style: verify thread safety under rapid start/stop
# ---------------------------------------------------------------------------


class TestThreadSafety:
    def test_rapid_start_stop(self) -> None:
        backend = FakeBackend()
        config = CoffeeConfig(interval=1, pixels=1)
        c = Coffee(config, backend=backend)

        for _ in range(10):
            c.start()
            time.sleep(0.05)
            c.stop()

        assert c.state.is_running() is False

    def test_backend_protocol_compliance(self) -> None:
        """FakeBackend satisfies CursorBackend protocol."""
        backend = FakeBackend()
        assert hasattr(backend, "get_position")
        assert hasattr(backend, "set_position")
        pos = backend.get_position()
        assert isinstance(pos, tuple)
        assert len(pos) == 2
