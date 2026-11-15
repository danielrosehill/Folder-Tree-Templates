---
name: add-template
description: Adds a new dated folder-tree template (a pattern such as {yyyy}/{mm}-{mon} or {yy}/Q-{mm}) to the user's private template store, validated and ready for seed, restructure and sort. Use on "add a folder template", "save this layout as a template".
---

# Add a folder-tree template

## Load first

Run `${CLAUDE_PLUGIN_ROOT}/scripts/ftt.py where` (needs `uv`). It reports the overlay folder and `profile.env` (`DEFAULT_TEMPLATE`, `DATE_SOURCE`). Use those as defaults. Every `ftt.py` command prints JSON.

New templates go to the user's overlay, `<overlay>/templates/<name>.yaml`, not into the plugin. Only a layout that is generic and useful to anyone belongs upstream in the plugin's `templates/`, and only when the user asks for that.

## Template format

```yaml
name: year-month-names            # kebab-case, the file name without .yaml
title: Year, then month name      # short human label
description: Four-digit year, then 01-Jan style month folders.
pattern: "{yyyy}/{mm}-{mon}"      # folder levels separated by /
seed: year                        # year | month: default range for seeding
triggers: [year month names]      # phrases that should pick it
notes: Optional caveats shown with the template.
example: ["2026/01-Jan", "2026/02-Feb"]
```

Tokens: `{yyyy}` 2026, `{yy}` 26, `{mm}` 01, `{mon}` Jan, `{month}` January, `{dd}` 01, `{slot}` `current` for the marker's current year, else `{yy}`. Any other text is literal (`Q-{mm}`, `{yyyy} Photos`). Each token at most once per folder level. Matching is case-insensitive when reading existing trees.

## Steps

1. Get the layout from the user, ideally as two or three example folder paths. Write the pattern from them, and check: does the leading level need a year? Does the order sort chronologically (name the trap if not)? Would `seed: month` be wiser because the template has a day level?
2. Write the YAML to a temp file and run `ftt.py validate <file>`. Fix any `errors`. Show the user the `sample`; if `shadows` is set, the name overrides an existing template, so confirm or rename.
3. Save to `<overlay>/templates/<name>.yaml` (create the folder if missing) and state the path.
4. Confirm with `ftt.py list` that it appears with `source: user`. If the overlay is a git repository, commit just that file.

## Data storage

- Templates: built-ins in `${CLAUDE_PLUGIN_ROOT}/templates/`, the user's own in `<overlay>/templates/`. A user template with the same name wins.
- Each organised tree gets a `.folder-tree.json` marker at its root: template, pattern, `current_year`.
- Undo logs: `${CLAUDE_PLUGIN_DATA}/logs/` (fallback `<overlay>/cache/logs/`).
