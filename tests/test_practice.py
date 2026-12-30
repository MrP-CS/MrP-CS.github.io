"""Work out the practice answers that can be computed, and compare them with data/practice.json."""
import json
import pathlib
import re
import unittest
from itertools import product

ROOT = pathlib.Path(__file__).resolve().parent.parent
P = json.loads((ROOT / "data/practice.json").read_text("utf-8"))
VIDEOS = {v["id"]: v for v in json.loads((ROOT / "data/catalogue.json").read_text("utf-8"))["videos"]}


def find(topic, words):
    hits = [x for x in P[topic]["questions"] if words in x["q"]]
    assert len(hits) == 1, (topic, words, len(hits))
    return hits[0]


def said(x):
    return " ".join(x["answer"] + [x.get("note", "")])


def to_python(code):
    """Just enough of OCR's Exam Reference Language to run the published answers."""
    out, depth = [], 0
    for line in code.split("\n"):
        s = line.strip()
        if re.match(r"(endwhile|endif|next|endfunction)\b", s):
            depth -= 1
            continue
        if s == "else":
            depth -= 1
        s = re.sub(r"^const ", "", s).replace("//", "#").replace("DIV", "//").replace("MOD", "%")
        s = re.sub(r"\bAND\b", "and", s)
        s = re.sub(r"\bOR\b", "or", s)
        s = re.sub(r"\bNOT\b", "not", s)
        s = re.sub(r"^for (\w+) = (\d+) to (\d+)$", lambda m: f"for {m[1]} in range({m[2]}, {int(m[3]) + 1}):", s)
        s = re.sub(r"^function (.+)$", r"def \1:", s)
        s = re.sub(r"^while (.+)$", r"while \1:", s)
        s = re.sub(r"^if (.+) then$", r"if \1:", s).replace("elseif", "elif")
        s = "else:" if s == "else" else s
        out.append("    " * depth + s)
        if s.endswith(":"):
            depth += 1
    return "\n".join(out)


def run(code, inputs=(), **names):
    shown, feed = [], iter(inputs)
    scope = {"print": shown.append, "input": lambda *_: next(feed), **names}
    exec(to_python(code), scope)
    return shown, scope


