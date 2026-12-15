"""The tests of tools/pins.py: a pin is met only by its version whole, never by a longer one that holds it.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

The tools are not run: `version_output` is stood in for by each tool's printed line, and the pin files are written
in a temporary folder.
"""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pins  # noqa: E402


class AtPin(unittest.TestCase):
    def test_the_version_as_each_tool_prints_it_meets_its_pin(self) -> None:
        for version, output in (
            ("1.14.1", "Version: 1.14.1"),
            ("0.9.152", "cargo-nextest 0.9.152 (26ebeda79 2026-11-13)\nrelease: 0.9.152"),
            ("2026.17", "2026.17-25-gc7954ebd1"),
            ("1.100.1", "rustc 1.100.1 (20ddd0171 2026-11-25)"),
            ("16.0.0", "ripgrep 16.0.0\n\nfeatures:-pcre2"),
            ("16.0.0", "ripgrep 16.0.0 (rev 1234abcd)\n\nfeatures:+pcre2"),
        ):
            with self.subTest(output=output):
                self.assertTrue(pins.at_pin(version, output))

    def test_a_longer_version_that_holds_the_pin_does_not_meet_it(self) -> None:
        for version, output in (
            ("1.14.1", "Version: 1.14.10"),
            ("1.14.1", "Version: 11.14.1"),
            ("1.14.1", "Version: 1.14.1-rc.1"),
            ("2026.17", "2026.170"),
            ("2026.17", "2026.17.1"),
            ("16.0.0", "ripgrep 16.0.10"),
        ):
            with self.subTest(output=output):
                self.assertFalse(pins.at_pin(version, output))

    def test_faults_names_a_tool_off_its_pin_by_a_longer_version(self) -> None:
        printed = {"rustc": "rustc 1.100.1 (x)", "cargo": "Version: 1.14.10"}
        row = '[cargo-shear]\ncommand = ["cargo", "shear", "--version"]\nversion = "1.14.1"\ninstall = "x"\n'
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "tools").mkdir()
            (root / "tools" / "pins.toml").write_text(row, encoding="utf-8")
            (root / "rust-toolchain.toml").write_text('[toolchain]\nchannel = "1.100.1"\n', encoding="utf-8")
            with (
                mock.patch.object(pins, "ROOT", root),
                mock.patch.object(pins, "version_output", side_effect=lambda command, _: printed[command[0]]),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                found = pins.faults()
        self.assertEqual(found, ["cargo-shear: pinned to 1.14.1, found 'Version: 1.14.10'. Install: x"])


if __name__ == "__main__":
    unittest.main()
