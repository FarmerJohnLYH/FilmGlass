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

    def test_review_filter(self):
        rows = [
            Film.Row(Path("A.mp4"), [], "One.mp4", "目录"),
            Film.Row(Path("B.mp4"), [], "Two.mp4", "推测，待核对"),
            Film.Row(Path("C.mp4"), [], "", "已整理"),
            Film.Row(Path("D.mp4"), [], "", "已整理 · 待核对"),
        ]
        self.assertEqual(Film.eligible(rows), rows[:1])
        self.assertEqual(
            [r.state for r in rows], ["可改名", "待核对", "已整理", "待核对"]
        )

    def test_external_metadata_and_undo(self):
        with TemporaryDirectory(dir=Path.cwd()) as tmp:
            folder = Path(tmp)
            with patch.multiple(
                Film, home=folder, report=folder / "log.csv", log=folder / "undo.jsonl"
            ):
                src = folder / "site@DEMO-801-C.mp4"
                dst = folder / "DEMO-801-C 海岸 - Coast.mp4"
                src.touch()
                ident = Film.identity(src)
                Film.move(
                    src, dst, ident, metadata=("DEMO-801", "海岸", "Coast", "source")
                )
                Film.move(dst, src, ident, True)
                with Film.report.open(encoding="utf-8-sig") as f:
                    rows = list(csv.reader(f))
                self.assertEqual(rows[1][3:6], ["DEMO-801", "海岸", "Coast"])
                self.assertEqual(rows[1][11], "source")
                self.assertEqual(rows[2][3:6], rows[1][3:6])
                self.assertEqual(
                    Film.record_fields(src, folder / "DEMO-S94 附片 - 预告.mp4")[:3],
                    ("DEMO-S94", "预告", "不适用（附片）"),
                )
                self.assertEqual(
                    Film.record_fields(
                        src, folder / "海边来信 - Letters from the Coast.mp4"
                    )[1:3],
                    ("海边来信", "Letters from the Coast"),
                )
