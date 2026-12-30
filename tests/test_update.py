"""Tests for the automatic update, with made-up feeds in a temporary copy. Run: python3 -m unittest tests.test_update"""
import contextlib
import io
import json
import pathlib
import shutil
import sys
import tempfile
import unittest
from xml.sax.saxutils import escape

HERE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "tools"))
import import_catalogue  # noqa: E402
import update_from_youtube as up  # noqa: E402


def feed(entries, channel=up.CHANNEL):
    body = "".join(f"<entry><yt:videoId>{i}</yt:videoId><yt:channelId>{channel}</yt:channelId><title>{escape(t)}</title>"
                   f"<published>2027-01-05T09:00:00+00:00</published><media:group><media:description>{escape(d)}</media:description>"
                   "</media:group></entry>" for i, t, d in entries)
    return ('<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015" '
            f'xmlns:media="http://search.yahoo.com/mrss/">{body}</feed>')


KNOWN = ("rmZkr0S8Pi8", "The fetch-execute cycle | OCR GCSE Computer Science J277 1.1.1", "")


class Update(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        shutil.copytree(HERE / "data", self.dir / "data")
        (self.dir / "data/held.json").unlink(missing_ok=True)
        import_catalogue.ROOT = up.ROOT = self.dir
        self.real_status = up.status

    def tearDown(self):
        up.status = self.real_status
        shutil.rmtree(self.dir)

    def run_update(self, longs, shorts=(), args=(), channel=up.CHANNEL):
        (self.dir / f"{up.LONG}.xml").write_text(feed([KNOWN, *longs], channel), "utf-8")
        (self.dir / f"{up.SHORT}.xml").write_text(feed([("hyvCrpxdn3A", "Known", ""), *shorts]), "utf-8")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            up.main(["--from", str(self.dir), *args])
        return out.getvalue()

    def videos(self):
        return {v["id"]: v for v in json.loads((self.dir / "data/catalogue.json").read_text("utf-8"))["videos"]}

    def held(self):
        return json.loads((self.dir / "data/held.json").read_text("utf-8"))

    def test_clear_titles_are_placed(self):
        self.run_update([
            ("NEWNEWNEW01", "Cache & <registers> | OCR GCSE Computer Science J277 1.1.2",
             "Why cache helps.\n\nKey words: cache, OCR J277 1.1.2\n0:00 Intro\n1:05 Summary"),
            ("NEWNEWNEW02", "Loops again | Year 7 Scratch",
             "More loops.\n\n- count-controlled loops\nQuiz https://dashboard.blooket.com/set/abc and https://evil.example/x")],
            [("NEWSHORT001", "Cache fast #gcse", "Full video: https://youtu.be/NEWNEWNEW01")])
        a, b = self.videos()["NEWNEWNEW01"], self.videos()["NEWNEWNEW02"]
        self.assertEqual((a["course"], a["topic"], a["spec_refs"], a["key_words"]),
                         ("gcse-paper-1", "1.1 Systems architecture", ["1.1.2"], ["cache"]))
        self.assertEqual(a["related_short_ids"], ["NEWSHORT001"])
        self.assertEqual(a["learning_objectives"], [])
        self.assertEqual((b["course"], b["topic"], b["learning_objectives"]),
                         ("year-7", "Programming in Scratch", ["Count-controlled loops"]))
        self.assertEqual([r["url"] for r in b["resources"]], ["https://dashboard.blooket.com/set/abc"])

    def test_own_files_are_linked(self):
        base = "https://mrp-cs.github.io/"
        self.run_update([("NEWNEWNEW01", "Cache | OCR GCSE Computer Science J277 1.1.2",
                          f"Files: {base}complete-revision/. Sheet {base}teachers/new/a.pdf site {base} and {base}teachers/ "
                          f"{base}python-with-mr-p/ep01/x.zip https://evil.example/complete-revision/")])
        self.assertEqual([(r["type"], r["url"]) for r in self.videos()["NEWNEWNEW01"]["resources"]],
                         [("files", base + "complete-revision/"), ("files", base + "teachers/new/a.pdf")])

    def test_unclear_titles_are_held(self):
        titles = ["Channel news", "Quantum | OCR GCSE Computer Science J277 9.9.9", "Knitting | Year 8 Textiles",
                  "Bonus | GCSE Python #19", "Extra | OCR GCSE Computer Science J277 1.1.9"]
        self.run_update([(f"HELDHELD{n:03d}", t, "") for n, t in enumerate(titles)])
        self.assertEqual({h["title"] for h in self.held().values()}, set(titles))
        self.assertFalse(any(i.startswith("HELD") for i in self.videos()))

    def test_running_twice_changes_nothing(self):
        new = [("NEWNEWNEW01", "Cache | OCR GCSE Computer Science J277 1.1.2", "x")]
        self.run_update(new)
        before = (self.dir / "data/catalogue.json").read_bytes()
        self.run_update(new)
        self.assertEqual(before, (self.dir / "data/catalogue.json").read_bytes())

    def test_faulty_feeds_change_nothing(self):
        before = (self.dir / "data/catalogue.json").read_bytes()
        with self.assertRaises(SystemExit):
            self.run_update([("NEWNEWNEW01", "Cache | OCR GCSE Computer Science J277 1.1.2", "")], channel="UCsomeoneelse")
        (self.dir / f"{up.LONG}.xml").write_text(feed([]), "utf-8")
        with self.assertRaises(SystemExit):
            up.main(["--from", str(self.dir)])
        self.assertEqual(before, (self.dir / "data/catalogue.json").read_bytes())

    def test_removed_and_retitled(self):
        titles = {i: v["title"] for i, v in self.videos().items()}
        up.status = lambda i: (i, None if i == "KPBT-lmo6xA" else "RAM vs ROM | X" if i == "rmZkr0S8Pi8" else titles[i])
        self.run_update([], args=["--full"])
        self.assertTrue(self.videos()["KPBT-lmo6xA"]["hidden"])
        self.assertEqual(self.videos()["rmZkr0S8Pi8"]["short_title"], "RAM vs ROM")
        up.status = lambda i: (i, titles[i])
        self.run_update([], args=["--full"])
        self.assertNotIn("hidden", self.videos()["KPBT-lmo6xA"])

    def test_mass_removal_changes_nothing(self):
        before = (self.dir / "data/catalogue.json").read_bytes()
        up.status = lambda i: (i, None)
        with self.assertRaises(SystemExit):
            self.run_update([], args=["--full"])
        self.assertEqual(before, (self.dir / "data/catalogue.json").read_bytes())


class Thumbnails(unittest.TestCase):
    """A design shown here early stays until YouTube has a different picture from the one it replaced."""

    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        import_catalogue.ROOT = up.ROOT = self.dir
        self.out = self.dir / "static/thumbs/VID.webp"
        self.out.parent.mkdir(parents=True)
        import_catalogue.early("VID").parent.mkdir(parents=True)
        self.real = import_catalogue.urllib.request.urlopen

    def tearDown(self):
        import_catalogue.urllib.request.urlopen = self.real
        shutil.rmtree(self.dir)

    def picture(self, colour, kind="WEBP", size=(640, 360)):
        from PIL import Image
        f = io.BytesIO()
        Image.new("RGB", size, colour).save(f, kind)
        return f.getvalue()

    def youtube_has(self, colour):
        raw = self.picture(colour, "JPEG", (1280, 720))
        import_catalogue.urllib.request.urlopen = lambda *a, **k: io.BytesIO(raw)

    def test_early_design(self):
        self.out.write_bytes(self.picture("purple"))
        import_catalogue.early("VID").write_bytes(self.picture("grey"))
        self.youtube_has("grey")
        self.assertFalse(up.refresh_thumbnail("VID"))
        self.assertEqual(self.out.read_bytes(), self.picture("purple"))
        self.youtube_has("orange")
        self.assertTrue(up.refresh_thumbnail("VID"))
        self.assertFalse(import_catalogue.early("VID").exists())
        self.assertTrue(import_catalogue.same_picture(self.out.read_bytes(), self.picture("orange")))

    def test_ordinary_thumbnail(self):
        self.out.write_bytes(self.picture("grey"))
        self.youtube_has("grey")
        self.assertFalse(up.refresh_thumbnail("VID"))
        self.youtube_has("orange")
        self.assertTrue(up.refresh_thumbnail("VID"))


if __name__ == "__main__":
    unittest.main()
