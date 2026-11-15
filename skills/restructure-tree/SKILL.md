---
name: restructure-tree
description: Reorganises an existing dated folder tree into another template, e.g. Jan/Feb folders into 25/01, or flat 010126 folders into year/month/day. Detects the current layout, plans moves, applies with undo. Use on "restructure these folders", "convert to year/month".
---

# Restructure an existing tree into a template

## Load first

Run `${CLAUDE_PLUGIN_ROOT}/scripts/ftt.py where` (needs `uv`). It reports the overlay folder and `profile.env` (`DEFAULT_TEMPLATE`, `DATE_SOURCE`). Use those as defaults. Every `ftt.py` command prints JSON.

## Steps

1. **Detect** the current layout: `ftt.py detect <target>`. `candidates` ranks templates by folders that match. Names can be ambiguous (`01` is a month and also the year 2001), so check `examples` and look at the tree yourself (`find <target> -maxdepth 3 -type d | head -50`) before trusting the top hit. If the folders fit no template (e.g. `2025-01`, `January 2025`), write a source template for them with `add-template` first; the conversion needs one on each side.
2. **Choose the target** template: the user's request, else `DEFAULT_TEMPLATE`, else ask.
3. **Year context.** Month-only layouts (`Jan`, `01`, `01-Jan`) carry no year. If the target needs one, pass `--year Y`, asking the user if the folder's name or contents don't settle it. Without it those folders come back in `unresolved`.
4. **Plan:** `ftt.py convert <target> --from <src> --to <dst> [--year Y]`. It moves the *contents* of each matched date folder into the target path for that date, and leaves non-date folders and unmatched items alone. Where the target is coarser (day folders into month folders), contents merge; clashing names get ` (2)`. Where the target is finer than the source knows (month into day), items land at the deepest level the date allows.
5. **Show** the plan: count, a sample of moves, renames, `unresolved`. Get a yes before applying: this moves the user's files.
6. **Apply:** add `--apply`. Empty source folders are removed and the marker is updated. Report `moved` and the `undo_log` path.
7. **Undo**, if asked: `ftt.py undo <log>`.

Loose files at the root with no date folder are not touched here; offer `sort-by-date` for them.

## Data storage

- Templates: built-ins in `${CLAUDE_PLUGIN_ROOT}/templates/`, the user's own in `<overlay>/templates/`. A user template with the same name wins.
- Each organised tree gets a `.folder-tree.json` marker at its root: template, pattern, `current_year`.
- Undo logs: `${CLAUDE_PLUGIN_DATA}/logs/` (fallback `<overlay>/cache/logs/`).
