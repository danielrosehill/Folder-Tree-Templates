---
name: drafts-and-finals
description: Recurse through project folders and split versioned files into drafts/ and final/ subfolders by production state. Media, blogs, graphics.
---

# Split drafts and finals

Walks a tree; in each folder it groups files that are versions of one piece of work (same base
name once marks like `v2`, `_v1.3`, `draft2`, `final`, `FINAL`, `rev3`, `(1)`, `copy`, `wip`
are stripped) and moves the final into `final/` and the rest into `drafts/`, beside them.
Files with no version marks and no siblings (assets like `hero.png`) stay where they are.

## How the final is chosen

| Situation | Final | Confidence |
|---|---|---|
| a file marked `final`/`approved` | it (highest version among finals; same mark across formats, e.g. `logo_FINAL.png` + `.svg`, all count) | high |
| only `draft` / `wip` files | none: all go to `drafts/` | high |
| numbered versions (`v1`, `v2`, `v3`) | highest number, every format of it | medium |
| tie, unmarked pick, or only `(1)`/`copy` duplicates | newest file | low: listed for review, not moved |

## Steps

1. **Plan:** `${CLAUDE_PLUGIN_ROOT}/scripts/organise.py states <TARGET>`
   (`--no-recursive` for one folder; `--drafts-name`, `--final-name` to match the user's words,
   e.g. `--final-name Final`).
2. Show the user `groups_sample` (folder, base, chosen final) and every `needs_review` group.
   For review groups ask which file is final; the user can rename it with a `final` mark and you
   re-plan, or accept `--min-confidence low`.
3. Confirm, then `--apply`. Report `moved` and `undo_log` (`organise.py undo <log>`).

Folders already named `drafts`/`final` are not re-processed. `TARGET` may be local, a mounted
volume or an rclone remote. To then discard drafts: `keep-finals-only`.
