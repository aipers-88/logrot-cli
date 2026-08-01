import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from logrot.cli import main


class MainTest(unittest.TestCase):
    def test_json_report(self) -> None:
        with TemporaryDirectory() as raw:
            directory = Path(raw)
            (directory / "access.log").write_bytes(b"x" * 2048)
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["--dir", str(directory), "--max-bytes", "1K", "--json"])
            self.assertEqual(code, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(len(payload["rotated"]), 1)
            self.assertFalse(payload["dry_run"])

    def test_missing_directory_exits_one(self) -> None:
        with TemporaryDirectory() as raw:
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = main(["--dir", str(Path(raw) / "missing")])
            self.assertEqual(code, 1)
            self.assertIn("not a directory", err.getvalue())

    def test_negative_keep_is_a_usage_error(self) -> None:
        with TemporaryDirectory() as raw:
            err = io.StringIO()
            with redirect_stderr(err), self.assertRaises(SystemExit) as caught:
                main(["--dir", raw, "--keep", "-1"])
            self.assertEqual(caught.exception.code, 2)
