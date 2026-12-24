"""Minimal dependency-free multi-bar console progress.

One bar per engine, updated concurrently from worker threads; a single renderer
thread owns the terminal so writes never interleave. Falls back to periodic line
prints when stderr is not a TTY (SSH / CI logs).
"""
from __future__ import annotations

import sys
import threading
import time


class _Task:
    __slots__ = ("name", "done", "total", "phase", "t0", "t_end", "error")

    def __init__(self, name: str, total: int):
        self.name = name
        self.done = 0
        self.total = max(1, total)
        self.phase = "waiting"
        self.t0 = time.perf_counter()
        self.t_end: float | None = None
        self.error: str | None = None


class ProgressBoard:
    def __init__(self, names_totals: list[tuple[str, int]], stream=None, fps: float = 12.0):
        self._tasks = {n: _Task(n, t) for n, t in names_totals}
        self._lock = threading.Lock()
        self._stream = stream or sys.stderr
        self._tty = self._stream.isatty()
        self._interval = 1.0 / fps if self._tty else 2.0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lines = 0
        self._width = 28

    # -- worker-facing API --
    def advance(self, name: str, delta: int, phase: str | None = None) -> None:
        with self._lock:
            t = self._tasks[name]
            t.done += delta
            if phase:
                t.phase = phase

    def finish(self, name: str, phase: str = "done") -> None:
        with self._lock:
            t = self._tasks[name]
            t.done = t.total
            t.phase = phase
            t.t_end = time.perf_counter()

    def fail(self, name: str, error: str) -> None:
        with self._lock:
            t = self._tasks[name]
            t.phase = "FAILED"
            t.error = error
            t.t_end = time.perf_counter()

    # -- lifecycle --
    def __enter__(self) -> "ProgressBoard":
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join()
        self._render(final=True)

    # -- rendering --
    def _run(self) -> None:
        while not self._stop.is_set():
            self._render()
            self._stop.wait(self._interval)  # returns at once when the board closes

    def _bar(self, t: _Task) -> str:
        frac = min(1.0, t.done / t.total)
        filled = int(self._width * frac)
        bar = "█" * filled + "░" * (self._width - filled)
        elapsed = (t.t_end or time.perf_counter()) - t.t0
        rate = t.done / elapsed if elapsed > 0 else 0
        return (f"{t.name:22.22s} |{bar}| {frac*100:5.1f}%  "
                f"{t.done:>9,}/{t.total:<9,} {rate:>8,.0f}/s  {t.phase}")

    def _render(self, final: bool = False) -> None:
        with self._lock:
            lines = [self._bar(t) for t in self._tasks.values()]
        if self._tty:
            out = ""
            if self._lines:
                out += f"\x1b[{self._lines}A"          # cursor up
            out += "".join("\x1b[2K" + ln + "\n" for ln in lines)  # clear + write
            self._stream.write(out)
            self._stream.flush()
            self._lines = len(lines)
        elif final or not hasattr(self, "_last_log") or time.perf_counter() - self._last_log >= self._interval:
            for ln in lines:
                self._stream.write(ln + "\n")
            self._stream.flush()
            self._last_log = time.perf_counter()
