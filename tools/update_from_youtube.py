#!/usr/bin/env python3
"""Bring newly published videos into data/catalogue.json, from YouTube's public feeds.

    python3 tools/update_from_youtube.py             new videos and Shorts only
    python3 tools/update_from_youtube.py --full      also retitled and removed videos
    python3 tools/update_from_youtube.py --thumbs    also changed thumbnails
    python3 tools/update_from_youtube.py --from DIR  read saved feeds from DIR (for tests)

No key or account is needed. A video is added only when its title says exactly where it
belongs. Anything else goes into data/held.json for a person to place. A held video that
doesn't belong on the site can be given "ignore": true there.
"""
import concurrent.futures
import io
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import import_catalogue

ROOT = import_catalogue.ROOT
CHANNEL = "UCjn7G985Gz5Zer-P7McCRtg"
FEED = "https://www.youtube.com/feeds/videos.xml?playlist_id="
LONG, SHORT = "UULF" + CHANNEL[2:], "UUSH" + CHANNEL[2:]
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015", "m": "http://search.yahoo.com/mrss/"}
UNIT_NAMES = {"Scratch": "Programming in Scratch"}
MAX_REMOVED = 5  # more than this at once looks like a fault, so nothing is changed


def get(url, tries=3):
    for n in range(tries):
        try:
            return urllib.request.urlopen(url, timeout=30).read()
        except urllib.error.HTTPError as err:
            if err.code < 500 and err.code not in (404, 429) or n == tries - 1:
                raise
        except (urllib.error.URLError, TimeoutError):
            if n == tries - 1:
                raise
        time.sleep(5 * (n + 1))


def read_feed(name, folder):
    raw = (pathlib.Path(folder) / f"{name}.xml").read_bytes() if folder else get(FEED + name)
    out = []
    for x in ET.fromstring(raw).findall("a:entry", NS):
        if x.findtext("yt:channelId", None, NS) != CHANNEL:
            sys.exit("The feed holds a video from another channel. Nothing was changed.")
        out.append({"id": x.findtext("yt:videoId", None, NS), "title": x.findtext("a:title", None, NS).strip(),
                    "published_at": x.findtext("a:published", None, NS),
                    "text": x.findtext("m:group/m:description", "", NS) or ""})
    if not out:
        sys.exit("The feed is empty. Nothing was changed.")
    return out


def short_title(title):
    return re.sub(r" #\w+", "", title).split(" | ")[0].strip()


def place(title, site):
    """Return the fields that say where a video belongs, or a reason for holding it."""
    if m := re.search(r"J277 (\d\.\d(?:\.\d)?)$", title):
        ref, paper = m[1], f"gcse-paper-{m[1][0]}"
        topic = next((t for t in site["gcse_topics"] if t.startswith(ref[:3] + " ")), None)
        if not topic:
            return f"No topic {ref[:3]} on the site"
        if title.startswith("What you will learn"):
            return {"kind": "topic_intro", "course": paper, "topic": topic, "spec_refs": [ref[:3]]}
        if ref not in site["spec_points"]:
            return f"{ref} is not a J277 specification point"
        return {"kind": "lesson", "course": paper, "topic": topic, "spec_refs": [ref], "papers": [int(ref[0])]}
    if m := re.search(r"\| Year ([789]) ([^|]+)$", title):
        course, topic = f"year-{m[1]}", UNIT_NAMES.get(m[2].strip(), m[2].strip())
        if topic not in site["units"][course]:
            return f"Year {m[1]} has no unit called {topic}"
        return {"kind": "topic_intro" if title.startswith("Start here") else "lesson", "course": course,
                "topic": topic, "year_group": int(m[1])}
    if m := re.search(r"\| GCSE Python #(\d+)$", title):
        n = int(m[1])
        if n > site["python_episodes_planned"]:
            return f"The course files stop at episode {site['python_episodes_planned']}"
        return {"kind": "lesson", "course": "gcse-python", "topic": "Python programming", "lesson_number": n,
                "sequence": n + 1, "papers": [2]}
    if re.search(r"Paper [12]: Complete Revision", title):
        paper = int(re.search(r"Paper ([12]): Complete Revision", title)[1])
        return {"kind": "revision", "course": f"gcse-paper-{paper}", "topic": "Whole-paper revision", "papers": [paper]}
    if "| OCR J277 Exam Technique Masterclass" in title:
        return {"kind": "lesson", "course": "exam-technique", "topic": "Exam technique"}
    if m := re.match(r"Your guide to (?:Year ([789])|Paper ([12]))\b", title):
        return {"kind": "course_guide", "course": f"year-{m[1]}" if m[1] else f"gcse-paper-{m[2]}"}
    if title.startswith("Welcome to Mr P Computer Science |"):
        return {"kind": "channel_trailer", "course": "channel"}
    return "The title doesn’t say which course and topic it belongs to"


