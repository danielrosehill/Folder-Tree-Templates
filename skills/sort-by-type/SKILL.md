---
name: sort-by-type
description: Split a folder into Images, Video, Audio, Documents, Graphics, Archives and more by file type; or documents by type. Local or cloud.
---

# Sort a folder by file type

The everyday case of `compose-structure` with one facet.

## Steps

1. **Plan:** `${CLAUDE_PLUGIN_ROOT}/scripts/organise.py compose <SRC> --by type`
   (or `--structure by-type`). For documents only, split by kind of document:
   `--structure documents-by-type` (PDF, Word-Processing, Spreadsheets, Presentations, Text, Ebooks).
   By raw extension instead: `--by ext`.
2. Default scope is the loose files at the top of `SRC`; `--recursive` gathers everything below
   and flattens existing subfolders: confirm before using it.
3. Show `buckets` and the sample; confirm; re-run with `--apply`. Report `moved` and `undo_log`
   (`organise.py undo <log>` reverses it).
4. If they then want dates or resolution inside each type, hand over to `compose-structure`
   (`type/date:year-month`, `type/resolution`).

`SRC` may be local, a mounted volume, or an rclone remote `remote:path`. Folder names can be
changed with `<overlay>/type-map.yaml` (see `compose-structure`).
