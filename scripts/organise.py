#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""organise: composable folder structures and production-state sorting.

Works on a local path, a mounted volume (rclone mount, SMB, NFS, gvfs, FUSE) or an
rclone remote given as `remote:path`. Every command prints JSON. Commands that change
anything plan by default and only act with --apply; each applied run writes a log that
`undo` reverses (deletions excepted).

  organise.py facets                          facets and their folder names
  organise.py structures                      saved structures (built-in, then the user's)
  organise.py compose SRC (--by SPEC | --structure NAME) [--into DEST] [--only TYPES]
                     [--recursive] [--meta auto|none] [--apply]
                                              file SRC's files into a tree built from facets
  organise.py states TARGET [--drafts-name drafts] [--final-name final]
                     [--min-confidence medium] [--no-recursive] [--apply]
                                              split versioned files into drafts/ and final/
  organise.py prune TARGET [--delete] [--min-confidence high] [--no-recursive] [--apply]
                                              keep finals only: drafts go to _superseded/ (or are deleted)
  organise.py undo LOG                        reverse an applied run

SPEC is facets joined by "/", outermost first: type, doctype, ext, resolution,
resolution:exact, aspect, orientation, date:<date template>. Example: type/date:year-month.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ftt  # noqa: E402  (date templates, overlay, logs)

out, die = ftt.out, ftt.die

# ---------- file classes ----------

TYPE_MAP = {
    "Images": "jpg jpeg png gif webp heic heif tif tiff bmp avif jxl raw cr2 cr3 nef arw dng orf rw2 raf srw pef",
    "Video": "mp4 mov mkv avi webm m4v mts m2ts wmv flv mpg mpeg 3gp mxf ts vob",
    "Audio": "mp3 wav flac aac m4a ogg oga opus wma aiff aif alac mid midi caf amr",
    "Graphics": "svg ai eps psd xcf kra afdesign afphoto sketch fig cdr indd",
    "Documents": "pdf doc docx odt rtf txt md tex rst org xls xlsx ods csv tsv numbers ppt pptx odp key pages epub mobi azw3",
    "Project-Files": "prproj aep drp kdenlive veg fcpxml mlt blend ardour sesx als flp rpp band otio",
    "Archives": "zip tar gz tgz bz2 xz 7z rar zst iso dmg",
    "Code": "py js ts jsx tsx json yaml yml toml html css scss sh rs go java c cpp h hpp rb php sql ipynb",
    "Fonts": "ttf otf woff woff2",
}
DOCTYPE_MAP = {
    "PDF": "pdf",
    "Word-Processing": "doc docx odt rtf pages",
    "Spreadsheets": "xls xlsx ods csv tsv numbers",
    "Presentations": "ppt pptx odp key",
    "Text": "txt md tex rst org",
    "Ebooks": "epub mobi azw3",
}
OTHER = "Other"
VISUAL = {"Images", "Video"}

VIDEO_CLASSES = [("8K", 7680, 4320), ("4K", 3840, 2160), ("1440p", 2560, 1440),
                 ("1080p", 1920, 1080), ("720p", 1280, 720), ("480p", 854, 480)]
IMAGE_MP = [(40, "40MP-plus"), (20, "20-40MP"), (8, "8-20MP"), (2, "2-8MP"), (0, "under-2MP")]
ASPECTS = [("21x9", 64 / 27), ("2x1", 2.0), ("17x9", 256 / 135), ("16x9", 16 / 9), ("16x10", 1.6),
           ("3x2", 1.5), ("4x3", 4 / 3), ("5x4", 1.25), ("1x1", 1.0), ("4x5", 0.8), ("3x4", 0.75),
           ("2x3", 2 / 3), ("10x16", 0.625), ("9x16", 9 / 16), ("9x21", 27 / 64)]
FACETS = {
    "type": "Top-level kind from the extension: " + ", ".join(list(TYPE_MAP) + [OTHER]),
    "doctype": "Documents only: " + ", ".join(DOCTYPE_MAP) + ". Other kinds skip this level",
    "ext": "Lower-case extension (jpg, mp4); no-extension when there is none",
    "resolution": "Video: " + ", ".join(c[0] for c in VIDEO_CLASSES) + ", below-480p (by long or short edge, "
                  "90% tolerance, rotation applied). Images: megapixel bands " + ", ".join(b for _, b in IMAGE_MP),
    "resolution:exact": "Images and video: WIDTHxHEIGHT as displayed, e.g. 1080x1920",
    "aspect": "Images and video: nearest of " + ", ".join(a for a, _ in ASPECTS) + " within 3%, else other",
    "orientation": "Images and video: landscape, portrait, square (within 2%)",
    "date:<template>": "Date levels from a folder-tree-templates date template (ftt.py list), "
                       "metadata date then modified time",
}
DIM_TAGS = ["ImageWidth", "ImageHeight", "Rotation", "Orientation"]


def load_maps():
    """Overlay type-map.yaml / doctype-map.yaml replace the built-in maps (folder name -> extensions)."""
    maps = []
    for fname, default in (("type-map.yaml", TYPE_MAP), ("doctype-map.yaml", DOCTYPE_MAP)):
        f = ftt.overlay_dir()[0] / fname
        m = yaml.safe_load(f.read_text()) if f.is_file() else default
        rev = {}
        for folder, exts in m.items():
            for e in (exts.split() if isinstance(exts, str) else exts):
                rev[e.lower().lstrip(".")] = folder
        maps.append(rev)
    return maps


EXT2TYPE, EXT2DOC = load_maps()


def ext_of(name: str) -> str:
    s = PurePosixPath(name).suffix.lower().lstrip(".")
    return s


def kind_of(name: str) -> str:
    return EXT2TYPE.get(ext_of(name), OTHER)


# ---------- backends ----------

def is_remote(spec: str) -> bool:
    if os.path.exists(os.path.expanduser(spec)):
        return False
    return bool(re.match(r"^:?[\w.\- ]+(,[^:]*)?:", spec))


class Local:
    kind = "local"

    def __init__(self, spec: str):
        self.root = Path(spec).expanduser().resolve()
        if not self.root.is_dir():
            die(f"not a directory: {self.root}")
        self.label = str(self.root)

    def p(self, rel: str) -> Path:
        return self.root / rel if rel else self.root

    def list_files(self, recursive: bool, under: str = "") -> list[dict]:
        base = self.p(under)
        it = base.rglob("*") if recursive else base.iterdir()
        res = []
        for f in it:
            rel = f.relative_to(self.root)
            if any(x.startswith(".") for x in rel.parts) or not f.is_file() or f.is_symlink():
                continue
            st = f.stat()
            res.append({"rel": rel.as_posix(), "mtime": dt.datetime.fromtimestamp(st.st_mtime), "size": st.st_size})
        return res

    def exists(self, rel: str) -> bool:
        return self.p(rel).exists()

    def move(self, src: str, dst: str):
        d = self.p(dst)
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(self.p(src)), str(d))

    def delete(self, rel: str):
        self.p(rel).unlink()

    def rmdir(self, rel: str) -> bool:
        try:
            self.p(rel).rmdir()
            return True
        except OSError:
            return False

    def exif(self, rels: list[str], tags: list[str]) -> dict:
        res = {}
        if not rels or not shutil.which("exiftool"):
            return res
        for i in range(0, len(rels), 500):
            chunk = rels[i:i + 500]
            try:
                r = subprocess.run(["exiftool", "-j", "-n", "-q", "-m", *[f"-{t}" for t in tags],
                                    *[str(self.p(x)) for x in chunk]], capture_output=True, text=True, timeout=1800)
                rows = json.loads(r.stdout or "[]")
            except (subprocess.SubprocessError, json.JSONDecodeError):
                rows = []
            for row in rows:
                res[Path(row["SourceFile"]).resolve().relative_to(self.root).as_posix()] = row
        return res


