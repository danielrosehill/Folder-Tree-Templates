# Folder Tree Templates

Folder trees from templates. **Dated trees**: create them where they're missing, move an existing tree from one layout to another, file loose files by their metadata date. **Composable structures**: split a folder by file type, document type, resolution, aspect ratio, orientation or date, stacked in any order (by type, then year/month inside each). **Production state**: split versioned work into `drafts/` and `final/`, or keep finals only.

Works on local folders, mounted volumes (rclone mount, SMB, NFS, gvfs) and rclone remotes (`gdrive:Projects`). Built-in templates ship with the plugin; your own go in a private overlay.

## Date templates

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

## Composable structures

Facets, stacked outermost first with `/`:

| Facet | Folders |
|---|---|
| `type` | Images, Video, Audio, Graphics, Documents, Project-Files, Archives, Code, Fonts, Other |
| `doctype` | Documents only: PDF, Word-Processing, Spreadsheets, Presentations, Text, Ebooks |
| `ext` | the extension |
| `resolution` | video: 8K, 4K, 1440p, 1080p, 720p, 480p, below-480p; images: 40MP-plus … under-2MP |
| `resolution:exact` | `1920x1080` as displayed |
| `aspect` | 16x9, 9x16, 4x3, 1x1, 21x9, 3x2, 4x5, … or `other` |
| `orientation` | landscape, portrait, square |
| `date:<template>` | any date template above |

Built-in structures (`structures/`): `by-type`, `type-then-year-month`, `documents-by-type`, `video-by-resolution`, `video-by-aspect`, `video-by-resolution-then-aspect`, `images-by-resolution`, `images-by-orientation`, `media-by-type-then-resolution`. Save your own in `<overlay>/structures/`; rename the type folders with `<overlay>/type-map.yaml`.

Dimensions are the displayed ones (rotation applied), read with `exiftool`.

## Production state

`drafts-and-finals` groups files that are versions of one piece of work (`post-draft1.md`, `post-final.md`; `ep03_v1.mp4` … `ep03_v3.mp4`; `logo_FINAL.png` + `logo_FINAL.svg`), recursing through every folder, and moves them into `drafts/` and `final/`. Unversioned files stay put. Uncertain picks (ties, `(1)` duplicates) are listed for review, not moved. `keep-finals-only` removes the drafts: to `_superseded/` by default, or deleted with `--delete`; groups without a final are never touched.

## Skills

- `compose-structure`: organise by any stack of facets, e.g. type then year/month; save structures for reuse.
- `sort-by-type`: split a folder into Images, Video, Audio, Documents…; or documents by kind.
- `sort-media-by-resolution`: video and images by resolution class, aspect ratio or orientation.
- `drafts-and-finals`: split versioned files into `drafts/` and `final/` across a tree.
- `keep-finals-only`: drop the drafts, keep the final of each piece of work.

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

`scripts/organise.py` drives the composable structures and production-state skills (it imports `ftt.py` for date templates). `rclone` is needed only for remotes.

```
organise.py facets | structures
organise.py compose SRC (--by SPEC | --structure NAME) [--into DIR] [--only TYPES] [--recursive] [--meta auto|none] [--apply]
organise.py states TARGET [--drafts-name N] [--final-name N] [--min-confidence low|medium|high] [--no-recursive] [--apply]
organise.py prune TARGET [--delete] [--min-confidence ...] [--apply]
organise.py undo LOG
```

`SRC`/`TARGET` is a local path or an rclone remote `remote:path`.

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
