"""Records set abroad (EPF / IPF), read from the snapshot that scripts/fetch_opl_records.py writes.

The web app never talks to OpenPowerlifting. It serves whatever snapshot is on disk, re-reading it
when the file changes, so the batch job can run, fail or be late without the API noticing: a
missing, half-written or corrupt file just means "keep the last good snapshot" (or none yet).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from pydantic import BaseModel, ValidationError

log = logging.getLogger(__name__)


class ExternalRecordOut(BaseModel):
    kg: float
    lifter: str
    date: str
    fed: str  # "EPF" or "IPF"
    meet: str  # OpenPowerlifting meet path, e.g. "epf/1814"


class ExternalRowOut(BaseModel):
    label: str  # weight class
    records: dict[str, ExternalRecordOut]  # squat / bench / deadlift / total


class ExternalSectionOut(BaseModel):
    sex: str
    equipment: str  # "classic" or "equipped"
    division: str  # local age division; "" = all ages
    title: str
    stale: bool = False  # the last refresh of this page failed; these are older values
    fetched_at: str | None = None
    rows: list[ExternalRowOut]


class ExternalSnapshotOut(BaseModel):
    generated_at: str | None = None
    source: str = "https://www.openpowerlifting.org"
    stale_pages: int = 0
    sections: list[ExternalSectionOut] = []


class ExternalRecords:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._stamp: tuple[int, int] | None = None
        self._snapshot = ExternalSnapshotOut()

    def get(self) -> ExternalSnapshotOut:
        try:
            st = self.path.stat()
        except OSError:
            return self._snapshot
        stamp = (st.st_mtime_ns, st.st_size)
        if stamp != self._stamp:
            try:
                self._snapshot = ExternalSnapshotOut.model_validate(
                    json.loads(self.path.read_text(encoding="utf-8")))
            except (OSError, ValueError, ValidationError) as e:
                log.warning("ignoring unreadable external records file %s: %s", self.path, e)
            self._stamp = stamp  # do not retry the same bad bytes on every request
        return self._snapshot
