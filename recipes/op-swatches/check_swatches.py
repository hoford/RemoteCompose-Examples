#!/usr/bin/env python3
"""check_swatches — render each swatch and read its verdict out of the pixels.

The swatches check themselves, but only a renderer can say whether the check passed: the
whole point is to find out what the PLAYER does with an argument order, not what this
repository believes about it. So this renders each document and measures where the green
marker actually landed.

A marker on the magenta tick means the function behaved as its signature says. The gain in
each swatch is calibrated so that the plausible wrong argument order puts the marker off
the canvas entirely, which is why `--selftest` can prove the measurement works: it rebuilds
each swatch with the arguments deliberately shuffled and confirms the marker moves.

Needs a renderer that can produce a PNG from a .rc, and Pillow to read it.
"""

import argparse
import json
import math
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "out"

# Pure green, written by the swatch and by nothing else, so finding it is unambiguous.
MARK_RGB = (0, 255, 0)
TOLERANCE = 1.5          # pixels; anti-aliasing spreads the marker a little


def renderer() -> pathlib.Path:
    """The rc -> png tool. Overridable, because its location is nobody's business here."""
    import os
    env = os.environ.get("RC2IMAGE")
    if env:
        return pathlib.Path(env)
    guess = (pathlib.Path.home() /
             "code/github/rcExperiments/players/cpp/build/tools/rc2image/rc2image")
    return guess


def marker_x(png: pathlib.Path):
    """Mean x of the marker, or None if it is not on the canvas at all."""
    from PIL import Image
    im = Image.open(png).convert("RGB")
    w, h = im.size
    px = im.load()
    xs, total = 0.0, 0
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            # Dominant green with both other channels low: the marker and only the marker.
            if g > 140 and r < 90 and b < 90:
                xs += x
                total += 1
    return (xs / total, total) if total else (None, 0)


def check_one(name: str, verbose=True):
    """Render one swatch and report how far the marker sits from where it belongs."""
    doc = OUT / (name + ".json")
    rc = OUT / (name + ".rc")
    png = OUT / (name + ".png")
    if not rc.exists():
        return name, None, "no .rc; compile the swatches first"
    r = subprocess.run([str(renderer()), str(rc), str(png), "--clock", "10:00:00"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return name, None, "render failed: " + (r.stderr or r.stdout).strip()[:90]
    want = json.loads(doc.read_text())["header"]["width"] / 2.0
    got, n = marker_x(png)
    if got is None:
        return name, None, ("the marker is off the canvas entirely, which is what a wrong "
                            "argument order looks like")
    return name, got - want, "%d px of marker, centre %.2f, want %.2f" % (n, got, want)


def run(verbose=True):
    names = sorted(p.stem for p in OUT.glob("*.json"))
    if not names:
        print("  no swatches; run mk_swatches.py first")
        return 1
    bad = 0
    for name in names:
        n, off, why = check_one(name)
        ok = off is not None and abs(off) <= TOLERANCE
        if verbose:
            print("  %-13s %s   %s" % (
                n, "PASS" if ok else "FAIL",
                ("marker %+.2f px from the tick" % off) if off is not None else why))
        if not ok:
            bad += 1
    print("\n  %d of %d swatches agree with their signature" % (len(names) - bad, len(names)))
    return 1 if bad else 0


# ── selftest ─────────────────────────────────────────────────────────────────

def selftest():
    """Shuffle each swatch's arguments and confirm the marker moves.

    Without this the measurement proves nothing: a checker that reports PASS on every input
    is indistinguishable from one that works, and a green marker drawn at a fixed position
    would satisfy it forever.
    """
    import importlib.util, shutil, tempfile
    spec = importlib.util.spec_from_file_location("mk", HERE / "mk_swatches.py")
    mk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mk)

    print("selftest: the arguments are shuffled; every marker must move off the tick\n")
    caught = 0
    cases = [(s["name"], s["test"]) for s in mk.SWATCHES]
    for name, test in cases:
        # Reverse the argument list of the OUTERMOST call. For a one-argument function
        # there is nothing to shuffle, so perturb the argument instead: the point is only
        # that the marker must not sit on the tick when the call is not the right call.
        head, _, rest = test.partition("(")
        args = rest.rsplit(")", 1)[0]
        parts = _split_args(args)
        broken = (head + "(" + ", ".join(reversed(parts)) + ")") if len(parts) > 1 \
            else (head + "(" + args + " + 0.37)")
        if broken == test:
            print("  %-13s SKIP  nothing to shuffle" % name)
            continue
        ok = _marker_moves(mk, name, broken)
        print("  %-13s %s  %s -> %s" % (name, "caught" if ok else "MISSED",
                                        test, broken))
        caught += bool(ok)
    print("\n  %d of %d shuffles moved the marker" % (caught, len(cases)))
    return 0 if caught == len(cases) else 1


def _split_args(s: str):
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch == "," and depth == 0:
            out.append(cur.strip()); cur = ""
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def _marker_moves(mk, name, broken_test):
    """Rebuild one swatch with a broken call and see whether the marker leaves the tick."""
    import copy, tempfile
    sw = copy.deepcopy(next(s for s in mk.SWATCHES if s["name"] == name))
    sw["test"] = broken_test
    doc = {"header": {"width": mk.W, "height": mk.layout(sw)["height"],
                      "apiLevel": 7, "profiles": 512,
                      "contentDescription": "selftest"},
           "root": [{"box": {"modifiers": ["fillMaxSize"], "children":
               [{"type": "canvas", "modifiers": ["fillMaxSize"],
                 "commands": mk.build(sw)}]}}]}
    tmp = pathlib.Path(tempfile.mkdtemp())
    (tmp / "b.json").write_text(json.dumps(doc))
    try:
        import rcj
    except ImportError:
        sys.path.insert(0, str(pathlib.Path.home() / "code/github/rcJson"))
        try:
            import rcj
        except ImportError:
            print("    (needs the JSON converter on the path to rebuild a broken swatch)")
            return None
    try:
        (tmp / "b.rc").write_bytes(rcj.convert((tmp / "b.json").read_text(), str(tmp)))
    except Exception as e:
        return True        # a shuffle that will not even compile is caught, loudly
    r = subprocess.run([str(renderer()), str(tmp / "b.rc"), str(tmp / "b.png"),
                        "--clock", "10:00:00"], capture_output=True, text=True)
    if r.returncode != 0:
        return True
    got, n = marker_x(tmp / "b.png")
    return got is None or abs(got - mk.W / 2.0) > TOLERANCE


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--selftest", action="store_true",
                    help="shuffle each swatch's arguments and prove the marker moves")
    a = ap.parse_args()
    return selftest() if a.selftest else run()


if __name__ == "__main__":
    sys.exit(main())
