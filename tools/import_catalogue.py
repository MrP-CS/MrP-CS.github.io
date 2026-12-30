#!/usr/bin/env python3
"""Copy the public fields of the channel catalogue into this repository.

    python3 tools/import_catalogue.py /path/to/catalogue.json
    python3 tools/import_catalogue.py /path/to/catalogue.json --refresh-thumbs

Only the fields listed here are copied, so nothing private can arrive by
accident. Learning objectives that were inferred, not published by Mr P, are
left out until a teacher has checked them. Missing thumbnails are downloaded
(needs Pillow); the site build itself needs only the standard library.
"""
import io
import json
import pathlib
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
VIDEO = ("id title short_title format kind course year_group papers spec_refs topic lesson_number sequence "
         "summary key_words chapters playlist_ids related_short_ids resources published_at duration_seconds").split()
PLAYLIST = "id title description video_ids".split()


def same_picture(a, b):
    """True if two files show the same picture, even if they were compressed differently."""
    from PIL import Image, ImageChops, ImageStat
    a, b = (Image.open(io.BytesIO(x)).convert("RGB").resize((320, 180)) for x in (a, b))
    return max(ImageStat.Stat(ImageChops.difference(a, b)).mean) < 2


def early(vid):
    """Marks a design shown here before YouTube has it. The file is the picture YouTube had at the time."""
    return ROOT / "data" / "early_thumbs" / f"{vid}.webp"


def thumbnail(vid, refresh):
    out = ROOT / "static" / "thumbs" / f"{vid}.webp"
    if out.exists() and not refresh:
        return
    from PIL import Image
    for name in ("maxresdefault", "hqdefault"):
        try:
            raw = urllib.request.urlopen(f"https://i.ytimg.com/vi/{vid}/{name}.jpg", timeout=30).read()
            break
        except urllib.error.HTTPError:
            continue
    else:
        sys.exit(f"No thumbnail for {vid}")
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    w, h = im.size
    crop = round(w * 9 / 16)  # hqdefault is 4:3 with black bars
    if crop < h:
        im = im.crop((0, (h - crop) // 2, w, (h + crop) // 2))
    out.parent.mkdir(exist_ok=True)
    save = io.BytesIO()
    im.resize((640, 360), Image.LANCZOS).save(save, "WEBP", quality=72, method=6)
    if early(vid).exists():
        if same_picture(early(vid).read_bytes(), save.getvalue()):
            return  # YouTube still has the old picture, so keep the newer one
        early(vid).unlink()  # YouTube has moved on, so follow it again
    out.write_bytes(save.getvalue())


def save(cat):
    (ROOT / "data" / "catalogue.json").write_text(json.dumps(cat, ensure_ascii=False, indent=1) + "\n", "utf-8")


def main(src, refresh=False):
    cat = json.loads(pathlib.Path(src).read_text("utf-8"))
    videos = []
    for v in cat["videos"]:
        if v["status"] != "public":
            continue
        row = {k: v.get(k) for k in VIDEO}
        published = v.get("learning_objectives_source") == "published_description"
        row["learning_objectives"] = v["learning_objectives"] if published else []
        # Shorts are only ever linked from their lesson, so keep them small.
        videos.append({k: row[k] for k in ("id", "title", "short_title", "format", "kind", "course")}
                      if v["format"] == "short" else row)
    data = {"generated_at": cat["generated_at"],
            "playlists": [{k: p[k] for k in PLAYLIST} for p in cat["playlists"]],
            "videos": videos}
    # Keep anything the automatic update found that this copy of the catalogue doesn't have yet.
    ids = {v["id"] for v in videos}
    now = json.loads((ROOT / "data" / "catalogue.json").read_text("utf-8"))["videos"]
    videos += [v for v in now if v["id"] not in ids and (v.get("found_in") == "feed" or v.get("hidden"))]
    # The shared catalogue doesn't record files hosted on mrp-cs.github.io, so keep the ones already here.
    files = {v["id"]: [r for r in v.get("resources") or [] if r["type"] == "files"] for v in now}
    for v in videos:
        have = {r["url"] for r in v.get("resources") or [] if r["type"] == "files"}
        if more := [r for r in files.get(v["id"], []) if r["url"] not in have]:
            v["resources"] = (v["resources"] or []) + more
    hidden = {v["id"] for v in now if v.get("hidden")}
    for v in videos:
        if v["id"] in hidden:
            v["hidden"] = True
    save(data)
    full = [v["id"] for v in videos if v["format"] == "video"]
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda vid: thumbnail(vid, refresh), full))
    print(f"{len(videos)} public entries, {len(full)} full videos")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--refresh-thumbs"]
    if len(args) != 1:
        sys.exit(__doc__)
    main(args[0], "--refresh-thumbs" in sys.argv)
