---
name: sort-media-by-resolution
description: Sort video or images into folders by resolution (4K, 1080p, megapixels), aspect ratio (16x9, 9x16) or orientation. Local or cloud.
---

# Sort media by resolution, aspect ratio or orientation

Reads each file's displayed dimensions with `exiftool` (rotation applied, so a phone clip shot
upright counts as 1080x1920, portrait).

## Pick the structure

| Ask | `--structure` (or `--by`) |
|---|---|
| video by resolution | `video-by-resolution` (8K, 4K, 1440p, 1080p, 720p, 480p, below-480p) |
| video by aspect ratio | `video-by-aspect` (16x9, 9x16, 4x3, 1x1, 21x9 …) |
| both | `video-by-resolution-then-aspect` |
| images by resolution | `images-by-resolution` (megapixel bands) |
| images by orientation | `images-by-orientation` |
| exact sizes | `--by resolution:exact --only Video` (folders like `3840x2160`) |
| mixed media folder | `media-by-type-then-resolution` |

Video classes use the long or short edge with 10% tolerance, so 3840x1600 and 4096x2160 are 4K.

## Steps

1. **Plan:** `${CLAUDE_PLUGIN_ROOT}/scripts/organise.py compose <SRC> --structure <name>`.
   Structures with an `only:` list leave other file kinds where they are.
2. Show `buckets`. `unknown-resolution` files: exiftool missing, an unreadable file, or on a
   remote a header that didn't contain the metadata; list them.
3. Confirm, then `--apply`. Report `moved`, `undo_log`.

`SRC` may be local, mounted, or an rclone remote `remote:path` (header and tail reads, no full
downloads). More combinations: `compose-structure`.
