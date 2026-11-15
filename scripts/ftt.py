#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""ftt: date-pattern folder tree templates.

Every command prints JSON. Commands that move files plan by default and only act
with --apply; each applied run writes an undo log.

  ftt.py where                                  overlay folder and how it was chosen
  ftt.py list                                   every template, overlay first
  ftt.py show NAME [--year Y]                   pattern plus a sample of its folders
  ftt.py validate FILE                          check a template file
  ftt.py seed NAME TARGET [range] [--apply]     create the template's folders (never touches existing)
  ftt.py detect TARGET [--year Y]               which template(s) an existing tree follows
  ftt.py convert TARGET --from A --to B [--year Y] [--apply]
                                                move an existing date tree into another template
  ftt.py sort SRC --template NAME [--into DIR] [--source auto|exif|mtime] [--recursive] [--apply]
                                                file loose files into date folders by metadata date
  ftt.py rollover TARGET [--year Y] [--apply]   {slot} templates: rename current/ to last year's folder
  ftt.py undo LOG                               reverse an applied run

Range for seed: --year Y | --month YYYY-MM | --from YYYY-MM-DD --to YYYY-MM-DD
(default comes from the template's `seed:` field: year or month, of today).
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
from pathlib import Path

import yaml

NAME = "folder-tree-templates"
HOME_VAR = "FOLDER_TREE_TEMPLATES_HOME"
MARKER = ".folder-tree.json"
PLUGIN_ROOT = Path(os.environ.get("CLAUDE_PLUGIN_ROOT") or Path(__file__).resolve().parent.parent)
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTHS_LONG = ["January", "February", "March", "April", "May", "June", "July",
               "August", "September", "October", "November", "December"]
TOKENS = {
    "yyyy": r"\d{4}",
    "yy": r"\d{2}",
    "mm": r"0[1-9]|1[0-2]",
    "mon": "|".join(MONTHS),
    "month": "|".join(MONTHS_LONG),
    "dd": r"0[1-9]|[12]\d|3[01]",
    "slot": r"current|\d{2}",
}
TOKEN_RE = re.compile(r"\{(" + "|".join(TOKENS) + r")\}")
EXIF_TAGS = ["DateTimeOriginal", "CreateDate", "MediaCreateDate", "CreationDate"]


def out(obj, code=0):
    print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))
    sys.exit(code)


def die(msg):
    out({"ok": False, "error": msg}, 1)


# ---------- overlay ----------

def overlay_dir() -> tuple[Path, str]:
    home = Path.home()
    xdg = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share") / "claude-plugins"
    if os.environ.get(HOME_VAR):
        return Path(os.environ[HOME_VAR]).expanduser(), HOME_VAR
    if os.environ.get("CLAUDE_USER_DATA"):
        return Path(os.environ["CLAUDE_USER_DATA"]).expanduser() / NAME, "CLAUDE_USER_DATA"
    if (home / ".claude-user-data").is_dir():
        return home / ".claude-user-data" / NAME, "existing ~/.claude-user-data"
    if xdg.is_dir():
        return xdg / NAME, f"existing {xdg}"
    return home / ".claude-user-data" / NAME, "default"


def logs_dir() -> Path:
    d = os.environ.get("CLAUDE_PLUGIN_DATA")
    p = Path(d) / "logs" if d else overlay_dir()[0] / "cache" / "logs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def profile() -> dict:
    f = overlay_dir()[0] / "profile.env"
    vals = {}
    if f.is_file():
        for line in f.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip().strip('"')
    return vals


# ---------- templates ----------

def load_templates() -> dict:
    found = {}
    for source, d in (("builtin", PLUGIN_ROOT / "templates"), ("user", overlay_dir()[0] / "templates")):
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.yaml")):
            try:
                t = yaml.safe_load(f.read_text()) or {}
            except yaml.YAMLError as e:
                t = {"_error": str(e)}
            name = t.get("name") or f.stem
            found[name] = {**t, "name": name, "_source": source, "_path": str(f)}
    return found


def get_template(name: str) -> dict:
    ts = load_templates()
    if name not in ts:
        die(f"no template '{name}'. Known: {', '.join(sorted(ts))}")
    return ts[name]


