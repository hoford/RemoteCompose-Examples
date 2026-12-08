#!/usr/bin/env python3
"""The VR demo's documents: vrDemoDocs/ (see vrDemoDocs/README.md). Python standard library only.

    tools/vrdemo.py manifest            rewrite vrDemoDocs/manifest.json from the .rc files there
    tools/vrdemo.py check [file.rc...]  read each document's vr string and report problems
                                        (default: every .rc in vrDemoDocs/)

`manifest` is all publishing needs: drop .rc files into vrDemoDocs/, run it, commit, push. The
app (RcVr Wall) fetches the manifest and downloads the files whose SHA-256 changed.

`check` reads the documents themselves, as the app does: their vr string (one exported string
of key=value pairs separated by ';'), and flags unknown keys and bad values. It finds the string
by scanning the document's bytes for the two records that hold it (the named variable "vr" and
its text), after inflating a compressed document; a document whose vr string it cannot find is
reported as having none, which is allowed (every key has a default).
"""
import hashlib
import json
import os
import re
import struct
import sys
import zlib
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(HERE, "vrDemoDocs")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.rc$")
MAX_BYTES = 5 * 1024 * 1024        # the app refuses a bigger document

KEYS = {"title", "mode", "frame", "width", "place", "scene", "ground", "group", "author", "blurb"}
FRAMES = {"wood", "gold", "black", "white", "metal", "bezel", "none",
          "round-chrome", "round-brass", "round-wood", "round-black"}

NAMED_VARIABLE = 137       # remote-core Operations.NAMED_VARIABLE
DATA_TEXT = 102            # Operations.DATA_TEXT
STRING_TYPE = 0            # NamedVariable.STRING_TYPE
COMPRESSED_STREAM_MARKER = 0x77


def rc_files(paths=None):
    if paths:
        return paths
    return sorted(os.path.join(DIR, f) for f in os.listdir(DIR) if f.endswith(".rc"))


def manifest():
    docs, bad = [], []
    for path in rc_files():
        name = os.path.basename(path)
        data = open(path, "rb").read()
        if not NAME.match(name):
            bad.append(f"{name}: file name (letters, digits, '.', '_', '-'; ending .rc)")
            continue
        if len(data) > MAX_BYTES:
            bad.append(f"{name}: {len(data)} bytes (the app takes at most {MAX_BYTES})")
            continue
        docs.append({"file": name, "bytes": len(data),
                     "sha256": hashlib.sha256(data).hexdigest()})
    if bad:
        sys.exit("not published:\n  " + "\n  ".join(bad))
    out = {"version": 1,
           "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "docs": docs}
    with open(os.path.join(DIR, "manifest.json"), "w") as f:
        json.dump(out, f, indent=1)
        f.write("\n")
    print(f"vrDemoDocs/manifest.json: {len(docs)} documents, "
          f"{sum(d['bytes'] for d in docs)} bytes")


def operations(data):
    """The document's bytes after the header, inflated if they are compressed."""
    i = data.find(bytes([COMPRESSED_STREAM_MARKER, 0x78]))
    if i > 0:
        try:
            return zlib.decompress(data[i + 1:])
        except zlib.error:
            pass
    return data


def vr_string(data):
    ops = operations(data)
    name = b"vr"
    pattern = bytes([NAMED_VARIABLE]) + b"(....)" + re.escape(struct.pack(">i", STRING_TYPE)
                                                             + struct.pack(">i", len(name)) + name)
    for m in re.finditer(pattern, ops, re.S):
        var_id = m.group(1)
        t = re.search(re.escape(bytes([DATA_TEXT]) + var_id) + b"(....)", ops, re.S)
        if t:
            n = struct.unpack(">i", t.group(1))[0]
            if 0 <= n <= 4000:
                start = t.end()
                return ops[start:start + n].decode("utf-8", "replace")
    return None


def parse(vr):
    out = {}
    for part in vr.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip().lower()] = v.strip()
    return out


def problems(kv):
    out = [f"unknown key {k!r}" for k in kv if k not in KEYS]
    if kv.get("mode", "2d") not in ("2d", "3d"):
        out.append(f"mode {kv['mode']!r} (2d or 3d)")
    if kv.get("place", "wall") not in ("wall", "table", "floor", "surface", "free"):
        out.append(f"place {kv['place']!r} (wall, table, floor, surface or free)")
    if "ground" in kv:
        try:
            if not 0 <= float(kv["ground"]) <= 0.9:
                out.append(f"ground {kv['ground']} (0 to 0.9 of the height, from the bottom edge)")
        except ValueError:
            out.append(f"ground {kv['ground']!r} is not a number")
    if kv.get("scene", "panel") not in ("panel", "room"):
        out.append(f"scene {kv['scene']!r} (panel or room)")
    if "frame" in kv and kv["frame"] not in FRAMES:
        out.append(f"frame {kv['frame']!r} (one of {', '.join(sorted(FRAMES))})")
    if "width" in kv:
        try:
            if not 0.05 <= float(kv["width"]) <= 5:
                out.append("width outside 0.05..5 m")
        except ValueError:
            out.append(f"width {kv['width']!r} is not a number")
    return out


def check(paths):
    failed = 0
    for path in rc_files(paths):
        name = os.path.basename(path)
        data = open(path, "rb").read()
        issues = []
        if not NAME.match(name):
            issues.append("file name (letters, digits, '.', '_', '-'; ending .rc)")
        if len(data) > MAX_BYTES:
            issues.append(f"{len(data)} bytes (at most {MAX_BYTES})")
        vr = vr_string(data)
        if vr is None:
            print(f"{name}: no vr string (defaults: 2D, titled from its file name)")
        else:
            kv = parse(vr)
            issues += problems(kv)
            print(f"{name}: " + "; ".join(f"{k}={v}" for k, v in kv.items()))
        for i in issues:
            print(f"  PROBLEM: {i}")
        failed += bool(issues)
    if failed:
        sys.exit(f"{failed} document(s) with problems")


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "manifest" and len(sys.argv) == 2:
        manifest()
    elif len(sys.argv) >= 2 and sys.argv[1] == "check":
        check(sys.argv[2:])
    else:
        sys.exit(__doc__)
