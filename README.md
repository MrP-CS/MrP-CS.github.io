# Mr P Computer Science website

A static site that organises the videos on [Mr P Computer Science](https://www.youtube.com/@MrPCompSci) by course, unit and OCR J277 specification point. The Python with Mr P files stay where they are, in the `python-with-mr-p` repository, and this site links to them.

Live at https://mrp-cs.github.io/. Every push to `main` runs `.github/workflows/publish.yml`, which builds the site, checks it and then publishes it. If a check fails, nothing is published and the live site stays as it was.

## New videos

`.github/workflows/update.yml` reads the channel's public feeds four times a day. It needs no key or account.

- A new video goes live only when its title says exactly where it belongs, for example "… | OCR GCSE Computer Science J277 1.2.4", "… | Year 8 Networks" or "… | GCSE Python #7". Its description supplies the summary, key words, chapters and quiz link.
- Anything unclear is held in `data/held.json` and stays off the site until a person places it, or marks it `"ignore": true`.
- Once a day it also follows new titles and hides videos that are no longer public, and picks up changed thumbnails.
- To show a design before YouTube has it: copy the current `static/thumbs/ID.webp` to `data/early_thumbs/ID.webp`, then save the new design (640 x 360 webp) over the first. The site keeps it until the picture on YouTube changes, then follows YouTube again.
- The rebuilt site must pass every check before anything is saved, so a failed run leaves the live site as it was.
- Not covered: video lengths, new playlists, a changed description on an older video, and new units. Refresh the full catalogue for those.
- To pause it: Actions, "Add new videos", then "Disable workflow".

## Refresh the full catalogue by hand

```
python3 tools/import_catalogue.py /path/to/catalogue.json   # new or changed videos (needs Pillow)
python3 build.py                                            # writes dist/
python3 tests/check.py --live                               # must pass before publishing
python3 -m unittest tests.test_update                       # after changing the update script
python3 -m unittest tests.test_teach_computing              # after changing data/teach_computing.json
```

Add `--refresh-thumbs` to the first command after thumbnails change on YouTube.

| File | What it holds |
|---|---|
| `data/site.json` | Site address, featured videos, KS3 unit order, J277 headings |
| `data/catalogue.json` | Public video facts, written by the import. Don't edit it by hand |
| `data/held.json` | New videos waiting for a person to place them |
| `data/slugs.json` | The address of each video's page. An address never changes once it is here, even if the video is retitled |
| `build.py` | Page templates |
| `data/practice.json` | Key facts and practice questions on the GCSE topic pages. `tests/test_practice.py` works out the answers that can be computed |
| `data/teacher_sheets.json` | Which teacher sheet in `static/teachers/exam-technique/` belongs to which video. YouTube descriptions link to those PDFs, so don't rename them |
| `static/` | Styles, script, fonts, logo, thumbnails and the Teacher Resource Guide. Keep `google6ea5c232491532f5.html`: Google Search Console needs it |

## Rules it follows

- Nothing is requested from YouTube until a visitor loads a video. Playback starts with YouTube's own play button, never automatically.
- No analytics, cookies or accounts.
- Learning objectives that were inferred, not published by Mr P, are left out until he has checked them.
- Only resources that exist are listed.

## Undo a change

Revert the commit on `main`. The workflow then publishes the previous version.

Fonts: Inter, SIL Open Font Licence. Independent resource, not affiliated with or endorsed by OCR.

## Teach Computing lessons

`data/teach_computing.json` lists the Teach Computing Curriculum lesson each KS3 video supports. It feeds the unit pages, video pages, video map and search. An entry with `"confirmed": false` stays off the site until Olly has checked it; delete that line to show it. Keep the wording to "supports", and never suggest that Teach Computing endorses the videos.
