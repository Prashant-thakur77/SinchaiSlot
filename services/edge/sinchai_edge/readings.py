"""Readings taken while nobody listens: one a minute for at least three days, on disk when there is one. The oldest goes first."""

from __future__ import annotations

import contextlib
import json
import os
from collections import deque
from pathlib import Path

KEEP = 4 * 24 * 60


class Readings:
    def __init__(self, path: Path | None = None):
        self.path, self._minute = path, ""
        self.kept: deque[dict] = deque(maxlen=KEEP)
        self._lines = 0
        if path and path.exists():
            for line in path.read_text().splitlines():
                with contextlib.suppress(ValueError):  # the power went while this line was written
                    self.kept.append(json.loads(line))
            self._rewrite()

    def __len__(self) -> int:
        return len(self.kept)

    def add(self, msg: dict) -> None:
        minute = str(msg["ts"])[:16]
        if minute == self._minute:
            return
        self._minute = minute
        self.kept.append({**msg, "stored": True})
        if self.path:
            if self._lines >= 2 * KEEP:
                return self._rewrite()
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as f:
                f.write(json.dumps(self.kept[-1]) + "\n")
            self._lines += 1

    def sent(self) -> None:
        """The oldest one has left. After a power cut some may be sent a second time; they carry their own time."""
        self.kept.popleft()
        if not self.kept and self.path:
            self.path.unlink(missing_ok=True)
            self._lines = 0

    def _rewrite(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(m) + "\n" for m in self.kept))
        os.replace(tmp, self.path)  # a power cut leaves the old file or the new one
        self._lines = len(self.kept)
