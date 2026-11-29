"""Memoria delle notizie già inviate (file JSON locale)."""

from __future__ import annotations

import json
import logging
import os
import tempfile
import time
from pathlib import Path

log = logging.getLogger(__name__)


class SeenStore:
    def __init__(self, path: str | Path, retention_days: int = 7):
        self.path = Path(path)
        self.retention_s = retention_days * 86400
        self.seen: dict[str, float] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.seen = {k: float(v) for k, v in data.get("seen", {}).items()}
        except (OSError, ValueError) as exc:
            log.warning("Stato illeggibile (%s), riparto da zero: %s", self.path, exc)
            self.seen = {}
        now = time.time()
        self.seen = {u: ts for u, ts in self.seen.items() if now - ts <= self.retention_s}

    def __contains__(self, url: str) -> bool:
        return url in self.seen

    def mark(self, urls: list[str]) -> None:
        now = time.time()
        for url in urls:
            self.seen[url] = now

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".state-", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"seen": self.seen}, fh)
        os.replace(tmp, self.path)  # scrittura atomica
