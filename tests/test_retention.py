import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from logrot.rotate import list_archives, run

STAMP = datetime(2024, 5, 2, 6, 0, tzinfo=timezone.utc)


class RetentionTest(unittest.TestCase):
    def test_repeated_passes_respect_keep(self) -> None:
        with TemporaryDirectory() as raw:
            directory = Path(raw)
            for hour in range(3):
                (directory / "access.log").write_bytes(b"x" * 4096)
                report = run(directory, max_bytes=1024, keep=2, now=STAMP.replace(hour=hour))
                self.assertEqual(len(report.rotated), 1)
            self.assertEqual(len(list_archives(directory)), 2)

    def test_keep_zero_leaves_no_archives(self) -> None:
        with TemporaryDirectory() as raw:
            directory = Path(raw)
            (directory / "access.log").write_bytes(b"x" * 4096)
            report = run(directory, max_bytes=1024, keep=0, now=STAMP)
            self.assertEqual(len(report.removed), 1)
            self.assertEqual(list_archives(directory), [])
