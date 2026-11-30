---
name: sort-by-date
description: Files loose files into a dated folder template using each file's metadata date (EXIF/QuickTime/PDF creation date via exiftool), falling back to modified time. Plans, applies, undoable. Use on "sort these by date", "file photos into month folders".
---

# Sort files into date folders by metadata date

## Load first

Run `${CLAUDE_PLUGIN_ROOT}/scripts/ftt.py where` (needs `uv`). It reports the overlay folder and `profile.env` (`DEFAULT_TEMPLATE`, `DATE_SOURCE`). Use those as defaults. Every `ftt.py` command prints JSON.

## Steps

1. Choose the template, as in `seed-tree`. If the files span several years, steer away from month-only templates (`months-*`): the plan's `warning` flags this.
2. Choose the date source: `--source auto` (default: metadata, then mtime), `exif` (metadata only; files without it stay put and are listed as `undated`), or `mtime`. Honour `DATE_SOURCE` from the profile. Metadata tried, in order: `DateTimeOriginal`, `CreateDate`, `MediaCreateDate`, `CreationDate`. Without `exiftool` installed, auto falls back to mtime for everything; say so.
3. **Plan:** `ftt.py sort <src> --template <name> [--into <dir>] [--source ...] [--recursive]`. Default is the loose files at the top of `<src>`, sorted in place. `--into` sends them to another tree. `--recursive` also takes files in subfolders, but skips ones already sitting in a matching date folder.
4. **Show** `date_sources` (how many dated from metadata vs mtime), `years`, the sample and any `warning`. A high mtime share on photos usually means copied files with reset times: say so. Confirm before applying.
5. **Apply:** add `--apply`. Report `moved` and `undo_log`. Undo with `ftt.py undo <log>`.

## Combining with other facets

Date inside another split ("by type, then by month"), or on cloud storage via rclone: use `compose-structure` with `date:<template>` as a facet, e.g. `type/date:year-month`.

## Data storage

- Templates: built-ins in `${CLAUDE_PLUGIN_ROOT}/templates/`, the user's own in `<overlay>/templates/`. A user template with the same name wins.
- Each organised tree gets a `.folder-tree.json` marker at its root: template, pattern, `current_year`.
- Undo logs: `${CLAUDE_PLUGIN_DATA}/logs/` (fallback `<overlay>/cache/logs/`).
