# Folder Tree Templates

Dated folder trees from templates. Create them where they're missing, move an existing tree from one layout to another, and file loose files by their metadata date. Built-in templates ship with the plugin; your own go in a private overlay.

## Templates

| Template | Pattern | Example |
|---|---|---|
| `months-numeric` | `{mm}` | `01` … `12` |
| `months-numbered-names` | `{mm}-{mon}` | `01-Jan` … `12-Dec` |
| `months-short` | `{mon}` | `Jan` … `Dec` |
| `year-month` | `{yy}/{mm}` | `25/01` |
| `year-month-day` | `{yy}/{mm}/{dd}` | `26/01/01` |
| `year-monthname-day` | `{yy}/{mon}/{dd}` | `26/Jan/01` |
| `flat-ddmmyy` | `{dd}{mm}{yy}` | `010126` (1 Jan 2026) |
| `current-and-past` | `{slot}/{mm}` | `current/01`, `25/01` |

Tokens: `{yyyy}` `{yy}` `{mm}` `{mon}` `{month}` `{dd}` `{slot}` (`current` for the tree's current year, else `{yy}`). Other text is literal.

## Skills

- `seed-tree`: creates a template's folders for a year, a month or a date range. It only creates missing folders. It also covers the `current-and-past` year rollover.
- `restructure-tree`: detects the layout an existing tree follows and converts it to another template (e.g. `Jan/` → `25/01/`). It plans first, applies on confirmation and can be undone.
- `sort-by-date`: files loose files into a template using EXIF/QuickTime/PDF dates via `exiftool`, falling back to modified time. It plans first and can be undone.
- `add-template`: writes a new template to your overlay and validates it.
- `setup`: creates the overlay with a default template and date source.

## Engine

`scripts/ftt.py` does the deterministic work and prints JSON. It needs [`uv`](https://docs.astral.sh/uv/) (PyYAML is resolved inline); `exiftool` is optional.

```
ftt.py list | show NAME | validate FILE | where
ftt.py seed NAME TARGET [--year Y | --month YYYY-MM | --from D --to D] [--apply]
ftt.py detect TARGET
ftt.py convert TARGET --from A --to B [--year Y] [--apply]
ftt.py sort SRC --template NAME [--into DIR] [--source auto|exif|mtime] [--recursive] [--apply]
ftt.py rollover TARGET [--apply]
ftt.py undo LOG
```

Commands that move files only plan unless given `--apply`. Each applied run writes an undo log. Name clashes get ` (2)` and nothing is overwritten. Each organised tree gets a `.folder-tree.json` marker recording its template and current year.

## Your templates (overlay)

Your own templates are YAML files in `<overlay>/templates/`. A file there with the same name as a built-in replaces it. The overlay folder is the first of these that applies:

1. `$FOLDER_TREE_TEMPLATES_HOME`
2. `$CLAUDE_USER_DATA/folder-tree-templates`
3. `~/.claude-user-data/folder-tree-templates` (if `~/.claude-user-data` exists)
4. `${XDG_DATA_HOME:-~/.local/share}/claude-plugins/folder-tree-templates` (if that root exists)
5. otherwise `~/.claude-user-data/folder-tree-templates`

`profile.env` there sets `DEFAULT_TEMPLATE` and `DATE_SOURCE`. Undo logs go to `${CLAUDE_PLUGIN_DATA}/logs/`.

The template format is in [`skills/add-template/SKILL.md`](skills/add-template/SKILL.md) and [`docs/engine.md`](docs/engine.md).

## Installation

```bash
claude plugins marketplace add danielrosehill/Claude-Code-Plugins
claude plugins install folder-tree-templates@danielrosehill
```

## License

MIT