class Rclone:
    kind = "rclone"
    HEAD_BYTES = 1024 * 1024

    def __init__(self, spec: str):
        if not shutil.which("rclone"):
            die("rclone is not installed; it is needed for remote paths like remote:folder")
        self.root = spec.rstrip("/") if not spec.endswith(":") else spec
        self.label = self.root
        self._known: set[str] | None = None

    def p(self, rel: str) -> str:
        if not rel:
            return self.root
        return f"{self.root}{rel}" if self.root.endswith(":") else f"{self.root}/{rel}"

    def run(self, *args, **kw):
        r = subprocess.run(["rclone", *args], capture_output=True, **kw)
        if r.returncode != 0:
            err = r.stderr.decode() if isinstance(r.stderr, bytes) else r.stderr
            raise RuntimeError(f"rclone {args[0]} failed: {err.strip()[-500:]}")
        return r

    def list_files(self, recursive: bool, under: str = "") -> list[dict]:
        args = ["lsjson", "--files-only", "--no-mimetype", self.p(under)]
        if recursive:
            args.insert(1, "-R")
        rows = json.loads(self.run(*args, text=True).stdout or "[]")
        res = []
        for r in rows:
            rel = (PurePosixPath(under) / r["Path"]).as_posix() if under else r["Path"]
            if any(x.startswith(".") for x in PurePosixPath(rel).parts):
                continue
            mt = dt.datetime.fromisoformat(re.sub(r"(\.\d{6})\d*", r"\1", r["ModTime"]).replace("Z", "+00:00"))
            res.append({"rel": rel, "mtime": mt.replace(tzinfo=None), "size": r.get("Size", 0)})
        if not under and recursive:
            self._known = {x["rel"] for x in res}
        return res

    def exists(self, rel: str) -> bool:
        if self._known is None:
            self.list_files(True)
        return rel in self._known or any(k.startswith(rel + "/") for k in self._known)

    def move(self, src: str, dst: str):
        self.run("moveto", self.p(src), self.p(dst))
        if self._known is not None:
            self._known.discard(src)
            self._known.add(dst)

    def delete(self, rel: str):
        self.run("deletefile", self.p(rel))

    def rmdir(self, rel: str) -> bool:
        try:
            self.run("rmdir", self.p(rel))
            return True
        except RuntimeError:
            return False

    def exif(self, rels: list[str], tags: list[str]) -> dict:
        """Reads the first HEAD_BYTES of each file. Enough for photos and most video; an MP4
        whose index (moov) sits at the end comes back without dimensions."""
        res = {}
        if not shutil.which("exiftool"):
            return res

        def read(data: bytes) -> dict | None:
            r = subprocess.run(["exiftool", "-j", "-n", "-q", "-m", "-fast", *[f"-{t}" for t in tags], "-"],
                               input=data, capture_output=True, timeout=120)
            rows = json.loads(r.stdout or b"[]")
            return rows[0] if rows else None

        for rel in rels:
            try:
                head = self.run("cat", "--count", str(self.HEAD_BYTES), self.p(rel), timeout=300).stdout
                row = read(head)
                if not dims(row) and ext_of(rel) in self.ISO_BMFF and head[4:8] == b"ftyp":
                    row = self.moov_at_end(rel, head, read) or row
                if row:
                    res[rel] = row
            except (RuntimeError, subprocess.SubprocessError, json.JSONDecodeError):
                continue
        return res

    ISO_BMFF = {"mp4", "mov", "m4v", "3gp", "mxf"}
    TAIL_BYTES = 8 * 1024 * 1024

    def moov_at_end(self, rel, head, read):
        """MP4/MOV with the index at the end: fetch the tail, and hand exiftool the file's
        ftyp box followed by the moov box, which is all it needs for dimensions and dates."""
        tail = self.run("cat", "--tail", str(self.TAIL_BYTES), self.p(rel), timeout=300).stdout
        ftyp = head[:int.from_bytes(head[0:4], "big")]
        i = tail.find(b"moov")
        while i >= 4:
            size = int.from_bytes(tail[i - 4:i], "big")
            if size >= 8 and i - 4 + size <= len(tail):
                return read(ftyp + tail[i - 4:i - 4 + size])
            i = tail.find(b"moov", i + 1)
        return None


