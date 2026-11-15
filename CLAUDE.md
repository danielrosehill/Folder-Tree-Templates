# Folder-Tree-Templates

Public plugin `folder-tree-templates`, built to the Public-Plugin-Private-Overlay standard. Engine notes: `docs/engine.md`. Release tier: small (`v1.0`, `v1.1`, …).

- Built-in templates are generic. Personal layouts go in the user's overlay, never here.
- `scripts/ftt.py` writes nothing under the plugin root. Test in temp dirs with `FOLDER_TREE_TEMPLATES_HOME` and `CLAUDE_PLUGIN_DATA` pointed there.