def check_template(t: dict) -> list[str]:
    errs = []
    if "_error" in t:
        return [f"YAML: {t['_error']}"]
    for k in ("name", "pattern", "description"):
        if not t.get(k):
            errs.append(f"missing '{k}'")
    p = t.get("pattern") or ""
    if p.startswith("/") or ".." in p.split("/"):
        errs.append("pattern must be relative and must not contain '..'")
    for bad in re.findall(r"\{([^}]*)\}", p):
        if bad not in TOKENS:
            errs.append(f"unknown token {{{bad}}}; allowed: {', '.join(TOKENS)}")
    if p and not TOKEN_RE.search(p):
        errs.append("pattern has no date token")
    for seg in p.split("/"):
        names = TOKEN_RE.findall(seg)
        if len(names) != len(set(names)):
            errs.append(f"segment '{seg}' repeats a token")
    if t.get("seed", "year") not in ("year", "month"):
        errs.append("seed must be 'year' or 'month'")
    return errs


def needs(seg: str) -> set:
    req = set()
    for tok in TOKEN_RE.findall(seg):
        req |= {"yyyy": {"y"}, "yy": {"y"}, "slot": {"y"}, "mm": {"m"}, "mon": {"m"},
                "month": {"m"}, "dd": {"y", "m", "d"}}[tok]
    return req


def render_seg(seg: str, f: dict, current_year: int) -> str:
    def rep(mt):
        tok = mt.group(1)
        if tok == "yyyy":
            return f"{f['y']:04d}"
        if tok == "yy":
            return f"{f['y'] % 100:02d}"
        if tok == "slot":
            return "current" if f["y"] == current_year else f"{f['y'] % 100:02d}"
        if tok == "mm":
            return f"{f['m']:02d}"
        if tok == "mon":
            return MONTHS[f["m"] - 1]
        if tok == "month":
            return MONTHS_LONG[f["m"] - 1]
        return f"{f['d']:02d}"
    return TOKEN_RE.sub(rep, seg)


def render(pattern: str, f: dict, current_year: int) -> tuple[str, bool]:
    """Render as many leading segments as the known fields allow. Returns (path, complete)."""
    parts = []
    segs = pattern.split("/")
    for seg in segs:
        if not needs(seg) <= set(k for k, v in f.items() if v is not None):
            return "/".join(parts), False
        parts.append(render_seg(seg, f, current_year))
    return "/".join(parts), True


def seg_regex(seg: str) -> re.Pattern:
    rx, pos = "", 0
    for mt in TOKEN_RE.finditer(seg):
        rx += re.escape(seg[pos:mt.start()]) + f"(?P<{mt.group(1)}>{TOKENS[mt.group(1)]})"
        pos = mt.end()
    return re.compile("^" + rx + re.escape(seg[pos:]) + "$", re.IGNORECASE)


def match_path(pattern: str, rel_parts: list[str], year: int | None, current_year: int):
    """Match a relative dir path against the leading segments of a pattern.
    Returns (fields, full) or None."""
    segs = pattern.split("/")
    if not rel_parts or len(rel_parts) > len(segs):
        return None
    f = {"y": year, "m": None, "d": None}
    for seg, part in zip(segs, rel_parts):
        mt = seg_regex(seg).match(part)
        if not mt:
            return None
        g = mt.groupdict()
        if g.get("yyyy"):
            f["y"] = int(g["yyyy"])
        if g.get("yy"):
            f["y"] = 2000 + int(g["yy"])
        if g.get("slot"):
            f["y"] = current_year if g["slot"].lower() == "current" else 2000 + int(g["slot"])
        if g.get("mm"):
            f["m"] = int(g["mm"])
        if g.get("mon"):
            f["m"] = [m.lower() for m in MONTHS].index(g["mon"].lower()) + 1
        if g.get("month"):
            f["m"] = [m.lower() for m in MONTHS_LONG].index(g["month"].lower()) + 1
        if g.get("dd"):
            f["d"] = int(g["dd"])
    if f["d"] and f["y"] and f["m"]:
        try:
            dt.date(f["y"], f["m"], f["d"])
        except ValueError:
            return None
    return f, len(rel_parts) == len(segs)