def backend(spec: str):
    return Rclone(spec) if is_remote(spec) else Local(spec)


def backend_from_log(log: dict):
    return Rclone(log["root"]) if log.get("backend") == "rclone" else Local(log["root"])


# ---------- moves and logs ----------

def free_rel(be, dst: str, taken: set) -> str:
    if not be.exists(dst) and dst not in taken:
        return dst
    p = PurePosixPath(dst)
    i = 2
    while True:
        c = str(p.with_name(f"{p.stem} ({i}){p.suffix}"))
        if not be.exists(c) and c not in taken:
            return c
        i += 1


def plan(be, pairs: list[tuple[str, str]]) -> list[dict]:
    taken, moves = set(), []
    for src, dst in pairs:
        if src == dst:
            continue
        final = free_rel(be, dst, taken)
        taken.add(final)
        m = {"src": src, "dst": final}
        if final != dst:
            m["renamed"] = "name clash"
        moves.append(m)
    return moves


def write_log(be, kind: str, record: dict) -> str:
    ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    name = re.sub(r"[^A-Za-z0-9]+", "_", PurePosixPath(be.label.replace(":", "/")).name or "root")
    log = ftt.logs_dir() / f"{ts}-{kind}-{name}.json"
    log.write_text(json.dumps({"kind": kind, "backend": be.kind, "root": be.label, "at": ts, **record},
                              indent=2, default=str))
    return str(log)


