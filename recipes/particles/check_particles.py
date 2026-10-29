#!/usr/bin/env python3
"""check_particles — replay a particle document frame by frame and test what it does.

A single-frame renderer cannot check any of this. Particles advance once per PAINT, and
`rc2image` paints once, so every still of a particle document shows frame one and nothing
else. The ball sits exactly where it was seeded and the picture looks fine.

So this is a simulator. It reads the shipped JSON, pulls out the particle system, and runs
it with the semantics taken from the engine:

  * `particlesLoop` evaluates one equation per variable, IN ORDER, assigning as it goes —
    so equation j sees variables 0..j-1 already holding their NEW values. This is the
    single most surprising thing about the API and the easiest to write a plausible bug
    around: a reflection whose second component is computed from a velocity the first
    component just overwrote.
  * each `particlesComparison` then runs in document order; where `condition` is above
    zero, every variable is replaced from `then1`, again sequentially.
  * `restart`, if present, is evaluated after the equations and re-seeds the particle.

What it then asserts is behaviour rather than shape: the ball stays inside its table, it
actually bounces, it neither gains energy without bound nor grinds to a halt, and nothing
becomes NaN. For breakout it also checks that bricks are destroyed and never come back.

This tests the DOCUMENT. It cannot test the player — for that the document has to run on
one, and the two players and the engine have already been shown to disagree about an
operator this very week.
"""

import argparse
import importlib.util
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "out"

_e = importlib.util.spec_from_file_location("expr", HERE / "expr.py")
E = importlib.util.module_from_spec(_e)
_e.loader.exec_module(E)


# ── reading the document ─────────────────────────────────────────────────────

def commands(doc):
    return doc["root"][0]["box"]["children"][0]["commands"]


def find(node, key, out):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key:
                out.append(v)
            find(v, key, out)
    elif isinstance(node, list):
        for v in node:
            find(v, key, out)
    return out


def system(doc):
    create = find(doc, "createParticles", [])
    loop = find(doc, "particlesLoop", [])
    comps = find(doc, "particlesComparison", [])
    if not create or not loop:
        raise SystemExit("no particle system in this document")
    return create[0], loop[0], comps


# ── the simulator ────────────────────────────────────────────────────────────

class Sim:
    """One particle system, stepped the way the engine steps it."""

    def __init__(self, create, loop, comps):
        self.names = [str(v) for v in create["variables"]]
        self.idx = {n: i for i, n in enumerate(self.names)}
        self.loop = loop["equations"]
        self.comps = comps
        if len(self.loop) != len(self.names):
            raise SystemExit("particlesLoop has %d equations for %d variables"
                             % (len(self.loop), len(self.names)))
        self.particles = [[self._eval(str(v), None) for v in create["initialValues"]]
                          for _ in range(int(create["count"]))]

    def _eval(self, expr, p):
        env = {} if p is None else {n: p[i] for i, n in enumerate(self.names)}
        return E.evaluate(expr, env, 0.0)

    def step(self):
        """One painted frame: the loop, then every comparison in document order."""
        hits = []
        for p in self.particles:
            # SEQUENTIAL. Each assignment is visible to the equations after it, which is
            # why the order of `variables` is part of the physics and not a formality.
            for j, eq in enumerate(self.loop):
                p[j] = self._eval(eq, p)
        for ci, c in enumerate(self.comps):
            then = c.get("then1")
            cond = c.get("condition")
            if then is None or cond is None:
                continue
            for p in self.particles:
                if self._eval(cond, p) > 0:
                    for j, eq in enumerate(then):
                        p[j] = self._eval(eq, p)
                    hits.append(ci)
        return hits

    def var(self, name, i=0):
        return self.particles[i][self.idx[name]]


# ── the checks ───────────────────────────────────────────────────────────────

def run(name, frames=4000, verbose=True):
    doc = json.loads((OUT / (name + ".json")).read_text())
    return name, assess(Sim(*system(doc)), doc["header"]["width"],
                        doc["header"]["height"], frames, verbose, name)


