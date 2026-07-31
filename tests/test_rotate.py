import gzip
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from logrot.rotate import (
    LogFile,
    RotationError,
    discover,
    list_archives,
    parse_size,
    prune,
    run,
    select_for_rotation,
)

STAMP = datetime(2024, 4, 1, 9, 15, tzinfo=timezone.utc)


def write_log(directory: Path, name: str, payload: bytes) -> Path:
    path = directory / name
    path.write_bytes(payload)
    return path


class ParseSizeTest(unittest.TestCase):
    def test_plain_bytes(self) -> None:
        self.assertEqual(parse_size("512"), 512)

    def test_binary_suffixes(self) -> None:
        self.assertEqual(parse_size("10K"), 10 * 1024)
        self.assertEqual(parse_size("10m"), 10 * 1024 * 1024)
        self.assertEqual(parse_size("1G"), 1024 ** 3)

    def test_rejects_unknown_suffix(self) -> None:
        with self.assertRaises(RotationError):
            parse_size("10MB")

    def test_rejects_empty_value(self) -> None:
        with self.assertRaises(RotationError):
            parse_size("")


class SelectionTest(unittest.TestCase):
    def test_selects_only_large_files(self) -> None:
        logs = [
            LogFile(path=Path("small.log"), size=10, modified=1.0),
            LogFile(path=Path("large.log"), size=2048, modified=2.0),
        ]
        selected = select_for_rotation(logs, max_bytes=1024)
        self.assertEqual([item.name for item in selected], ["large.log"])

    def test_zero_threshold_is_rejected(self) -> None:
        with self.assertRaises(RotationError):
            select_for_rotation([], max_bytes=0)


class DiscoverTest(unittest.TestCase):
    def test_returns_files_matching_pattern(self) -> None:
        with TemporaryDirectory() as raw:
            directory = Path(raw)
            write_log(directory, "access.log", b"one")
            write_log(directory, "notes.txt", b"two")
            names = [item.name for item in discover(directory)]
            self.assertEqual(names, ["access.log"])


class RunTest(unittest.TestCase):
    def test_rotates_oversized_file(self) -> None:
        with TemporaryDirectory() as raw:
            directory = Path(raw)
            write_log(directory, "access.log", b"x" * 4096)
            write_log(directory, "error.log", b"y" * 32)
            report = run(directory, max_bytes=1024, keep=7, now=STAMP)
            self.assertEqual(report.rotated, ("access.log.20240401T091500Z.gz",))
            self.assertEqual(report.skipped, ("error.log",))
            self.assertEqual((directory / "access.log").read_bytes(), b"")
            with gzip.open(directory / "access.log.20240401T091500Z.gz", "rb") as handle:
                self.assertEqual(handle.read(), b"x" * 4096)

    def test_keep_zero_removes_the_fresh_archive(self) -> None:
        with TemporaryDirectory() as raw:
            directory = Path(raw)
            write_log(directory, "access.log", b"x" * 4096)
            report = run(directory, max_bytes=1024, keep=0, now=STAMP)
            self.assertEqual(report.removed, ("access.log.20240401T091500Z.gz",))
            self.assertEqual(list_archives(directory), [])

    def test_dry_run_leaves_files_alone(self) -> None:
        with TemporaryDirectory() as raw:
            directory = Path(raw)
            path = write_log(directory, "access.log", b"x" * 4096)
            report = run(directory, max_bytes=1024, dry_run=True, now=STAMP)
            self.assertTrue(report.dry_run)
            self.assertEqual(report.rotated, ("access.log",))
            self.assertEqual(path.read_bytes(), b"x" * 4096)

    def test_missing_directory_raises(self) -> None:
        with TemporaryDirectory() as raw:
            with self.assertRaises(RotationError):
                run(Path(raw) / "missing", max_bytes=1024)

    def test_prune_keeps_the_newest_archives(self) -> None:
        with TemporaryDirectory() as raw:
            directory = Path(raw)
            for index in range(3):
                target = directory / f"access.log.2024040{index}T000000Z.gz"
                target.write_bytes(b"z")
            removed = prune(list_archives(directory), keep=1)
            self.assertEqual(len(removed), 2)
            remaining = [item.name for item in list_archives(directory)]
            self.assertEqual(remaining, ["access.log.20240402T000000Z.gz"])