# ---------- markers ----------

def read_marker(target: Path) -> dict:
    p = target / MARKER
    return json.loads(p.read_text()) if p.is_file() else {}


def write_marker(target: Path, data: dict):
    (target / MARKER).write_text(json.dumps(data, indent=2) + "\n")


def current_year_for(target: Path, override: int | None) -> int:
    if override:
        return override
    return read_marker(target).get("current_year") or dt.date.today().year


# ---------- moves ----------

def free_name(dst: Path, taken: set) -> Path:
    if not dst.exists() and str(dst) not in taken:
        return dst
    stem, suf = (dst.stem, dst.suffix) if dst.is_file() or "." in dst.name else (dst.name, "")
    i = 2
    while True:
        c = dst.with_name(f"{stem} ({i}){suf}")
        if not c.exists() and str(c) not in taken:
            return c
        i += 1


def plan_moves(pairs: list[tuple[Path, Path]]) -> list[dict]:
    taken, moves = set(), []
    for src, dst in pairs:
        if src == dst:
            continue
        if dst == src or src in dst.parents:
            moves.append({"src": str(src), "dst": str(dst), "skip": "destination is inside source"})
            continue
        final = free_name(dst, taken)
        taken.add(str(final))
        m = {"src": str(src), "dst": str(final)}
        if final != dst:
            m["renamed"] = "name clash"
        moves.append(m)
    return moves


def apply_moves(moves: list[dict], kind: str, target: Path, cleanup: list[Path] = ()) -> dict:
    done = []
    for m in moves:
        if m.get("skip"):
            continue
        src, dst = Path(m["src"]), Path(m["dst"])
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        done.append({"src": m["src"], "dst": m["dst"]})
    removed = []
    for d in sorted(cleanup, key=lambda p: len(p.parts), reverse=True):
        try:
            if d.is_dir() and not any(d.iterdir()):
                d.rmdir()
                removed.append(str(d))
        except OSError:
            pass
    ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    log = logs_dir() / f"{ts}-{kind}-{re.sub(r'[^A-Za-z0-9]+', '_', target.name)}.json"
    log.write_text(json.dumps({"kind": kind, "target": str(target), "at": ts,
                               "marker_before": read_marker(target) or None,
                               "moves": done, "removed_dirs": removed}, indent=2))
    return {"moved": len(done), "removed_empty_dirs": len(removed), "undo_log": str(log)}


# ---------- dates ----------

def parse_exif_date(v) -> dt.date | None:
    if not v or not isinstance(v, str) or v.startswith("0000"):
        return None
    mt = re.match(r"(\d{4})[:\-](\d{2})[:\-](\d{2})", v)
    if not mt:
        return None
    try:
        return dt.date(int(mt[1]), int(mt[2]), int(mt[3]))
    except ValueError:
        return None


def file_dates(files: list[Path], source: str) -> dict:
    res = {str(f): None for f in files}
    if source in ("auto", "exif") and shutil.which("exiftool") and files:
        for i in range(0, len(files), 500):
            chunk = files[i:i + 500]
            try:
                r = subprocess.run(["exiftool", "-j", "-q", "-m", *[f"-{t}" for t in EXIF_TAGS],
                                    *map(str, chunk)], capture_output=True, text=True, timeout=600)
                rows = json.loads(r.stdout or "[]")
            except (subprocess.SubprocessError, json.JSONDecodeError):
                rows = []
            for row in rows:
                for tag in EXIF_TAGS:
                    d = parse_exif_date(row.get(tag))
                    if d:
                        res[row["SourceFile"]] = (d, f"metadata:{tag}")
                        break
    if source in ("auto", "mtime"):
        for f in files:
            if res[str(f)] is None:
                res[str(f)] = (dt.date.fromtimestamp(f.stat().st_mtime), "mtime")
    return res


