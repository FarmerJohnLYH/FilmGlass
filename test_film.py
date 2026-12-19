import csv
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import Film


class FilmTest(unittest.TestCase):
    def test_workflow(self):
        with TemporaryDirectory(dir=Path.cwd()) as tmp:
            folder = Path(tmp)
            report = folder / "report.csv"
            with patch.multiple(
                Film, home=folder, report=report, log=folder / "undo.jsonl"
            ):
                src = folder / "DEMO-001.mp4"
                src.write_bytes(b"sample")
                self.assertFalse(Film.analyze(src)[0])
                shutil.copyfile(
                    Path(__file__).with_name("titles.example.json"),
                    folder / "titles.json",
                )
                name, _ = Film.analyze(src)
                self.assertEqual(name, "DEMO-001 海边来信 - Letters from the Coast")
                dst = src.with_name(name + ".mp4")
                ident = Film.identity(src)
                dst.touch()
                with self.assertRaises(ValueError):
                    Film.move(src, dst, ident)
                dst.unlink()
                Film.move(src, dst, ident)
                self.assertFalse(Film.analyze(dst)[0])
                Film.move(dst, src, ident, True)
                self.assertEqual(src.read_bytes(), b"sample")
                with report.open(encoding="utf-8-sig") as f:
                    self.assertEqual(
                        [r["操作"] for r in csv.DictReader(f)], ["改名", "改名", "撤销"]
                    )