def apply(be, kind: str, moves: list[dict], deletes: list[str] = ()) -> dict:
    done, failed, deleted = [], [], []
    for m in moves:
        try:
            be.move(m["src"], m["dst"])
            done.append({"src": m["src"], "dst": m["dst"]})
        except (OSError, RuntimeError) as e:
            failed.append({**m, "error": str(e)})
    for rel in deletes:
        try:
            be.delete(rel)
            deleted.append(rel)
        except (OSError, RuntimeError) as e:
            failed.append({"delete": rel, "error": str(e)})
    removed = []
    dirs = {str(PurePosixPath(x).parent) for x in [m["src"] for m in done] + deleted}
    for d in sorted((d for d in dirs if d not in (".", "")), key=lambda s: s.count("/"), reverse=True):
        while d not in (".", "") and be.rmdir(d):
            removed.append(d)
            d = str(PurePosixPath(d).parent)
    log = write_log(be, kind, {"moves": done, "deleted": deleted, "removed_dirs": removed, "failed": failed})
    return {"moved": len(done), "deleted": len(deleted), "failed": failed or None,
            "removed_empty_dirs": len(removed), "undo_log": log}


# ---------- facets ----------

def parse_spec(spec: str) -> list[tuple[str, str | None]]:
    res = []
    for part in [s for s in spec.split("/") if s.strip()]:
        name, _, arg = part.strip().partition(":")
        name = name.lower()
        if name not in ("type", "doctype", "ext", "resolution", "aspect", "orientation", "date"):
            die(f"unknown facet '{name}'. Known: {', '.join(FACETS)}")
        if name == "date":
            if not arg:
                die("date facet needs a template: date:year-month (ftt.py list for names)")
            ftt.get_template(arg)
        if name == "resolution" and arg not in ("", "exact"):
            die("resolution takes no argument or :exact")
        res.append((name, arg or None))
    if not res:
        die("empty facet spec")
    return res


def dims(row: dict | None):
    if not row:
        return None
    try:
        w, h = int(float(row.get("ImageWidth"))), int(float(row.get("ImageHeight")))
    except (TypeError, ValueError):
        return None
    if w <= 0 or h <= 0:
        return None
    rot = row.get("Rotation")
    ori = row.get("Orientation")
    if (isinstance(rot, (int, float)) and int(rot) % 180 == 90) or ori in (5, 6, 7, 8):
        w, h = h, w
    return w, h


