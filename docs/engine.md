# Engine notes (`scripts/ftt.py`)

For whoever changes the engine next. Verified behaviour as of v1.0.0, 2026-11-15.

## Matching existing trees

- Each `/`-separated pattern level becomes an anchored, case-insensitive regex. Directories are matched by their path relative to the target, against the pattern's leading levels.
- A **full match** (all levels) is a date folder. A **partial match** (e.g. `25` against `{yy}/{mm}`) is an ancestor level.
- `convert` takes every matched folder, full or partial. It moves each direct child that is not itself a matched folder to the target pattern rendered from the date fields known at that level. When the target needs a field the source lacks, rendering stops at the deepest complete level. With no year, a target that starts with a year level renders to nothing, and the item is reported as `unresolved`.
- `{yy}` is read as 20yy. Dates that don't exist (`310226`) don't match.
- `detect` ranks by `full_matches × depth`. Two-digit names are ambiguous (`01` is month 1 and the year 2001), so the skill tells the agent to look at the examples.

## Moves and undo

- Plans come from a snapshot before anything moves. Destinations are de-duplicated against the disk and against the plan: `name (2).ext`.
- A log is written for every applied run: moves, removed empty folders, and the marker as it was before. `undo` reverses moves only where the destination still exists and the source doesn't, then removes the folders it emptied and restores the marker.

## Dates (`sort`)

`exiftool -j` in batches of 500, tags in order `DateTimeOriginal`, `CreateDate`, `MediaCreateDate`, `CreationDate`; zero dates are ignored. Then mtime, unless `--source exif`.

## Tested (2026-11-15, temp dirs)

Seed for every built-in template. Conversions months-short → year-month (with and without `--year`) and months-short → months-numbered-names, plus undo. Sort with an EXIF-dated PNG and an mtime-dated text file into `current-and-past`. Rollover from 2025 to 2026. Validation of a bad template.

---

# Engine notes (`scripts/organise.py`), added v1.1.0, 2026-11-30

Imports `ftt.py` for date templates, overlay and log folder. Logs carry `"backend"` and a root;
`organise.py undo` reverses them on either backend. `ftt.py undo` does not read these logs.

## Backends

- **Local** (`Local`): any path that exists, which includes rclone mounts, SMB/NFS, gvfs. Metadata
  via `exiftool -j -n` in batches of 500.
- **rclone** (`Rclone`): chosen when the argument does not exist locally and looks like
  `remote:path` (also `:local:/path`, `:backend,opt=x:path`). Listing `rclone lsjson [-R]
  --files-only`, moves `rclone moveto`, deletes `rclone deletefile`, empty-dir cleanup
  `rclone rmdir` per emptied dir (never `rmdirs`, which would also remove empty folders the user
  already had). Name-clash checks use the recursive listing taken at the start.
- Remote metadata: `rclone cat --count 1MiB` piped to `exiftool -fast -`. MP4/MOV with `moov` at
  the end (remuxed with `-c copy`, many camera and editor exports) have no dimensions in the head,
  so for `mp4 mov m4v 3gp mxf` the engine reads the last 8 MiB (`rclone cat --tail`), finds a
  whole `moov` box there and gives exiftool `ftyp` + `moov`, which is enough for dimensions,
  rotation and dates. A `moov` larger than 8 MiB (very long recordings) still comes back as
  `unknown-*`; run the job on a mount instead, where exiftool seeks.

## Dimensions

`-n` gives numeric `Rotation` (video) and `Orientation` (images, 5-8 = swapped axes); width and
height are swapped for 90/270 so a phone clip stored 1920x1080 with rotation 90 sorts as 1080x1920,
`9x16`, `portrait`. Test fixtures: modern ffmpeg ignores `-metadata:s:v rotate=90`; use
`ffmpeg -display_rotation 90 -i in.mp4 -c copy out.mov` (input option).

Video class: the largest of 8K/4K/1440p/1080p/720p/480p where the long edge is at least 90% of
the class's long edge or the short edge at least 90% of its short edge. So 3840x1600 and 4096x2160
are 4K, 1080x1920 is 1080p.

## Production state

`parse_version` strips marks from the end of the stem (repeatedly) and one from the start:
`final`, `final final`, `final2`, `approved`, `draft`, `draft2`, `wip`, `v2`, `v1.3`, `ver 2`,
`version 2`, `rev3`, `(1)`, `copy`, `copy 2`, `edit`, `edited2`. A mark needs a separator
(space `_` `-` `.`) or the start of the name before it, so `survival`, `nov2`, `credit` are not
read as versions. Unmarked files count as version 1 and marked ones without a number as 0.

Grouping is per folder by stripped base name. Folders named like the drafts/final targets and
`_superseded/` are not re-analysed.

**Bug found and fixed before release (2026-11-30):** `prune` on an already split tree first took
every file in `drafts/` whenever `final/` beside it was non-empty. A folder with `post-final.md`
in `final/` and an unrelated `essay-draft.md` in `drafts/` (essay had no final yet) lost the
essay draft. Now a file in `drafts/` is pruned only if `final/` beside it holds a file with the
same base name; the rest are reported under `skipped`.

## Tested (2026-11-30, temp dirs under /tmp, daniellaptop)

Generated fixtures: a 3840x2160 and a 1080x1920 H.264 clip, a 1920x1080 clip with display
rotation 90 (and a 7 MB lossless one with `moov` at byte 7,096,189), a 6000x4000 JPEG with
`DateTimeOriginal`, an 800x800 PNG, stub documents, audio and an unknown extension.

- `compose` with `type/resolution`, `aspect --only video,images`, `type/date:year-month`,
  `--structure documents-by-type`, `resolution/aspect --only video`: buckets as expected; apply,
  re-run (0 moves), undo (all restored, empty dirs removed).
- Same through `:local:<path>` (rclone backend): compose, apply, undo, prune plan; the moov-at-end
  clip resolved through the tail read.
- `states` on a blog/video/graphics tree: final by `final`/`FINAL` mark (two formats), by highest
  `v` number (mp4 + prproj), drafts-only group, `(1)` duplicates sent to review, unversioned
  files untouched. `prune` to `_superseded/`, undo, `prune --delete`.

Not tested against a real cloud remote (Google Drive, S3); `:local:` exercises the same rclone
commands.