def date_range(args, tpl, default_year: int | None = None) -> tuple[dt.date, dt.date]:
    today = dt.date.today()
    if args.from_ and args.to:
        return dt.date.fromisoformat(args.from_), dt.date.fromisoformat(args.to)
    if args.month:
        y, m = map(int, args.month.split("-"))
        nxt = dt.date(y + (m == 12), m % 12 + 1, 1)
        return dt.date(y, m, 1), nxt - dt.timedelta(days=1)
    if args.year or tpl.get("seed", "year") == "year":
        y = args.year or default_year or today.year
        return dt.date(y, 1, 1), dt.date(y, 12, 31)
    nxt = dt.date(today.year + (today.month == 12), today.month % 12 + 1, 1)
    return dt.date(today.year, today.month, 1), nxt - dt.timedelta(days=1)


# ---------- commands ----------

def cmd_where(a):
    d, rule = overlay_dir()
    out({"overlay": str(d), "rule": rule, "exists": d.is_dir(), "profile": profile(),
         "user_templates": str(d / "templates"), "logs": str(logs_dir())})


def cmd_list(a):
    ts = load_templates()
    out([{"name": n, "source": t["_source"], "pattern": t.get("pattern"), "title": t.get("title"),
          "description": t.get("description"), "path": t["_path"],
          "problems": check_template(t) or None} for n, t in sorted(ts.items())])


def cmd_show(a):
    t = get_template(a.name)
    y = a.year or dt.date.today().year
    paths = []
    d = dt.date(y, 1, 1)
    while d.year == y:
        p, _ = render(t["pattern"], {"y": d.year, "m": d.month, "d": d.day}, y)
        if p not in paths:
            paths.append(p)
        d += dt.timedelta(days=1)
    out({"name": t["name"], "source": t["_source"], "pattern": t["pattern"],
         "description": t.get("description"), "notes": t.get("notes"),
         "folders_per_year": len(paths), "sample": paths[:6] + (["..."] + paths[-2:] if len(paths) > 8 else paths[6:])})


def cmd_validate(a):
    f = Path(a.file)
    try:
        t = yaml.safe_load(f.read_text()) or {}
    except yaml.YAMLError as e:
        out({"ok": False, "errors": [str(e)]}, 1)
    errs = check_template(t)
    sample = None
    if not errs:
        y = dt.date.today().year
        sample = [render(t["pattern"], {"y": y, "m": m, "d": 1}, y)[0] for m in (1, 2, 12)]
        clash = {n: x["_path"] for n, x in load_templates().items() if n == t["name"]}
        out({"ok": True, "name": t["name"], "sample": sample,
             "shadows": clash.get(t["name"])})
    out({"ok": False, "errors": errs}, 1)


def cmd_seed(a):
    t = get_template(a.name)
    target = Path(a.target).expanduser().resolve()
    cy = current_year_for(target, a.current_year)
    start, end = date_range(a, t, cy)
    paths, d = [], start
    while d <= end:
        p, _ = render(t["pattern"], {"y": d.year, "m": d.month, "d": d.day}, cy)
        if p not in paths:
            paths.append(p)
        d += dt.timedelta(days=1)
    create = [p for p in paths if not (target / p).exists()]
    marker = read_marker(target)
    res = {"template": t["name"], "target": str(target), "range": [str(start), str(end)],
           "folders": len(paths), "to_create": len(create), "already_exist": len(paths) - len(create),
           "sample": create[:8], "existing_marker": marker or None, "applied": False}
    if a.apply:
        for p in create:
            (target / p).mkdir(parents=True, exist_ok=True)
        if not marker:
            write_marker(target, {"template": t["name"], "pattern": t["pattern"], "current_year": cy,
                                  "seeded": str(dt.date.today())})
        res["applied"] = True
    out(res)


def walk_dirs(target: Path, max_depth: int):
    for root, dirs, _ in os.walk(target):
        r = Path(root)
        depth = len(r.relative_to(target).parts)
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        if depth >= max_depth:
            dirs[:] = []
        for d in dirs:
            yield (r / d).relative_to(target)