def video_class(w: int, h: int) -> str:
    long, short = max(w, h), min(w, h)
    for name, L, S in VIDEO_CLASSES:
        if long >= 0.9 * L or short >= 0.9 * S:
            return name
    return "below-480p"


def image_class(w: int, h: int) -> str:
    mp = w * h / 1e6
    for lo, name in IMAGE_MP:
        if mp >= lo:
            return name
    return IMAGE_MP[-1][1]


def aspect_name(w: int, h: int) -> str:
    r = w / h
    best = min(ASPECTS, key=lambda a: abs(r / a[1] - 1))
    return best[0] if abs(r / best[1] - 1) <= 0.03 else "other"


def facet_level(facet, arg, f: dict, meta: dict, cy: int) -> str | None:
    """Folder path for one facet, or None when the facet does not apply to this file."""
    kind = f["kind"]
    if facet == "type":
        return kind
    if facet == "doctype":
        return EXT2DOC.get(ext_of(f["rel"]), OTHER) if kind == "Documents" else None
    if facet == "ext":
        return ext_of(f["rel"]) or "no-extension"
    if facet in ("resolution", "aspect", "orientation"):
        if kind not in VISUAL:
            return None
        d = dims(meta.get(f["rel"]))
        if not d:
            return f"unknown-{facet}"
        w, h = d
        if facet == "resolution":
            if arg == "exact":
                return f"{w}x{h}"
            return video_class(w, h) if kind == "Video" else image_class(w, h)
        if facet == "aspect":
            return aspect_name(w, h)
        r = w / h
        return "square" if abs(r - 1) <= 0.02 else ("landscape" if r > 1 else "portrait")
    if facet == "date":
        d = f.get("date")
        p, _ = ftt.render(ftt.get_template(arg)["pattern"], {"y": d.year, "m": d.month, "d": d.day}, cy)
        return p
    return None


def file_date(row: dict | None, mtime: dt.datetime) -> tuple[dt.date, str]:
    for tag in ftt.EXIF_TAGS:
        d = ftt.parse_exif_date((row or {}).get(tag))
        if d:
            return d, f"metadata:{tag}"
    return mtime.date(), "mtime"


# ---------- structures ----------

def load_structures() -> dict:
    found = {}
    for source, d in (("builtin", ftt.PLUGIN_ROOT / "structures"), ("user", ftt.overlay_dir()[0] / "structures")):
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.yaml")):
            t = yaml.safe_load(f.read_text()) or {}
            name = t.get("name") or f.stem
            found[name] = {**t, "name": name, "_source": source, "_path": str(f)}
    return found


def cmd_facets(a):
    out({"facets": FACETS, "type_map_override": str(ftt.overlay_dir()[0] / "type-map.yaml"),
         "doctype_map_override": str(ftt.overlay_dir()[0] / "doctype-map.yaml")})


def cmd_structures(a):
    out([{"name": n, "source": s["_source"], "by": s.get("by"), "only": s.get("only"),
          "description": s.get("description"), "path": s["_path"]} for n, s in sorted(load_structures().items())])


# ---------- compose ----------

