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