def cmd_detect(a):
    target = Path(a.target).expanduser().resolve()
    cy = current_year_for(target, a.current_year)
    rels = list(walk_dirs(target, 4))
    scores = []
    for n, t in load_templates().items():
        if check_template(t):
            continue
        full = partial = 0
        examples = []
        for rel in rels:
            m = match_path(t["pattern"], list(rel.parts), a.year, cy)
            if m:
                if m[1]:
                    full += 1
                    if len(examples) < 3:
                        examples.append(str(rel))
                else:
                    partial += 1
        if full:
            scores.append({"template": n, "full_matches": full, "partial_matches": partial,
                           "depth": len(t["pattern"].split("/")), "examples": examples})
    scores.sort(key=lambda s: (s["full_matches"] * s["depth"], s["full_matches"]), reverse=True)
    loose = [p.name for p in target.iterdir() if p.is_file() and not p.name.startswith(".")]
    out({"target": str(target), "marker": read_marker(target) or None, "dirs_scanned": len(rels),
         "candidates": scores, "loose_files_at_root": len(loose),
         "note": "Ambiguous names (01 is a month and a 2001 year) score for several templates; "
                 "check the examples before converting."})


def cmd_convert(a):
    target = Path(a.target).expanduser().resolve()
    src_t, dst_t = get_template(a.from_), get_template(a.to)
    cy = current_year_for(target, a.current_year)
    matched = {}
    for rel in walk_dirs(target, len(src_t["pattern"].split("/"))):
        m = match_path(src_t["pattern"], list(rel.parts), a.year, cy)
        if m:
            matched[rel] = m
    pairs, unresolved = [], []
    for rel, (f, full) in matched.items():
        dst_rel, _ = render(dst_t["pattern"], f, cy)
        for child in sorted((target / rel).iterdir()):
            crel = child.relative_to(target)
            if crel in matched or child.name.startswith("."):
                continue
            if not dst_rel:
                unresolved.append({"path": str(crel), "why": "date incomplete for the target "
                                   "(month folders with no year: pass --year)"})
                continue
            pairs.append((child, target / dst_rel / child.name))
    moves = plan_moves(pairs)
    cleanup = [target / r for r in matched]
    res = {"target": str(target), "from": src_t["name"], "to": dst_t["name"], "current_year": cy,
           "date_folders_matched": len(matched), "moves": len(moves),
           "sample": moves[:10], "unresolved": unresolved, "applied": False}
    if a.apply:
        res.update(apply_moves(moves, "convert", target, cleanup))
        mk = read_marker(target)
        mk.update({"template": dst_t["name"], "pattern": dst_t["pattern"], "current_year": cy,
                   "converted": str(dt.date.today())})
        write_marker(target, mk)
        res["applied"] = True
    out(res)


def cmd_sort(a):
    src = Path(a.src).expanduser().resolve()
    into = Path(a.into).expanduser().resolve() if a.into else src
    t = get_template(a.template)
    cy = current_year_for(into, a.current_year)
    if a.recursive:
        files = [p for p in src.rglob("*") if p.is_file() and not any(x.startswith(".") for x in p.relative_to(src).parts)]
    else:
        files = [p for p in src.iterdir() if p.is_file() and not p.name.startswith(".")]
    # leave files already inside a matching date folder alone
    if a.recursive:
        files = [p for p in files if not match_path(t["pattern"], list(p.parent.relative_to(src).parts), None, cy)
                 or p.parent == src]
    dates = file_dates(files, a.source)
    pairs, undated, sources, years = [], [], {}, set()
    for f in files:
        r = dates[str(f)]
        if not r:
            undated.append(str(f.relative_to(src)))
            continue
        d, how = r
        sources[how] = sources.get(how, 0) + 1
        years.add(d.year)
        p, _ = render(t["pattern"], {"y": d.year, "m": d.month, "d": d.day}, cy)
        pairs.append((f, into / p / f.name))
    moves = plan_moves(pairs)
    warn = None
    if not ({"y"} & needs(t["pattern"])) and len(years) > 1:
        warn = f"files span {len(years)} years but '{t['name']}' has no year level: years will be mixed"
    res = {"src": str(src), "into": str(into), "template": t["name"], "files": len(files),
           "moves": len(moves), "date_sources": sources, "undated": undated, "years": sorted(years),
           "warning": warn, "sample": moves[:10], "applied": False}
    if a.apply:
        res.update(apply_moves(moves, "sort", into))
        if not read_marker(into):
            write_marker(into, {"template": t["name"], "pattern": t["pattern"], "current_year": cy,
                                "seeded": str(dt.date.today())})
        res["applied"] = True
    out(res)