def cmd_compose(a):
    if a.structure:
        s = load_structures().get(a.structure)
        if not s:
            die(f"no structure '{a.structure}'. Known: {', '.join(sorted(load_structures()))}")
        spec, only = s["by"], a.only or ",".join(s.get("only") or [])
    elif a.by:
        spec, only = a.by, a.only
    else:
        die("give --by SPEC or --structure NAME")
    facets = parse_spec(spec)
    src = backend(a.src)
    into_rel = ""
    if a.into:
        if src.kind == "local":
            into = Path(a.into).expanduser().resolve()
            try:
                into_rel = into.relative_to(src.root).as_posix()
            except ValueError:
                die("--into must be inside SRC (move the folder first, or point SRC at a common parent)")
        else:
            into_rel = a.into.strip("/")
    want = {t.strip().lower() for t in only.split(",")} if only else None
    files = src.list_files(a.recursive)
    for f in files:
        f["kind"] = kind_of(f["rel"])
    if want:
        unknown = want - {k.lower() for k in list(TYPE_MAP) + [OTHER]}
        if unknown:
            die(f"--only: unknown type(s) {sorted(unknown)}")
        files = [f for f in files if f["kind"].lower() in want]
    names = {n for n, _ in facets}
    need_dims = bool(names & {"resolution", "aspect", "orientation"})
    need_date = "date" in names
    meta = {}
    if a.meta != "none" and (need_dims or need_date):
        rels = [f["rel"] for f in files if need_date or f["kind"] in VISUAL]
        meta = src.exif(rels, DIM_TAGS + ftt.EXIF_TAGS)
    cy = dt.date.today().year
    pairs, buckets, date_src = [], {}, {}
    for f in files:
        if need_date:
            f["date"], how = file_date(meta.get(f["rel"]) if a.meta != "none" else None, f["mtime"])
            date_src[how] = date_src.get(how, 0) + 1
        levels = [lv for fc, arg in facets if (lv := facet_level(fc, arg, f, meta, cy))]
        dest_dir = "/".join(x for x in [into_rel, *levels] if x)
        buckets[dest_dir or "."] = buckets.get(dest_dir or ".", 0) + 1
        pairs.append((f["rel"], f"{dest_dir}/{PurePosixPath(f['rel']).name}" if dest_dir else PurePosixPath(f["rel"]).name))
    moves = plan(src, pairs)
    res = {"backend": src.kind, "root": src.label, "by": spec, "only": only or None, "files": len(files),
           "moves": len(moves), "buckets": dict(sorted(buckets.items())), "date_sources": date_src or None,
           "metadata_read": len(meta) if (need_dims or need_date) and a.meta != "none" else None,
           "sample": moves[:15], "applied": False}
    if need_dims and a.meta == "none":
        res["warning"] = "--meta none: every image/video lands in unknown-* folders"
    if a.apply:
        res.update(apply(src, "compose", moves))
        res["applied"] = True
    out(res)


# ---------- production states ----------

TOKEN = (r"final(?:[\s_\-]?final)*[\s_\-]?\d*|approved|draft[\s_\-]?\d*|wip|"
         r"v(?:er(?:sion)?)?[\s_\-]?\d+(?:\.\d+)*|rev[\s_\-]?\d+|\(\d+\)|copy(?:[\s_\-]?\d+)?|edit(?:ed)?[\s_\-]?\d*")
TAIL = re.compile(r"(?i)(?:^|[\s_\-.]+)(" + TOKEN + r")$")
HEAD = re.compile(r"(?i)^(" + TOKEN + r")[\s_\-.]+")


def parse_version(name: str) -> dict:
    stem = PurePosixPath(name).stem
    tokens = []
    while stem:
        m = TAIL.search(stem)
        if not m:
            break
        tokens.insert(0, m.group(1).lower())
        stem = stem[:m.start()]
    m = HEAD.match(stem)
    if m:
        tokens.insert(0, m.group(1).lower())
        stem = stem[m.end():]
    base = re.sub(r"[\s_\-.]+", " ", stem).strip().lower()
    final = any(t.startswith("final") or t == "approved" for t in tokens)
    draft = any(t.startswith("draft") or t == "wip" for t in tokens)
    nums = [float(n) for t in tokens for n in re.findall(r"\d+(?:\.\d+)?", t.split(".")[0] if t.startswith("v") else t)]
    ver = max(nums) if nums else (1.0 if not tokens else 0.0)
    if any(t.startswith("v") and "." in t for t in tokens):
        ver = max(tuple(int(x) for x in re.findall(r"\d+", t)) for t in tokens if t.startswith("v"))
        ver = float(ver[0]) + sum(x / 1000 ** (i + 1) for i, x in enumerate(ver[1:]))
    return {"base": base, "tokens": tokens, "final": final, "draft": draft, "version": ver}


