# Folder-Tree-Templates

Public plugin `folder-tree-templates`, built to the Public-Plugin-Private-Overlay standard. Engine notes: `docs/engine.md`. Release tier: small (`v1.0`, `v1.1`, …).

- Built-in templates are generic. Personal layouts go in the user's overlay, never here.
- Two engines: `scripts/ftt.py` (date templates) and `scripts/organise.py` (composable structures, drafts/final, local + rclone backends; imports ftt). Built-in structures in `structures/`.
- Engines write nothing under the plugin root. Test in temp dirs (generate tiny media with ffmpeg/magick; see docs/engine.md) with `FOLDER_TREE_TEMPLATES_HOME` and `CLAUDE_PLUGIN_DATA` pointed there.
