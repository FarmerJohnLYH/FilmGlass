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


class PickerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = Film.QApplication.instance() or Film.application()

    def test_mixed_folder(self):
        with TemporaryDirectory(dir=Path.cwd()) as tmp:
            root = Path(tmp).resolve()
            child = root / "子目录"
            child.mkdir()
            for name in ("a.MP4", "b.mkv", "c.MoV", "ignore.txt", "子目录/另一个.mp4"):
                (root / name).touch()
            picker = Film.Picker(root)
            self.assertEqual(len(picker.videos), 3)
            self.assertEqual(picker.tree.topLevelItemCount(), 4)
            self.assertFalse(picker.pick.isEnabled())
            picker.tree.topLevelItem(1).setSelected(True)
            picker.tree.topLevelItem(3).setSelected(True)
            picker.pick.click()
            self.assertEqual(set(picker.paths), {root / "a.MP4", root / "c.MoV"})
            picker = Film.Picker(root)
            picker.enter(picker.tree.topLevelItem(0), 0)
            self.assertEqual(picker.folder, child)
            self.assertEqual(picker.videos, [child / "另一个.mp4"])
            picker.up.click()
            picker.all.click()
            self.assertEqual(
                picker.paths, [root / "a.MP4", root / "b.mkv", root / "c.MoV"]
            )

    def test_all_extensions_and_empty(self):
        with TemporaryDirectory(dir=Path.cwd()) as tmp:
            root = Path(tmp).resolve()
            picker = Film.Picker(root)
            self.assertFalse(picker.all.isEnabled())
            for suffix in Film.types:
                (root / ("test" + suffix.upper())).touch()
            picker.go()
            self.assertEqual(len(picker.videos), len(Film.types))
            self.assertTrue(picker.all.isEnabled())
            picker.path.setText(str(root / "test.MP4"))
            picker.go()
            self.assertEqual(picker.current(), [root / "test.MP4"])

    def test_bad_video(self):
        with (
            TemporaryDirectory(dir=Path.cwd()) as tmp,
            patch.object(Film, "start") as model,
        ):
            p = Path(tmp) / "clip.mp4"
            p.touch()
            with self.assertRaisesRegex(ValueError, "空文件"):
                Film.probe(p)
            p.write_bytes(b"test")
            for data in [b"", b"{}", b'{"error":{"code":-1}}', b'{"format":{}}']:
                with patch.object(Film, "run", return_value=data):
                    with self.assertRaisesRegex(ValueError, "视频"):
                        Film.probe(p)
            model.assert_not_called()

    def test_table_selection_and_long_names(self):
        w = Film.Workbench()
        w.rows = [
            Film.Row(Path("x.mp4"), [], "a.mp4", "片名表"),
            Film.Row(Path("长片名" * 42 + ".mkv"), [], "b.mkv", "待核对"),
        ]
        w.show()
        self.app.processEvents()
        w.draw()
        self.assertGreater(w.table.rowHeight(1), w.table.rowHeight(0))
        w.bulk()
        self.assertTrue(w.rows[0].checked)
        self.assertFalse(w.rows[1].checked)
        w.filter("待核对")
        self.assertEqual(w.table.rowCount(), 1)
        w.clickrow(0, 0)
        self.assertTrue(all(r.checked for r in w.rows))
        w.filter("全部")
        w.bulk()
        self.assertFalse(any(r.checked for r in w.rows))
        w.hide()