def analyse(be, recursive: bool, drafts_name: str, final_name: str) -> list[dict]:
    files = be.list_files(recursive)
    by_dir: dict[str, list[dict]] = {}
    for f in files:
        parts = PurePosixPath(f["rel"]).parts
        if any(p.lower() in (drafts_name.lower(), final_name.lower(), "_superseded") for p in parts[:-1]):
            continue
        by_dir.setdefault(str(PurePosixPath(f["rel"]).parent), []).append(f)
    groups = []
    for d, fs in sorted(by_dir.items()):
        bases: dict[str, list[dict]] = {}
        for f in fs:
            v = parse_version(PurePosixPath(f["rel"]).name)
            if not v["base"]:
                continue
            bases.setdefault(v["base"], []).append({**f, **v})
        for base, members in sorted(bases.items()):
            tokened = [m for m in members if m["tokens"]]
            if not tokened:
                continue
            if len(members) < 2 and not (members[0]["final"] or members[0]["draft"]):
                continue
            g = {"dir": d, "base": base, "files": [m["rel"] for m in members]}
            finals = [m for m in members if m["final"]]
            if finals:
                top = max(finals, key=lambda m: (m["version"], m["mtime"]))
                g["confidence"] = "high"
            elif all(m["draft"] for m in members):
                g.update(final=[], drafts=g["files"], confidence="high", note="drafts only, no final yet")
                groups.append(g)
                continue
            else:
                cands = [m for m in members if not m["draft"]] or members
                vmax = max(m["version"] for m in cands)
                top_v = [m for m in cands if m["version"] == vmax]
                top = max(top_v, key=lambda m: m["mtime"])
                distinct = len({m["version"] for m in members}) > 1
                g["confidence"] = "medium" if distinct and len({PurePosixPath(m["rel"]).suffix for m in top_v}) == len(top_v) else "low"
                if g["confidence"] == "low":
                    g["note"] = "versions tie; picked the newest file"
                elif not top["tokens"]:
                    g["confidence"], g["note"] = "low", "the pick has no version mark; it may be a working copy"
                if all(re.fullmatch(r"\(\d+\)|copy.*", t) for m in tokened for t in m["tokens"]):
                    g["confidence"], g["note"] = "low", "looks like duplicate copies, not versions"
            sig = (tuple(top["tokens"]), top["version"])
            win = [m["rel"] for m in members if (tuple(m["tokens"]), m["version"]) == sig]
            g["final"] = win
            g["drafts"] = [r for r in g["files"] if r not in win]
            groups.append(g)
    return groups


RANK = {"low": 0, "medium": 1, "high": 2}


def cmd_states(a):
    be = backend(a.target)
    groups = analyse(be, not a.no_recursive, a.drafts_name, a.final_name)
    ok = [g for g in groups if RANK[g["confidence"]] >= RANK[a.min_confidence]]
    review = [g for g in groups if g not in ok]
    pairs = []
    for g in ok:
        pre = "" if g["dir"] == "." else g["dir"] + "/"
        pairs += [(r, f"{pre}{a.final_name}/{PurePosixPath(r).name}") for r in g["final"]]
        pairs += [(r, f"{pre}{a.drafts_name}/{PurePosixPath(r).name}") for r in g["drafts"]]
    moves = plan(be, pairs)
    res = {"backend": be.kind, "root": be.label, "groups": len(groups), "acting_on": len(ok),
           "needs_review": review or None, "moves": len(moves), "groups_sample": ok[:10],
           "applied": False}
    if a.apply:
        res.update(apply(be, "states", moves))
        res["applied"] = True
    out(res)


