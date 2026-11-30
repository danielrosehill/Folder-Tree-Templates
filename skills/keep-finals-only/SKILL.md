---
name: keep-finals-only
description: Remove draft versions across project folders and keep only the final of each piece of work. Moves drafts to _superseded/ or deletes them.
---

# Keep finals only

Same detection as `drafts-and-finals`, then removes the drafts. Also handles trees that are
already split: files in a `drafts/` folder go only if `final/` beside it holds a file with the
same base name.

## Safety rules (engine-enforced)

- A group with no final is never touched.
- Default `--min-confidence high`: only groups with an explicit `final`/`approved` mark (or an
  already split tree). Numbered-only groups (`v1`, `v2`, `v3`) need `--min-confidence medium`,
  and only after the user has seen the list.
- Default action moves drafts to `<TARGET>/_superseded/<same path>` (undoable).
  `--delete` deletes them outright: no undo.

## Steps

1. **Plan:** `${CLAUDE_PLUGIN_ROOT}/scripts/organise.py prune <TARGET>`. Show `drafts` (count),
   the `sample`, and every `skipped` entry with its note.
2. Ask: move to `_superseded/` (default, recommended) or delete. Deleting needs an explicit yes
   naming the count, e.g. "delete 37 draft files".
3. Apply: `prune <TARGET> --apply` or `prune <TARGET> --delete --apply`. Report `moved` or
   `deleted`, and `undo_log`.
4. After a `_superseded/` run, offer to delete that folder later, once the user has checked.

`TARGET` may be local, mounted, or an rclone remote. On cloud storage with its own trash
(Google Drive, Dropbox), `--delete` normally lands in that trash; say so but don't rely on it.
