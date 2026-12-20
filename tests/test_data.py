from dataclasses import replace
import json
from pathlib import Path
import sqlite3
from unittest.mock import patch

from lipvision.history import History
from lipvision.registry import local_file
from lipvision.settings import Settings, atomic_text, load
from lipvision.subtitles import Cue, export, parse_time, read_snapshot, render, timestamp
from scripts.benchmark import distance, errors
from support import LocalTest


class SubtitleTests(LocalTest):
    def setUp(self):
        super().setUp()
        self.raw = Cue.predicted(500, 3290, "Dòng thử định dạng", "unit-test", "vi", -0.8)
        self.corrected = self.raw.edit(400, 3300, "Nội dung đã chỉnh\nsửa thủ công")

    def test_origin_preserved_after_multiple_edits(self):
        changed = self.corrected.edit(100, 200, "Sửa lần hai")
        self.assertTrue(changed.edited)
        self.assertEqual(changed.original, self.raw.text)
        self.assertEqual(changed.original_start_ms, self.raw.start_ms)
        self.assertEqual(changed.restore(), self.raw)
        self.assertFalse(changed.restore().edited)

    def test_short_alternatives_are_data_only_and_survive_edits(self):
        item = Cue.predicted(2, 505, "A", "unit-test", "en", -1.3, "ctc_sequence_logp", ("B", "C"))
        revised = item.edit(50, 600, "B")
        path = self.tmp / "short.json"
        export(path, [revised])
        self.assertEqual(read_snapshot(path)[0].restore(), item)
        self.assertEqual(render([revised], "txt"), "B\n")
        db = History(self.tmp)
        self.assertEqual(db.load(db.save("short", [revised])), [revised])
        with self.assertRaises(ValueError):
            Cue(0, 500, "A", alternatives=["B"])
        for bad in ("B", ["A"], ["", "B"], [None], ["B", "B"], ["B", "C", "D"]):
            with self.assertRaises(ValueError):
                replace(item, alternatives=bad)
        prior = json.loads(render([self.raw], "json"))
        prior["cues"][0].pop("alternatives")
        path.write_text(json.dumps(prior), encoding="utf-8")
        self.assertEqual(read_snapshot(path), [self.raw])

    def test_manual_source(self):
        hand = Cue(0, 1000, "  Văn bản   \n\n  nhập tay  ")
        self.assertEqual(hand.text, "Văn bản\nnhập tay")
        self.assertEqual(hand.source, "Nhập tay")
        self.assertIsNone(hand.score)
        self.assertIsNone(hand.original)
        self.assertIs(hand.restore(), hand)
        with self.assertRaises(ValueError):
            replace(hand, score=0.99)

    def test_time_roundtrip(self):
        for ms in (0, 7, 999, 1000, 90_000, 3_661_005, 86_400_000, 2_147_483_647):
            self.assertEqual(parse_time(timestamp(ms)), ms)
            self.assertEqual(parse_time(timestamp(ms, ",")), ms)
        self.assertEqual(parse_time("2:05.7"), 125700)
        for wrong in ("-1", "99:69", "1:1:0", "00:00.8888", "x:y", "999:12:00"):
            with self.assertRaises(ValueError):
                parse_time(wrong)

    def test_subtitle_invalid_values(self):
        for start, end, value in ((0, 0, "x"), (-1, 1, "x"), (2, 1, "x"), (0, 1, "   "),
                                  (0, 10, "\0"), (True, 2, "x"), (0.1, 2, "x")):
            with self.assertRaises(ValueError):
                Cue(start, end, value)
        with self.assertRaises(ValueError):
            replace(self.raw, score=float("nan"))

    def test_formats(self):
        for fmt in ("srt", "vtt", "json", "txt"):
            path = self.tmp / f"phụ đề.{fmt}"
            export(path, [self.corrected])
            text = path.read_text("utf-8")
            if fmt == "srt":
                self.assertTrue(text.startswith("1\n00:00:00,400 --> 00:00:03,300\n"))
            if fmt == "vtt":
                self.assertTrue(text.startswith("WEBVTT\n\n00:00:00.400 --> 00:00:03.300\n"))
            if fmt == "json":
                record = json.loads(text)["cues"][0]
                self.assertTrue(record["edited"])
                self.assertEqual(record["original"], self.raw.text)
                self.assertEqual(record["text"], self.corrected.text)
                self.assertEqual(record["score_kind"], "ctc_mean_logp_emitted")
            if fmt == "txt":
                self.assertEqual(text, self.corrected.text + "\n")
        self.assertFalse(list(self.tmp.glob(".lv-*")))

    def test_subtitle_sort_and_escape(self):
        value = render([self.raw, Cue(0, 300, "<b>A & B</b> -->")], "vtt")
        self.assertIn("&lt;b&gt;A &amp; B&lt;/b&gt; --&gt;", value)
        self.assertLess(value.index("00:00:00.000"), value.index("00:00:00.500"))

    def test_no_write_unsupported(self):
        path = self.tmp / "test.py"
        with self.assertRaises(ValueError):
            export(path, [self.raw])
        self.assertFalse(path.exists())
        with self.assertRaises(ValueError):
            export(self.tmp / "empty.json", [])

    def test_restore_json_recomputes_origin_and_validates(self):
        path = self.tmp / "saved.json"
        manual = Cue(1, 280, "Nhập tay")
        export(path, [self.corrected, manual])
        self.assertEqual(read_snapshot(path), [manual, self.corrected])
        data = json.loads(path.read_text("utf-8"))
        data["cues"][1]["edited"] = False
        data["cues"][1]["source"] = "unknown"
        path.write_text(json.dumps(data))
        self.assertTrue(read_snapshot(path)[1].edited)
        data["cues"][0]["command"] = "never"
        for bad in [data, [], {"format": "lipvision/2", "cues": []},
                    {"format": "lipvision/1", "cues": [None]}]:
            path.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                read_snapshot(path)

    def test_atomic_failure(self):
        path = self.tmp / "target.txt"
        path.write_text("before")
        with patch.object(Path, "replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                atomic_text(path, "after")
        self.assertEqual(path.read_text(), "before")
        self.assertEqual(list(self.tmp.iterdir()), [path])

    def test_unreadable_snapshots_cannot_replace_valid_exports(self):
        path = self.tmp / "draft.json"
        export(path, [self.corrected])
        with patch("lipvision.subtitles.MAX_CUES", 1):
            with self.assertRaises(ValueError):
                export(path, [self.corrected, self.raw])
        with patch("lipvision.subtitles.MAX_SNAPSHOT_BYTES", 32):
            with self.assertRaises(ValueError):
                export(path, [self.raw])
        self.assertEqual(read_snapshot(path), [self.corrected])

    def test_model_metadata_validation(self):
        for wrong in ({"score": 10**500}, {"score_kind": []}, {"score_kind": None},
                      {"model": "bad\0name"}, {"language": "\ud800"}, {"model": "\n"}):
            with self.assertRaises(ValueError):
                replace(self.raw, **wrong)
        raw = Cue.predicted(0, 1, "  Text \n\n value ", "test", "en", None)
        self.assertFalse(raw.edited)
        self.assertEqual(raw.original, raw.text)

    def test_db_does_not_materialize_before_save(self):
        history = History(self.tmp / "data")
        self.assertEqual(history.entries(), [])
        history.clear()
        self.assertFalse(history.path.exists())
        with self.assertRaises(ValueError):
            history.save("Empty", [])

    def test_db_save_load_erase(self):
        db = History(self.tmp)
        one = db.save("Phiên thử '); DROP TABLE sessions;--", [self.corrected])
        two = db.save("123", [self.raw])
        self.assertEqual([r.id for r in db.entries()], [two, one])
        self.assertEqual(db.load(one), [self.corrected])
        self.assertEqual(db.load(one)[0].restore(), self.raw)
        db.delete(one)
        self.assertEqual([r.id for r in db.entries()], [two])
        db.clear()
        self.assertFalse(db.entries())
        with self.assertRaises(ValueError):
            db.load(two)

    def test_corrupt_session(self):
        db = History(self.tmp)
        key = db.save("Thử", [self.raw])
        with sqlite3.connect(db.path) as conn:
            conn.execute("UPDATE sessions SET content=?", ("[0]",))
        conn.close()
        with self.assertRaises(ValueError):
            db.load(key)

    def test_corrupt_metadata_and_inconsistent_record_counts(self):
        db = History(self.tmp)
        key = db.save("Phiên", [self.raw])
        with sqlite3.connect(db.path) as conn:
            conn.execute("UPDATE sessions SET count=7")
        conn.close()
        with self.assertRaises(ValueError):
            db.load(key)
        with sqlite3.connect(db.path) as conn:
            conn.execute("UPDATE sessions SET created=?", (b"bad",))
        conn.close()
        with self.assertRaises(ValueError):
            db.entries()
        with self.assertRaises(ValueError):
            db.save("bad\0entry", [self.raw])


class ConfigurationTests(LocalTest):
    def test_settings_roundtrip(self):
        path = self.tmp / "config.json"
        new = Settings(theme="light", camera=4, resolution="640×480", language="vi",
                       folder=str(self.tmp / "ví dụ"), chart=False, decoder="beam", short_phrases=False)
        new.save(path)
        self.assertEqual(load(path), (new, ""))
        self.assertEqual(new.size, (640, 480))
        path.write_text('{"model":"motion","language":"vi"}', encoding="utf-8")
        old, error = load(path)
        self.assertFalse(error)
        self.assertTrue(old.short_phrases)
        self.assertEqual(old.model, "motion")

    def test_corrupt_and_invalid_settings(self):
        path = self.tmp / "config.json"
        self.assertEqual(load(path), (Settings(), ""))
        for bad in ('"', '[]', '{"camera":-1}', '{"chart":"y"}', '{"quality":[]}',
                    '{"fps":120}', '{"model":"../fail"}', '{"folder":"relative"}',
                    '{"backend":"CUDA"}', '{"decoder":"other"}', '{"short_phrases":1}', 'x' * 32769):
            path.write_text(bad, encoding="utf-8")
            settings, error = load(path)
            self.assertEqual(settings, Settings())
            self.assertTrue(error)

    def test_only_local_files(self):
        for value in (r"\\server\share\clip.mp4", "http://invalid.host/x.mp4",
                      "rtsp://camera.invalid/", "file:///C:/camera.mkv", "c:relative.mp4",
                      "test.txt:subfile", "NUL", "AUX.txt", "\0", ""):
            with self.assertRaises(ValueError):
                local_file(value, must_exist=False)
        with self.assertRaises(FileNotFoundError):
            local_file(self.tmp / "missing.mp4")

    def test_error_rate_metrics(self):
        self.assertEqual(distance("abc", "ac"), 1)
        self.assertEqual(errors("Đúng rồi!", "đúng RỒI")["wer"], 0)
        self.assertAlmostEqual(errors("a b c", "a x c")["wer"], 1 / 3)
        self.assertEqual(errors("a", "")["cer"], 1)
        with self.assertRaises(ValueError):
            errors("...", "x")
