"""Each Teach Computing match must point at the KS3 video with the same year, unit and lesson number."""
import json
import pathlib
import unittest

DATA = pathlib.Path(__file__).parent.parent / "data"


class Matches(unittest.TestCase):
    def test_matches(self):
        videos = {v["id"]: v for v in json.loads((DATA / "catalogue.json").read_text("utf-8"))["videos"]}
        units = json.loads((DATA / "teach_computing.json").read_text("utf-8"))["units"]
        lessons = [(u, x) for u in units for x in u["lessons"]]
        self.assertEqual(len(lessons), len({x["video"] for _, x in lessons}))
        self.assertEqual(len(lessons), len({x["url"] for _, x in lessons}))
        for u, x in lessons:
            with self.subTest(x["title"]):
                self.assertTrue(x["url"].startswith(u["url"] + "/"))
                if v := videos.get(x["video"]):  # a removed video simply drops off the site
                    self.assertEqual((v["year_group"], v["topic"], v["lesson_number"]), (u["year"], u["unit"], x["number"]))


if __name__ == "__main__":
    unittest.main()
