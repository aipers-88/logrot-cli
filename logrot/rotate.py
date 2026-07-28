"""Size-aware rotation for nginx access logs."""

from __future__ import annotations

import gzip
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

SIZE_UNITS = {"b": 1, "k": 1024, "m": 1024 * 1024, "g": 1024 * 1024 * 1024}
SIZE_RE = re.compile(r"^(?P<number>\d+)(?P<unit>[bkmg]?)$", re.IGNORECASE)
STAMP_FORMAT = "%Y%m%dT%H%M%SZ"


class RotationError(Exception):
    """Raised when a rotation request cannot be satisfied."""


def parse_size(text: str) -> int:
    """Turn a ``10M`` style value into a byte count."""
    match = SIZE_RE.match(str(text).strip())
    if match is None:
        raise RotationError(f"unsupported size value: {text!r}")
    number = int(match.group("number"))
    unit = (match.group("unit") or "b").lower()
    return number * SIZE_UNITS[unit]


@dataclass(frozen=True)
class LogFile:
    """A log file with the metadata rotation cares about."""

    path: Path
    size: int
    modified: float

    @property
    def name(self) -> str:
        return self.path.name


@dataclass(frozen=True)
class Report:
    """Outcome of a single rotation pass."""

    rotated: tuple[str, ...] = ()
    skipped: tuple[str, ...] = ()
    removed: tuple[str, ...] = ()
    dry_run: bool = False

    def as_dict(self) -> dict:
        return {
            "rotated": list(self.rotated),
            "skipped": list(self.skipped),
            "removed": list(self.removed),
            "dry_run": self.dry_run,
        }


def discover(directory: Path, pattern: str = "*.log") -> list[LogFile]:
    """Return matching files ordered from oldest to newest."""
    found = []
    for path in directory.glob(pattern):
        if not path.is_file():
            continue
        stat = path.stat()
        found.append(LogFile(path=path, size=stat.st_size, modified=stat.st_mtime))
    found.sort(key=lambda item: (item.modified, item.name))
    return found


def select_for_rotation(logs: list[LogFile], max_bytes: int) -> list[LogFile]:
    """Pick the files sitting at or above the size threshold."""
    if max_bytes <= 0:
        raise RotationError("max_bytes must be positive")
    return [item for item in logs if item.size >= max_bytes]


def archive_path(log: LogFile, stamp: datetime) -> Path:
    """Name the archive that belongs to ``log`` at ``stamp``."""
    return log.path.with_name(f"{log.path.name}.{stamp.strftime(STAMP_FORMAT)}.gz")


def compress(log: LogFile, stamp: datetime) -> Path:
    """Gzip a log file, then empty the live file without touching its mtime."""
    target = archive_path(log, stamp)
    if target.exists():
        raise RotationError(f"archive already exists: {target.name}")
    with log.path.open("rb") as source, gzip.open(target, "wb") as sink:
        while True:
            chunk = source.read(65536)
            if not chunk:
                break
            sink.write(chunk)
    log.path.write_bytes(b"")
    os.utime(log.path, (log.modified, log.modified))
    return target


def list_archives(directory: Path, pattern: str = "*.log") -> list[Path]:
    """Return existing archives ordered from oldest to newest."""
    candidates = [item for item in directory.glob(f"{pattern}.*.gz") if item.is_file()]
    candidates.sort(key=lambda item: (item.stat().st_mtime, item.name))
    return candidates


def prune(archives: list[Path], keep: int) -> list[str]:
    """Delete the oldest archives so at most ``keep`` remain."""
    if keep < 0:
        raise RotationError("keep must not be negative")
    surplus = archives[: max(len(archives) - keep, 0)]
    removed = []
    for path in surplus:
        path.unlink()
        removed.append(path.name)
    return removed


def run(
    directory: Path,
    max_bytes: int,
    keep: int = 7,
    pattern: str = "*.log",
    dry_run: bool = False,
    now: datetime | None = None,
) -> Report:
    """Rotate oversized logs in ``directory`` and prune old archives."""
    directory = Path(directory)
    if not directory.is_dir():
        raise RotationError(f"not a directory: {directory}")
    stamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    logs = discover(directory, pattern)
    selected = select_for_rotation(logs, max_bytes)
    chosen = {item.path for item in selected}
    skipped = tuple(item.name for item in logs if item.path not in chosen)
    rotated = []
    for log in selected:
        rotated.append(log.name if dry_run else compress(log, stamp).name)
    removed = () if dry_run else tuple(prune(list_archives(directory, pattern), keep))
    return Report(tuple(rotated), skipped, removed, dry_run)