OWN_PAGES = {"", "ks3", "gcse", "python", "exam-technique", "revision", "teachers", "videos", "watch", "about", "privacy",
             "python-with-mr-p"}  # Python episodes list their course files already


def own_files(url):
    """Is this a download, or a page of downloads, that Mr P hosts outside this site's own pages?"""
    u = urllib.parse.urlsplit(url)
    if u.netloc != "mrp-cs.github.io":
        return False
    first = u.path.strip("/").split("/")[0]
    return first not in OWN_PAGES or first != "python-with-mr-p" and u.path.lower().endswith((".pdf", ".zip", ".docx", ".pptx"))


def details(text, where):
    """Facts Mr P published in the description."""
    def bullets(part, mark):
        return [b[:1].upper() + b[1:] for b in re.findall(rf"^{re.escape(mark)} (.+)$", part, re.M)]
    words = re.search(r"^Key words: (.+)$", text, re.M)
    resources = []
    for url in dict.fromkeys(re.findall(r"https://[^\s)]+", text)):
        url = url.rstrip(".,;:")
        host = urllib.parse.urlsplit(url).netloc
        if host == "dashboard.blooket.com":
            resources.append({"type": "quiz", "label": "Homework quiz (Blooket)", "url": url})
        elif host == "www.ocr.org.uk":
            resources.append({"type": "source", "label": "OCR source document", "url": url})
        elif own_files(url):
            resources.append({"type": "files", "label": "Files for this video", "url": url})
    if where["course"] == "gcse-python":
        goals = bullets(text.split("YOU WILL LEARN TO")[-1].split("THE PROGRAM")[0], "•")
    elif where["course"].startswith("year-") or where["kind"] in ("topic_intro", "course_guide"):
        goals = bullets(text, "-")
    else:
        goals = []
    out = {"summary": text.split("\n\n")[0].strip() or None, "learning_objectives": goals, "resources": resources,
           "key_words": [w.strip() for w in words[1].split(",") if not w.strip().startswith("OCR J277")] if words else [],
           "chapters": [{"start": a, "title": b} for a, b in re.findall(r"^(\d+:\d\d(?::\d\d)?) (.+)$", text, re.M)]}
    if where["course"] == "gcse-python":
        about = re.search(r"\(J277\):(.*?)It is one part", text, re.S)
        out["spec_refs"] = sorted(set(re.findall(r"\b(\d\.\d\.\d)\b", about[1] if about else "")))
    return out


def new_row(entry, where, videos):
    same = [v for v in videos if v["course"] == where["course"] and v["format"] == "video"]
    row = {k: None for k in import_catalogue.VIDEO}
    row.update(id=entry["id"], title=entry["title"], short_title=short_title(entry["title"]), format="video",
               papers=[], spec_refs=[], playlist_ids=[], related_short_ids=[], published_at=entry["published_at"],
               sequence=max((v["sequence"] or 0 for v in same), default=0) + 1, found_in="feed")
    row.update(details(entry["text"], where))
    row.update(where)
    if where["kind"] == "lesson" and not row["lesson_number"]:
        row["lesson_number"] = 1 + max((v["lesson_number"] or 0 for v in same if v["topic"] == where["topic"]), default=0)
    return row


def status(vid):
    """YouTube's public title for a video, or None if it is no longer public."""
    q = urllib.parse.urlencode({"format": "json", "url": f"https://www.youtube.com/watch?v={vid}"})
    try:
        return vid, json.loads(urllib.request.urlopen(f"https://www.youtube.com/oembed?{q}", timeout=30).read())["title"]
    except urllib.error.HTTPError as err:
        if err.code in (400, 401, 403, 404):
            return vid, None
        raise