class Practice(unittest.TestCase):
    def test_every_topic_and_video(self):
        topics = {v["topic"][:3] for v in VIDEOS.values() if v.get("spec_refs") and v["course"].startswith("gcse-paper")}
        self.assertEqual(set(P), topics)
        for ref, t in P.items():
            self.assertTrue(4 <= len(t["facts"]) <= 6 and len(t["questions"]) >= 6, ref)
            for x in t["questions"]:
                self.assertTrue(x["answer"] and 1 <= x["marks"] <= 8, x["q"])
                if "video" not in x:  # a question that spans several videos
                    continue
                v = VIDEOS[x["video"]]
                self.assertEqual((v["topic"][:3], v["kind"]), (ref, "lesson"), x["q"])

    def test_number_answers(self):
        self.assertIn(f"{int(3.2 * 1000):,} MB", said(find("1.2", "3.2 GB")))
        n = int("11010110", 2)
        self.assertIn(f"= {n}.", said(find("1.2", "1101 0110")))
        self.assertIn(f"{n:X}", said(find("1.2", "1101 0110")))
        a, b = int("01101101", 2), int("01010110", 2)
        self.assertEqual(f"{a + b:08b}", find("1.2", "0110 1101")["answer"][0].replace(" ", ""))
        self.assertIn(f"{a} + {b} = {a + b}", said(find("1.2", "0110 1101")))
        total = int("10010000", 2) + int("10000001", 2)
        self.assertGreater(total, 255)
        self.assertIn(f"{total:b}", said(find("1.2", "1001 0000")).replace(" ", ""))
        shifted = int("00001101", 2) << 3
        self.assertIn(f"{shifted:08b}", said(find("1.2", "left shift")).replace(" ", ""))
        self.assertIn(f"13 becomes {shifted}", said(find("1.2", "left shift")))
        self.assertIn(f"{400 * 250 * 4 / 8 / 1000:.0f} KB", said(find("1.2", "400 pixels")))
        self.assertIn(f"{10 ** 4:,}", said(find("1.4", "4-digit PIN")))
        self.assertIn(f"is {47 // 6}:", said(find("2.2", "47 eggs")))
        self.assertIn(f"is {47 % 6}:", said(find("2.2", "47 eggs")))

    def test_strings(self):
        w, x = "SUNFLOWER", said(find("2.2", "SUNFLOWER"))
        for s in (f"length is {len(w)}", f'left(3) is "{w[:3]}"', f'substring(3, 4) is "{w[3:7]}"'):
            self.assertIn(s, x)

    def test_code_answers(self):
        x = find("2.1", "trace table")
        self.assertEqual(run(x["code"])[0], [4])
        n, c, trace = 20, 0, [["20", "0", ""]]
        while n > 1:
            n, c = n // 2, c + 1
            trace.append([str(n), str(c), ""])
        self.assertEqual(x["answer_table"][1:], trace + [["", "", str(c)]])
        x = find("2.2", "between 1 and 10")
        self.assertEqual(run(x["answer_code"], ["0", "11", "-3", "10"])[0], ["Accepted"])
        self.assertEqual(run(x["answer_code"], ["1"])[0], ["Accepted"])
        self.assertEqual(run(find("2.2", "array temps")["answer_code"], temps=[12, 15, 9, 18, 11])[0], [3])
        cost = run(find("2.2", "Cinema")["answer_code"])[1]["cost"]
        self.assertEqual((cost(9), cost(10), cost(11)), (72, 75, 83))

        class File:
            lines = ["Ann", "Bo"]
            def endOfFile(self): return not self.lines
            def readLine(self): return self.lines.pop(0)
            def close(self): self.closed = True
        f = File()
        self.assertEqual(run(find("2.2", "members.txt")["answer_code"], open=lambda _: f)[0], ["Ann", "Bo"])
        self.assertTrue(f.closed)
        line = find("2.3", "museum")["answer_code"] + "\n   print(age)\nendif"
        self.assertEqual([a for a in range(100) if run(line, age=a)[0]], [*range(5), *range(65, 100)])
        self.assertAlmostEqual(run(find("2.3", "hard to understand")["answer_code"], price=50)[1]["vat"], 10)

    def test_sql(self):
        import sqlite3
        db = sqlite3.connect(":memory:")
        db.execute("create table Plants (Name, Type, Height, Price)")
        db.executemany("insert into Plants values (?,?,?,?)", [("Box", "Shrub", 40, 4.5), ("Yew", "Shrub", 90, 5), ("Fern", "Fern", 20, 3)])
        self.assertEqual(db.execute(find("2.2", "Plants")["answer_code"]).fetchall(), [("Box", 4.5)])

    def test_searching_and_sorting(self):
        self.assertIn("The middle item is 21", said(find("2.1", "binary search finds 35")))
        self.assertEqual([4, 9, 13, 21, 28, 35, 42][3], 21)
        xs = [7, 3, 9, 2, 5]
        for i in range(len(xs) - 1):
            if xs[i] > xs[i + 1]:
                xs[i], xs[i + 1] = xs[i + 1], xs[i]
        self.assertEqual(find("2.1", "one pass of a bubble")["answer"][0], ", ".join(map(str, xs)))
        ys = [6, 2, 8, 1]
        for i in range(1, 4):
            ys = sorted(ys[:i + 1]) + ys[i + 1:]
            self.assertIn(": " + ", ".join(map(str, ys)), find("2.1", "insertion sort")["answer"][i - 1])
        self.assertIn(", ".join(map(str, sorted([2, 9, 11, 4, 5, 12]))), said(find("2.1", "merge sort")))

    def test_logic(self):
        for words, f in (("NOT (A OR B)", lambda a, b: not (a or b)), ("(NOT A) OR B", lambda a, b: (not a) or b)):
            rows = [[str(a), str(b), str(int(f(a, b)))] for a, b in product((0, 1), repeat=2)]
            self.assertEqual(find("2.4", "Q = " + words)["answer_table"][1:], rows)
        self.assertIn(f"Q = {int((1 and 0) or (not 1))}", said(find("2.4", "(A AND B) OR (NOT C)")))
        self.assertIn(f"{2 ** 3} rows", said(find("2.4", "how many rows")))


if __name__ == "__main__":
    unittest.main()
