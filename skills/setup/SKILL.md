---
name: setup
description: Sets up folder-tree-templates for a user — creates the private overlay with profile.env (default template, date source) and an empty templates folder. Use on "set up folder tree templates", "change my default folder template".
---

# Setup

1. Run `${CLAUDE_PLUGIN_ROOT}/scripts/ftt.py where`. It prints the overlay path and the rule that picked it. Check `uv` is installed; check `exiftool` and say that without it dates come from modified time only.
2. Show `ftt.py list`. Ask which template should be the default, and whether dates should come from metadata with an mtime fallback (`auto`, recommended), metadata only (`exif`) or `mtime`.
3. Create `<overlay>/templates/` and write `<overlay>/profile.env`:

```
# folder-tree-templates profile
DEFAULT_TEMPLATE=year-month   # used by seed-tree, restructure-tree, sort-by-date when none is named
DATE_SOURCE=auto              # auto | exif | mtime  (sort-by-date)
```

Keep existing values the user didn't change. State the path written.

## Data storage

Overlay resolution: `$FOLDER_TREE_TEMPLATES_HOME`, then `$CLAUDE_USER_DATA/folder-tree-templates`, then `~/.claude-user-data/folder-tree-templates` if `~/.claude-user-data` exists, then `${XDG_DATA_HOME:-~/.local/share}/claude-plugins/folder-tree-templates` if that root exists, else `~/.claude-user-data/folder-tree-templates`. Nothing is written to the plugin folder.