def refresh_thumbnail(vid):
    from PIL import Image, ImageChops, ImageStat
    out = ROOT / "static/thumbs" / f"{vid}.webp"
    old = out.read_bytes()
    import_catalogue.thumbnail(vid, True)
    new = out.read_bytes()
    a, b = (Image.open(io.BytesIO(x)).convert("RGB") for x in (old, new))
    if max(ImageStat.Stat(ImageChops.difference(a, b)).mean) < 2:
        out.write_bytes(old)  # the same picture, compressed slightly differently
        return False
    return True


def main(args):
    folder = args[args.index("--from") + 1] if "--from" in args else None
    cat_file, held_file = ROOT / "data/catalogue.json", ROOT / "data/held.json"
    cat = json.loads(cat_file.read_text("utf-8"))
    site = json.loads((ROOT / "data/site.json").read_text("utf-8"))
    held = json.loads(held_file.read_text("utf-8")) if held_file.exists() else {}
    videos = cat["videos"]
    site["gcse_topics"] = {v["topic"] for v in videos if v["course"].startswith("gcse-paper") and v.get("spec_refs")}
    known = {v["id"]: v for v in videos}
    log = []

    def hold(entry, reason):
        if entry["id"] not in held:
            log.append(f"Held: {entry['title']} ({reason})")
        held[entry["id"]] = {**held.get(entry["id"], {}), "title": entry["title"], "reason": reason,
                             "published_at": entry["published_at"]}

    feed = read_feed(LONG, folder)
    if all(x["id"] not in known for x in feed):
        log.append("Warning: every video in the feed was new, so older ones may have been missed. Refresh the full catalogue.")
    for x in sorted(feed, key=lambda x: x["published_at"]):
        if x["id"] in known or held.get(x["id"], {}).get("ignore"):
            continue
        where = place(x["title"], site)
        if isinstance(where, str):
            hold(x, where)
            continue
        row = new_row(x, where, videos)
        videos.append(row)
        known[x["id"]] = row
        if not folder:
            import_catalogue.thumbnail(x["id"], False)
        log.append(f"Added: {x['title']}")

    for x in read_feed(SHORT, folder):
        if x["id"] in known:
            continue
        link = re.search(r"youtu\.be/([\w-]{11})", x["text"])
        lesson = known.get(link[1]) if link else None
        if not lesson or lesson["format"] != "video":
            continue  # a Short is only shown on the page of the lesson it links to
        row = {"id": x["id"], "title": x["title"], "short_title": short_title(x["title"]), "format": "short",
               "kind": "short", "course": lesson["course"], "found_in": "feed"}
        videos.append(row)
        known[x["id"]] = row
        lesson["related_short_ids"] = (lesson["related_short_ids"] or []) + [x["id"]]
        log.append(f"Added Short: {x['title']}")

    full = [v for v in videos if v["format"] == "video"]
    if "--full" in args:
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            now = dict(pool.map(status, [v["id"] for v in full]))
        gone = [v for v in full if now[v["id"]] is None and not v.get("hidden")]
        if len(gone) > MAX_REMOVED:
            sys.exit(f"{len(gone)} videos look removed at once, which may be a fault. Nothing was changed.")
        for v in full:
            title = now[v["id"]]
            if title is None:
                if not v.get("hidden"):
                    v["hidden"] = True
                    log.append(f"Hidden, no longer public: {v['title']}")
                continue
            if v.pop("hidden", None):
                log.append(f"Shown again: {v['title']}")
            if title != v["title"]:
                log.append(f"Retitled: {v['title']} -> {title}")
                v["title"], v["short_title"] = title, short_title(title)
    if "--thumbs" in args:
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            n = sum(pool.map(refresh_thumbnail, [v["id"] for v in full if not v.get("hidden")]))
        if n:
            log.append(f"Thumbnails updated: {n}")

    for vid in [i for i in held if i in known]:
        del held[vid]
    import_catalogue.save(cat)
    held_file.write_text(json.dumps(held, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print("\n".join(log) or "Nothing new")
    waiting = [h for h in held.values() if not h.get("ignore")]
    if waiting:
        print("\nWaiting for a person to place:\n" + "\n".join(f"- {h['title']}: {h['reason']}" for h in waiting))


if __name__ == "__main__":
    main(sys.argv[1:])