def cmd_prune(a):
    be = backend(a.target)
    rec = not a.no_recursive
    groups = analyse(be, rec, a.drafts_name, a.final_name)
    ok = [g for g in groups if RANK[g["confidence"]] >= RANK[a.min_confidence] and g["final"]]
    skipped = [g for g in groups if g not in ok]
    drafts = [r for g in ok for r in g["drafts"]]
    # trees already split by `states`: a drafts/ folder whose sibling final/ holds files
    files = be.list_files(rec)
    split_dirs = {}
    for f in files:
        parts = PurePosixPath(f["rel"]).parts
        for i, p in enumerate(parts[:-1]):
            if p.lower() in (a.drafts_name.lower(), a.final_name.lower()):
                split_dirs.setdefault(("/".join(parts[:i]), p.lower()), []).append(f["rel"])
                break
    for (parent, name), rels in split_dirs.items():
        if name != a.drafts_name.lower():
            continue
        # a draft goes only if final/ beside it holds a file with the same base name
        final_bases = {parse_version(PurePosixPath(r).name)["base"]
                       for r in split_dirs.get((parent, a.final_name.lower()), [])}
        orphans = []
        for r in rels:
            (drafts if parse_version(PurePosixPath(r).name)["base"] in final_bases else orphans).append(r)
        if orphans:
            skipped.append({"dir": parent or ".", "note": f"no matching file in {a.final_name}/; left alone",
                            "files": orphans})
    drafts = sorted(set(d for d in drafts if not d.startswith("_superseded/")))
    res = {"backend": be.kind, "root": be.label, "mode": "delete" if a.delete else "move to _superseded/",
           "drafts": len(drafts), "groups_acting_on": len(ok), "skipped": skipped or None,
           "sample": drafts[:20], "applied": False}
    if a.apply:
        if a.delete:
            res.update(apply(be, "prune-delete", [], drafts))
        else:
            res.update(apply(be, "prune", plan(be, [(r, f"_superseded/{r}") for r in drafts])))
        res["applied"] = True
    out(res)


# ---------- undo ----------

def cmd_undo(a):
    log = json.loads(Path(a.log).read_text())
    if "backend" not in log:
        die("not an organise.py log; use ftt.py undo for ftt logs")
    be = backend_from_log(log)
    back, skipped = 0, []
    for m in reversed(log["moves"]):
        try:
            if be.exists(m["dst"]) and not be.exists(m["src"]):
                be.move(m["dst"], m["src"])
                back += 1
            else:
                skipped.append(m)
        except (OSError, RuntimeError) as e:
            skipped.append({**m, "error": str(e)})
    pruned = 0
    for d in sorted({str(PurePosixPath(m["dst"]).parent) for m in log["moves"]}, key=lambda s: s.count("/"), reverse=True):
        while d not in (".", "") and be.rmdir(d):
            pruned += 1
            d = str(PurePosixPath(d).parent)
    out({"restored": back, "skipped": skipped or None, "empty_dirs_removed": pruned,
         "not_restorable_deleted": log.get("deleted") or None})


def main():
    ap = argparse.ArgumentParser(prog="organise", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("facets")
    sp.add_parser("structures")
    p = sp.add_parser("compose"); p.add_argument("src"); p.add_argument("--by"); p.add_argument("--structure")
    p.add_argument("--into"); p.add_argument("--only"); p.add_argument("--recursive", action="store_true")
    p.add_argument("--meta", choices=["auto", "none"], default="auto"); p.add_argument("--apply", action="store_true")
    for name in ("states", "prune"):
        p = sp.add_parser(name); p.add_argument("target")
        p.add_argument("--drafts-name", default="drafts"); p.add_argument("--final-name", default="final")
        p.add_argument("--min-confidence", choices=list(RANK), default="medium" if name == "states" else "high")
        p.add_argument("--no-recursive", action="store_true"); p.add_argument("--apply", action="store_true")
        if name == "prune":
            p.add_argument("--delete", action="store_true")
    p = sp.add_parser("undo"); p.add_argument("log")
    a = ap.parse_args()
    globals()["cmd_" + a.cmd](a)


if __name__ == "__main__":
    main()