def cmd_rollover(a):
    target = Path(a.target).expanduser().resolve()
    mk = read_marker(target)
    tname = mk.get("template")
    if not tname:
        die(f"no {MARKER} in {target}: seed or sort with a {{slot}} template first")
    t = get_template(tname)
    if "{slot}" not in t["pattern"]:
        die(f"template '{tname}' has no {{slot}} token; rollover does not apply")
    old = a.year or mk.get("current_year")
    new = dt.date.today().year
    if not old or old >= new:
        out({"target": str(target), "current_year": old, "today": new, "needed": False})
    cur, past = target / "current", target / f"{old % 100:02d}"
    pairs = [(c, past / c.name) for c in sorted(cur.iterdir())] if cur.is_dir() else []
    moves = plan_moves(pairs)
    res = {"target": str(target), "template": tname, "from_year": old, "to_year": new,
           "current_becomes": past.name, "moves": len(moves), "sample": moves[:10], "applied": False}
    if a.apply:
        res.update(apply_moves(moves, "rollover", target, [cur]))
        mk["current_year"] = new
        write_marker(target, mk)
        res["applied"] = True
        res["next"] = f"seed {tname} {target} --year {new} --apply to recreate current/"
    out(res)


def cmd_undo(a):
    log = json.loads(Path(a.log).read_text())
    for d in log.get("removed_dirs", []):
        Path(d).mkdir(parents=True, exist_ok=True)
    back, skipped = 0, []
    for m in reversed(log["moves"]):
        s, d = Path(m["src"]), Path(m["dst"])
        if d.exists() and not s.exists():
            s.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(d), str(s))
            back += 1
        else:
            skipped.append(m)
    # remove folders the run created and left empty, walking up to the target
    target, pruned = Path(log["target"]), 0
    for m in log["moves"]:
        p = Path(m["dst"]).parent
        while p != target and target in p.parents:
            try:
                p.rmdir()
                pruned += 1
            except OSError:
                break
            p = p.parent
    mk = target / MARKER
    if "marker_before" in log:
        if log["marker_before"]:
            write_marker(target, log["marker_before"])
        elif mk.is_file():
            mk.unlink()
    out({"restored": back, "skipped": skipped, "empty_dirs_removed": pruned})


def main():
    ap = argparse.ArgumentParser(prog="ftt", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("where")
    sp.add_parser("list")
    p = sp.add_parser("show"); p.add_argument("name"); p.add_argument("--year", type=int)
    p = sp.add_parser("validate"); p.add_argument("file")
    p = sp.add_parser("seed"); p.add_argument("name"); p.add_argument("target")
    p.add_argument("--year", type=int); p.add_argument("--month"); p.add_argument("--from", dest="from_")
    p.add_argument("--to"); p.add_argument("--current-year", type=int); p.add_argument("--apply", action="store_true")
    p = sp.add_parser("detect"); p.add_argument("target"); p.add_argument("--year", type=int)
    p.add_argument("--current-year", type=int)
    p = sp.add_parser("convert"); p.add_argument("target"); p.add_argument("--from", dest="from_", required=True)
    p.add_argument("--to", required=True); p.add_argument("--year", type=int)
    p.add_argument("--current-year", type=int); p.add_argument("--apply", action="store_true")
    p = sp.add_parser("sort"); p.add_argument("src"); p.add_argument("--template", required=True)
    p.add_argument("--into"); p.add_argument("--source", choices=["auto", "exif", "mtime"], default="auto")
    p.add_argument("--recursive", action="store_true"); p.add_argument("--current-year", type=int)
    p.add_argument("--apply", action="store_true")
    p = sp.add_parser("rollover"); p.add_argument("target"); p.add_argument("--year", type=int)
    p.add_argument("--apply", action="store_true")
    p = sp.add_parser("undo"); p.add_argument("log")
    a = ap.parse_args()
    globals()["cmd_" + a.cmd](a)


if __name__ == "__main__":
    main()
