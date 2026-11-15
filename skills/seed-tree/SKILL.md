---
name: seed-tree
description: Creates a dated folder tree (months, year/month, year/month/day, flat DDMMYY, current-and-past years) from a template in a folder that lacks one. Use on "set up month folders", "seed the folder tree", "create year folders here".
---

# Seed a folder tree

## Load first

Run `${CLAUDE_PLUGIN_ROOT}/scripts/ftt.py where` (needs `uv`). It reports the overlay folder and `profile.env` (`DEFAULT_TEMPLATE`, `DATE_SOURCE`). Use those as defaults. Every `ftt.py` command prints JSON.

## Steps

1. Pick the template. If the user named a layout ("year then month", "01-Jan"), match it against `ftt.py list` (`title`, `triggers`). Otherwise use `DEFAULT_TEMPLATE`, else ask, showing `ftt.py show <name>` samples for two or three likely ones.
2. Pick the range. Templates declare `seed: year` (the whole current year) or `seed: month` (day-level templates: the current month only, so a year of daily folders isn't created by surprise). Override with `--year Y`, `--month YYYY-MM` or `--from YYYY-MM-DD --to YYYY-MM-DD`. For several years of year folders use `--from/--to`.
3. Plan: `ftt.py seed <template> <target> [range]`. Show `to_create`, `already_exist` and the sample. If `existing_marker` names a different template, say so: the folder was already organised another way, and `restructure-tree` is probably what's wanted.
4. Apply: same command plus `--apply`. Seeding only creates missing folders; it never moves, renames or deletes anything, so no confirmation is needed beyond a clear request.
5. Report the target, template and folder count in one line.

## Year rollover (`current-and-past` template)

Its pattern `{slot}/{mm}` puts the year recorded in the marker under `current/`. When a new year starts: `ftt.py rollover <target>` (plan), then `--apply`. It moves `current/` into last year's two-digit folder and updates the marker; then seed again to recreate `current/`. Use `--year Y` if the marker's `current_year` is wrong.

## Data storage

- Templates: built-ins in `${CLAUDE_PLUGIN_ROOT}/templates/`, the user's own in `<overlay>/templates/`. A user template with the same name wins.
- Each organised tree gets a `.folder-tree.json` marker at its root: template, pattern, `current_year`.
- Undo logs: `${CLAUDE_PLUGIN_DATA}/logs/` (fallback `<overlay>/cache/logs/`).
