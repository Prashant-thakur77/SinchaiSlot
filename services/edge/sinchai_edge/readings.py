"""Messages that wait while nobody listens, on disk when there is one, the oldest first: every event, and of the readings one a
minute for at least three days."""

from __future__ import annotations

import contextlib
import json
import os
from collections import deque
from pathlib import Path

KEEP = 4 * 24 * 60
KEEP_EVENTS = 10_000  # weeks of them


class Waiting:
    """After a power cut some that were sent already may be sent a second time; they carry their own time."""

    keep, sync = KEEP_EVENTS, True

    def __init__(self, path: Path | None = None):
        self.path = path
        self.kept: deque[dict] = deque(maxlen=self.keep)
        self._lines = 0
        if path and path.exists():
            for line in path.read_text().splitlines():
                with contextlib.suppress(ValueError):  # the power went while this line was written
                    self.kept.append(json.loads(line))
            self._rewrite()

    def __len__(self) -> int:
        return len(self.kept)

    def add(self, msg: dict) -> None:
        self.kept.append(msg)
        if not self.path:
            return
        if self._lines >= 2 * self.keep:
            return self._rewrite()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as f:
            f.write(json.dumps(msg) + "\n")
            if self.sync:
                f.flush()
                os.fsync(f.fileno())
        self._lines += 1

    def sent(self) -> None:
        """The oldest one has left."""
        self.kept.popleft()
        if not self.kept and self.path:
            self.path.unlink(missing_ok=True)
            self._lines = 0

    def _rewrite(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(m) + "\n" for m in self.kept))
        os.replace(tmp, self.path)  # a power cut leaves the old file or the new one
        self._lines = len(self.kept)


class Readings(Waiting):
    keep, sync = KEEP, False  # a power cut may cost the last one

    def __init__(self, path: Path | None = None):
        self._minute = ""
        super().__init__(path)

    def add(self, msg: dict) -> None:
        minute = str(msg["ts"])[:16]
        if minute != self._minute:
            self._minute = minute
            super().add({**msg, "stored": True})