def assess(sim, w, h, frames=4000, verbose=True, name=""):
    """Run a system and report what is wrong with its behaviour."""
    bounces, out_of_bounds, worst_speed, stalled = 0, 0, 0.0, 0
    touching = 0
    xs, ys = [], []
    for f in range(frames):
        hits = sim.step()
        bounces += len(hits)
        touching += bool(hits)
        px, py = sim.var("px"), sim.var("py")
        if any(math.isnan(v) or math.isinf(v) for v in sim.particles[0]):
            return name, ["a particle variable became NaN or infinite at frame %d" % f]
        xs.append(px)
        ys.append(py)
        if not (-20 <= px <= w + 20 and -20 <= py <= h + 20):
            out_of_bounds += 1
        sp = math.hypot(sim.var("vx"), sim.var("vy"))
        worst_speed = max(worst_speed, sp)
        if sp < 0.05:
            stalled += 1

    fails = []
    if out_of_bounds:
        fails.append("the ball left the table on %d of %d frames: a surface is not "
                     "catching it" % (out_of_bounds, frames))
    if bounces < frames // 200:
        fails.append("only %d bounces in %d frames: the ball is not meeting anything"
                     % (bounces, frames))
    if worst_speed > 40:
        fails.append("speed reached %.1f px/frame: the bounce is adding energy, which "
                     "usually means a reflection computed from an already-updated "
                     "velocity" % worst_speed)
    if stalled > frames // 4:
        fails.append("the ball was essentially stationary on %d frames" % stalled)
    # A bounce that does not turn the ball around leaves it in permanent contact: the
    # condition fires, the position is snapped back to the surface, and it fires again
    # next frame forever. It never leaves the table and it keeps moving, so nothing above
    # notices — the ball is simply pinned, which is what a reflection that does not
    # reflect looks like.
    if touching > frames * 0.5:
        fails.append("a surface was in contact on %d of %d frames: the ball is pinned "
                     "against it rather than bouncing off it" % (touching, frames))
    if max(xs) - min(xs) < w * 0.2 or max(ys) - min(ys) < h * 0.2:
        fails.append("the ball only explored %.0fx%.0f px of a %dx%d table"
                     % (max(xs) - min(xs), max(ys) - min(ys), w, h))

    if verbose:
        print("  %-10s %d frames, %d bounces, peak speed %.2f px/frame"
              % (name, frames, bounces, worst_speed))
        print("  %-10s explored x %.0f..%.0f, y %.0f..%.0f"
              % ("", min(xs), max(xs), min(ys), max(ys)))

    # breakout only: bricks must fall, and stay fallen
    flags = [n for n in sim.names if n.startswith("b") and n[1:].isdigit()]
    if flags:
        left = sum(1 for n in flags if sim.var(n) > 0.5)
        if verbose:
            print("  %-10s %d of %d bricks destroyed" % ("", len(flags) - left, len(flags)))
        if left == len(flags):
            fails.append("no brick was destroyed in %d frames" % frames)
        if any(sim.var(n) not in (0.0, 1.0) for n in flags):
            fails.append("a brick flag is neither 0 nor 1; it is being written with "
                         "something other than its own value")
    return fails


def selftest():
    """Break each document on purpose and confirm the simulator notices.

    The one that matters is the sequential-update rule. Reorder the variables so the
    velocity reflection reads a component that has already been overwritten and the
    physics goes wrong in a way no still frame would show.
    """
    import copy
    print("selftest: the simulator must fail on a document that is physically wrong\n")
    cases = []

    doc = json.loads((OUT / "pinball.json").read_text())
    create, loop, comps = system(doc)

    def sim_of(create, loop, comps):
        return Sim(create, loop, comps)

    # 1 — remove every bounce. The ball must then leave the table.
    c2 = copy.deepcopy(comps)
    for c in c2:
        c["condition"] = "0"
    cases.append(("no surface ever triggers", create, loop, c2))

    # 2 — reflect without flipping: the ball passes straight through.
    c3 = copy.deepcopy(comps)
    for c in c3:
        t = c.get("then1")
        if t:
            c["then1"] = list(t)
            c["then1"][3] = "vx"
            c["then1"][4] = "vy"
    cases.append(("the bounce does not change the velocity", create, loop, c3))

    # 3 — the sequential-update trap, written as the obvious-looking mistake.
    c4 = copy.deepcopy(comps)
    for c in c4:
        t = c.get("then1")
        if t and len(t) > 4:
            c["then1"] = list(t)
            # recompute the normal component AFTER vx has been overwritten
            c["then1"][4] = t[4].replace("vn", "(vx * 0.0 + vy * 1.0)")
    cases.append(("vy reflected from an already-updated vx", create, loop, c4))

    bad = 0
    for label, cr, lp, cp in cases:
        # The REAL checks, not a weaker stand-in. A selftest that invents its own
        # criterion tests the criterion; this one has to fail the same assertions the
        # shipped document passes, or it is not evidence of anything. The first version
        # asked "did the velocity change", which gravity makes true every frame, and duly
        # reported a document whose bounces did nothing as healthy.
        try:
            fails = assess(sim_of(cr, lp, cp), 400, 560, frames=900, verbose=False)
        except Exception:
            fails = ["raised"]
        print("  %-42s %s" % (label, "caught" if fails else "MISSED"))
        if fails:
            print("      %s" % fails[0][:92])
        bad += not fails
    print("\n  %d of %d breaks caught" % (len(cases) - bad, len(cases)))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--frames", type=int, default=4000)
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    bad = 0
    for name in ("pinball", "breakout"):
        if not (OUT / (name + ".json")).exists():
            continue
        n, fails = run(name, a.frames)
        for f in fails:
            print("    FAIL  %s" % f)
        bad += bool(fails)
        print()
    print("  %s" % ("every document behaves" if not bad else "%d document(s) failed" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
