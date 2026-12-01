"""The zip directory reader. It does not contact Drive."""

from __future__ import annotations

import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from ml.uta_fetch import central_directory, wanted


class FetchTest(unittest.TestCase):
    def test_directory_finds_alert_and_drowsy_only(self) -> None:
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            archive = folder / "fold.zip"
            with zipfile.ZipFile(archive, "w") as handle:
                handle.writestr("Fold1_part1/04/0.mp4", b"alert-bytes")
                handle.writestr("Fold1_part1/04/5.mp4", b"middle")
                handle.writestr("Fold1_part1/04/10.mp4", b"drowsy-bytes")
                handle.writestr("Fold1_part1/readme.txt", b"notes")
            blob = archive.read_bytes()
            members = central_directory(blob, len(blob))
            chosen = wanted(members, {"04"})
        self.assertEqual(
            [(subject, level) for subject, level, _member in chosen],
            [("04", "0"), ("04", "10")],
        )


if __name__ == "__main__":
    unittest.main()