class OpeningTest(unittest.TestCase):
    def test_automatic_timing(self):
        import numpy as np
        from title_scan import rank, WIDTH, HEIGHT

        blank = np.zeros((HEIGHT, WIDTH), dtype=np.uint8)
        card = blank.copy()
        card[48:164:5, 167:216:4] = 230
        card[49:165:5, 167:216:4] = 230
        self.assertEqual(rank([blank] * 60), [])
        self.assertEqual(rank([blank, card, blank]), [])
        for n in (19, 104, 202):
            shots = rank([blank] * n + [card] * 12 + [blank] * 10)
            self.assertEqual(len(shots), 1)
            self.assertTrue(all(n / 2 <= t < (n + 12) / 2 for t in shots[0].times))

    def test_repeated_text(self):
        from title_scan import consensus, Reading, clean_title

        first = Reading("わたしの海辺", 92, "jpn_vert", 20)
        second = Reading("わたしの海辺", 96, "jpn_vert", 21)
        bad = Reading("わたしの海辺", 50, "jpn_vert", 23)
        self.assertIsNone(consensus([first, first, bad]))
        chinese = [Reading("我的海岸", 95, "chi_sim", t) for t in (20, 21)]
        self.assertEqual(consensus([first, second] + chinese).chinese, "我的海岸")
        self.assertIsNone(consensus(chinese))
        self.assertEqual(consensus([first, second, chinese[0]]).chinese, "")
        self.assertEqual(clean_title("（我 的 海 岸）"), "我的海岸")
        self.assertEqual(clean_title("海岸字幕组制作"), "")

    def test_idempotent_ocr(self):
        from title_scan import Match

        m = Match("わたしの海辺", "我的海岸", (21.5, 24.3))
        title, note = Film.suggestion(Path("abc-123.mp4"), m, m.chinese)
        self.assertEqual(title, "ABC-123 我的海岸 - わたしの海辺")
        self.assertIn("00:21.50", note)
        self.assertFalse(
            Film.eligible([Film.Row(Path("abc-123.mp4"), [], title, note)])
        )
        self.assertEqual(Film.suggestion(Path(title + ".mp4"), m, m.chinese)[0], "")

    def test_no_ai_on_bilingual_match(self):
        from title_scan import Match

        with (
            patch.object(Film, "catalog", return_value=None),
            patch.object(Film, "ocr_path", return_value=Path("test")),
            patch.object(Film, "probe", return_value=("", 600)),
            patch.object(
                Film,
                "opening",
                return_value=([], Match("わたしの海辺", "我的海岸", (12, 13))),
            ),
            patch.object(Film, "start") as start,
        ):
            Film.stop.clear()
            name, note = Film.analyze(Path("abc-123.mkv"))
            self.assertIn("我的海岸", name)
            self.assertIn("待核对", note)
            start.assert_not_called()

    def test_no_cross_scene_agreement(self):
        import title_scan as ts
        import threading

        class Reader:
            def read(self, im, t):
                return (
                    [ts.Reading("わたしの海辺", 95, "jpn", t)] if t in (5, 21) else []
                )

        shots = [ts.Shot(5, (5, 6, 7), True), ts.Shot(4, (21, 23, 25), True)]
        with patch.object(ts, "full_frame", return_value=1):
            self.assertIsNone(
                ts.recognize(shots, Reader(), None, None, threading.Event())
            )


class IdentifierTest(unittest.TestCase):
    def test_version_and_part(self):
        for edition in ("-U", "-UC", "-C", "-LTX", ""):
            tag = "DEMO-483" + edition
            p = Path(f"【{tag.lower()}】 CD2.mp4")
            name, note = Film.format_suggestion(p, "海边", tag + " CD2 Seaside", "测试")
            self.assertEqual(name, tag + " CD2 海边 - Seaside")
            self.assertEqual(
                Film.record_fields(p, p.with_name(name + p.suffix))[:3],
                ("DEMO-483", "海边", "Seaside"),
            )
            self.assertEqual(
                Film.format_suggestion(
                    p.with_name(name + p.suffix), "海边", "Seaside", note
                )[0],
                "",
            )

    def test_catalog_keeps_u(self):
        with TemporaryDirectory(dir=Path.cwd()) as tmp:
            home = Path(tmp)
            shutil.copyfile(
                Path(__file__).with_name("titles.example.json"), home / "titles.json"
            )
            with patch.object(Film, "home", home):
                self.assertEqual(
                    Film.catalog(home / "DEMO-001-U.mp4")[0],
                    "DEMO-001-U 海边来信 - Letters from the Coast",
                )

    def test_vision_filename_echo(self):
        p = Path("demo-483-u 訓練飛行 - 雲端.mp4")
        with TemporaryDirectory(dir=Path.cwd()) as tmp:
            folder = Path(tmp)
            (folder / "engine").mkdir()
            for f in ("Qwen-test.gguf", "mmproj-test.gguf"):
                (folder / f).touch()
            response = {
                "choices": [
                    {
                        "message": {
                            "content": '{"original":"DEMO-483-U 訓練飛行 - 雲端","zh":"训练飞行 - 云端"}'
                        }
                    }
                ]
            }
            with (
                patch.object(Film, "runtime", return_value=folder),
                patch.object(Film, "home", folder),
                patch.object(Film, "run", return_value=b"sample"),
                patch.object(Film, "start"),
                patch.object(Film, "probe", return_value=("", 50)),
                patch.object(Film, "opening", return_value=([], None)),
                patch.object(Film, "call", return_value=response),
            ):
                Film.stop.clear()
                name, note = Film.analyze(p)
                self.assertEqual(name, "DEMO-483-U 训练飞行 - 云端")
                self.assertIn("待核对", note)

    def test_different_titles(self):
        p = Path("source@demo_483_U.mp4")
        self.assertEqual(
            Film.format_suggestion(p, "海上风景", "DEMO-483 海上风景二", "测试")[0],
            "DEMO-483-U 海上风景 - 海上风景二",
        )
        self.assertEqual(
            Film.format_suggestion(p, "海边", "Seaside - demo-483-u", "测试")[0],
            "DEMO-483-U 海边 - Seaside",
        )
        self.assertFalse(Film.format_suggestion(p, "海边", "DEMO-483-U", "测试")[0])
        self.assertEqual(
            Film.format_suggestion(Path("Movie 2024.mp4"), "冬日", "Winter", "测试")[0],
            "冬日 - Winter",
        )
