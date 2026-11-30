---
name: compose-structure
description: Organise a folder by combined facets, e.g. by file type then year/month, or video by resolution then aspect ratio. Local, mounted or rclone.
---

# Compose an organisation structure

Builds a folder tree from **facets** stacked outermost first, and files a folder's contents into it.
`type/date:year-month` gives `Images/25/01/`, `Video/25/01/` and so on;
`resolution/aspect` on video gives `4K/16x9/`, `1080p/9x16/`.

## Load first

`${CLAUDE_PLUGIN_ROOT}/scripts/organise.py facets` (needs `uv`; `exiftool` for dimensions and
metadata dates; `rclone` for remotes) lists the facets and their folder names.
`organise.py structures` lists saved structures, built-in and the user's.

| Facet | Folders |
|---|---|
| `type` | Images, Video, Audio, Graphics, Documents, Project-Files, Archives, Code, Fonts, Other |
| `doctype` | Documents only: PDF, Word-Processing, Spreadsheets, Presentations, Text, Ebooks |
| `ext` | the extension |
| `resolution` | video: 8K, 4K, 1440p, 1080p, 720p, 480p, below-480p; images: megapixel bands |
| `resolution:exact` | `1920x1080` as displayed (rotation applied) |
| `aspect` | 16x9, 9x16, 4x3, 1x1, 21x9, 3x2, 4x5 … within 3%, else `other` |
| `orientation` | landscape, portrait, square |
| `date:<template>` | any date template from `ftt.py list` (year-month, year-month-day, months-short …) |

A facet that doesn't apply to a file (resolution of a PDF) adds no level; one that applies but
can't be read gives `unknown-<facet>`.

## Where it works

`SRC` is a local path, a mounted volume (rclone mount, SMB/NFS, gvfs, any FUSE mount: treated as
local), or an rclone remote `remote:path` (`rclone listremotes`). On a remote, moves are
`rclone moveto` and dimensions/dates come from a 1 MB header read, plus a tail read for MP4/MOV
files whose index is at the end. Remote runs make one request per media file, so on a large
remote tree suggest a narrower `SRC` or `--only`.

## Steps

1. **Pick the spec.** Map the user's words to facets ("by type, then by date inside each" ->
   `type/date:year-month`). A saved structure that fits: `--structure <name>`.
2. **Scope.** Default is the loose files at the top of `SRC`. `--recursive` pulls in everything
   below and flattens existing subfolders into the new tree, so say that plainly before using it.
   `--only Video,Images` limits which kinds move; others stay put. `--into <dir inside SRC>` builds
   the tree in a subfolder.
3. **Plan:** `organise.py compose <SRC> --by <spec> [--only …] [--recursive] [--into …]`.
   Show `buckets` (folder -> file count), `date_sources`, a few `sample` moves and any `warning`.
   Many `unknown-*` files usually means `exiftool` is missing or a remote read failed.
4. **Confirm, then apply:** same command with `--apply`. Report `moved`, `failed`, `undo_log`.
   Undo: `organise.py undo <log>`.
5. **Offer to save** a spec the user is likely to reuse as a structure: write
   `<overlay>/structures/<name>.yaml` (overlay path from `ftt.py where`):

   ```yaml
   name: client-deliverables
   description: "Kind of file, then year/month/day."
   by: "type/date:year-month-day"
   only: [Video, Images]        # optional
   ```

## Customising folder names

`<overlay>/type-map.yaml` (and `doctype-map.yaml`) replace the built-in maps: folder name -> list
of extensions, e.g. `Photos: [jpg, heic, dng]`. Use it when the user wants different names.

## Notes

- Moves only; never deletes. Name clashes get ` (2)`. Re-running on an organised tree is a no-op.
- Hidden files and folders are skipped.
- `--meta none` skips content reads (fast on slow remotes; dimension facets then give `unknown-*`).
