#!/usr/bin/env python3
"""pinball — one particle, and surfaces defined by two coordinates each.

The smallest thing that exercises the whole particle API honestly: a single ball, a table
made of line segments, and a bounce off each. Every surface is two endpoints; everything
else about it — normal, length, the reflection — is derived.

HOW A BOUNCE IS WRITTEN. `particlesComparison` walks the particles and, for each one whose
`condition` evaluates above zero, replaces EVERY particle variable from `then1` and runs
its child commands. That is the whole mechanism, and it is enough for a bounce:

    condition   is the ball touching this surface, moving into it, and within its span
    then1       the same ball with its velocity reflected: v - 2(v.n)n

One comparison per surface. They run in order, so a ball in a corner is handled by the
first surface that claims it and the second sees the already-reflected velocity.

THE TOKEN BUDGET IS WHAT SHAPES THIS. Every expression is capped at 32 RPN tokens by the
reader — not the writer, so an over-long one builds, renders on a desktop, and fails to
load on a device. Written inline, the test for an arbitrary-angle segment costs 46:

    step(r, |d|)           d = px*nx + py*ny - c        12
    step(0, v.n)           vn = vx*nx + vy*ny            9
    step(s, 0)             s = px*ux + py*uy - c2       11
    step(L, s)                                          11
    three multiplies                                     3

Precomputing `d` and `s` as PARTICLE VARIABLES in the loop — nine tokens each, and they
have to be computed every frame anyway — brings the same test down to 22. That is the
trick this file is really about: two variables per surface buy the surface back into
budget, and the budget is what decides how a physics step gets written here.
"""

import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "out"

W, H = 400, 560

BG = "#FF0A0E16"
WALL = "#FF5C8CB0"
WALL_HOT = "#FF8FD4FF"
BALL = "#FFFFE9A8"
TRAIL = "#30FFE9A8"
LABEL = "#FF42647D"

R = 7.0                     # ball radius
GRAVITY = 0.16
# Drag, and it is not a free parameter. A discrete step cannot catch a wall it jumps
# over in one frame, so the terminal velocity has to stay under the ball's radius:
# v_term = GRAVITY * DAMP / (1 - DAMP), which is 6.0 px/frame here against a radius of 7.
# At 0.992 it was 19.8 and the ball fell straight through the table.
DAMP = 0.974

# ── the table ────────────────────────────────────────────────────────────────
#
# Each surface is exactly what the brief asks for: two coordinates. The normal points at
# the side the ball is allowed to be on, which is the only thing a pair of endpoints does
# not say by itself, so it is taken from the winding and checked below.

SURFACES = [
    # the box
    ((12, 12), (12, 548)),            # left
    ((388, 548), (388, 12)),          # right
    ((388, 12), (12, 12)),            # top
    ((12, 548), (388, 548)),          # bottom
    # angled deflectors, the reason a pinball table is not a box
    ((12, 300), (150, 392)),
    ((388, 300), (250, 392)),
    ((150, 150), (250, 150)),
    ((12, 470), (120, 548)),
    ((388, 470), (280, 548)),
]


INSIDE = (200.0, 280.0)     # any point the ball is meant to stay on the near side of


def geometry(a, b):
    """Normal, unit-along, and length for a surface given as two coordinates.

    TWO COORDINATES DO NOT SAY WHICH SIDE IS INSIDE. The perpendicular is determined up to
    a sign, and the sign is the whole bounce: the hit test asks whether the ball is moving
    INTO the surface, so a normal pointing the wrong way means the test is true exactly
    when the ball is leaving and false when it arrives. Relying on winding order looked
    fine and silently gave outward normals for the whole box — the ball fell through the
    floor without one bounce. So the sign is taken from a point known to be inside.
    """
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L = math.hypot(dx, dy)
    ux, uy = dx / L, dy / L
    nx, ny = -uy, ux
    if nx * (INSIDE[0] - ax) + ny * (INSIDE[1] - ay) < 0:
        nx, ny = -nx, -ny
    return dict(ax=ax, ay=ay, bx=bx, by=by, nx=nx, ny=ny, ux=ux, uy=uy, L=L,
                c=ax * nx + ay * ny, cs=ax * ux + ay * uy)


def build():
    S = [geometry(a, b) for a, b in SURFACES]

    # ── particle variables ───────────────────────────────────────────────────
    #
    # px, py, vx, vy are the ball. After them, two per surface: the signed distance to it
    # and the distance along it. They exist to keep each bounce test inside 32 tokens.
    # ORDER MATTERS, and not in the way it looks. Equations are applied SEQUENTIALLY:
    # equation j is evaluated with variables 0..j-1 already holding their NEW values. So
    # `vn`, the velocity's component along the surface normal, is declared BEFORE vx and
    # vy and computed first — written after them, the reflection of vy would be computed
    # from the vx that had just been overwritten, which bounces plausibly and wrongly.
    names = ["px", "py", "vn", "vx", "vy"]
    inits = ["200", "90", "0", "2.6", "0"]
    for i, s in enumerate(S):
        names += ["d%d" % i, "s%d" % i]
        inits += ["0", "0"]

    def dist(i):
        s = S[i]
        return "px * %.6f + py * %.6f - %.4f" % (s["nx"], s["ny"], s["c"])

    def along(i):
        s = S[i]
        return "px * %.6f + py * %.6f - %.4f" % (s["ux"], s["uy"], s["cs"])

    # ── the frame equation, one per variable, in order ───────────────────────
    eqs = ["px + vx",
           "py + vy",
           "vn",
           "vx * %.4f" % DAMP,
           "(vy + %.4f) * %.4f" % (GRAVITY, DAMP)]
    for i in range(len(S)):
        eqs += [dist(i), along(i)]

    cmds = [{"paint": {"ops": [{"color": BG}, {"style": "fill"}]}},
            {"drawRect": {"left": 0, "top": 0, "right": W, "bottom": H}}]

    cmds += [{"rem": "impulse runs once: it seeds the particle system."},
             {"impulse": {"duration": 1000000, "start": 0, "commands": [
                 {"createParticles": {"id": "ball", "variables": names,
                                      "initialValues": inits, "count": 1}}]}}]

    body = []

    # The surfaces, drawn from the same two coordinates the physics uses. Drawing them
    # from a second copy of the numbers is how a diagram and its mechanism drift apart.
    body.append({"paint": {"ops": [{"color": WALL}, {"style": "stroke"}, {"width": 2.0}]}})
    for s in S:
        body.append({"drawPath": {"path": "M %.1f %.1f L %.1f %.1f"
                                  % (s["ax"], s["ay"], s["bx"], s["by"])}})

    # ── advance, then bounce ─────────────────────────────────────────────────
    body.append({"rem": "particlesLoop: one equation per variable, every frame."})
    body.append({"particlesLoop": {
        "system": "@ball", "equations": eqs,
        "commands": [
            {"paint": {"ops": [{"color": TRAIL}, {"style": "fill"}]}},
            {"drawCircle": {"cx": "px", "cy": "py", "radius": R * 1.9}},
            {"paint": {"ops": [{"color": BALL}, {"style": "fill"}]}},
            {"drawCircle": {"cx": "px", "cy": "py", "radius": R}}]}})

    for i, s in enumerate(S):
        d, sv = "d%d" % i, "s%d" % i
        vn = "vx * %.6f + vy * %.6f" % (s["nx"], s["ny"])
        # touching, moving INTO the surface, and between the two endpoints
        cond = ("step(%.2f, abs(%s)) * step(0, %s) * step(%s, 0) * step(%.3f, %s)"
                % (R, d, vn, sv, s["L"], sv))
        # v - 2(v.n)n, and nudge the ball back out so it cannot stick to the surface
        then = ["px + %.6f * (%.2f - abs(%s))" % (s["nx"], R, d),
                "py + %.6f * (%.2f - abs(%s))" % (s["ny"], R, d),
                vn,                                   # computed before either velocity
                "vx - %.6f * vn" % (2 * s["nx"]),
                "vy - %.6f * vn" % (2 * s["ny"])]
        for j in range(len(S)):
            then += ["d%d" % j, "s%d" % j]
        body.append({"rem": "surface %d: (%g,%g)-(%g,%g)"
                     % (i, s["ax"], s["ay"], s["bx"], s["by"])})
        body.append({"particlesComparison": {
            "systemId": "@ball", "flags": 0, "min": -1, "max": -1,
            "condition": cond, "then1": then,
            "commands": [
                {"paint": {"ops": [{"color": WALL_HOT}, {"style": "stroke"},
                                   {"width": 3.0}]}},
                {"drawPath": {"path": "M %.1f %.1f L %.1f %.1f"
                              % (s["ax"], s["ay"], s["bx"], s["by"])}}]}})

    cmds += [{"rem": "impulseProcess runs every frame for the duration."},
             {"impulseProcess": {"commands": body}}]

    # ── what keeps the frames coming ─────────────────────────────────────────
    #
    # A particle system does not animate by itself: its state lives in the system, not in
    # any variable the player is watching, so nothing tells it another frame is wanted.
    # This is the first of the two ways to ask — an expression that reads the clock changes
    # every frame, and the player repaints because a value it watches moved. The bar is
    # real and visible so the mechanism is not hidden in an invisible element; `breakout`
    # shows the other way, which is to say so outright with wakeIn.
    cmds += [{"rem": "the clock drives the repaint: continuousSec() changes every frame."},
             {"paint": {"ops": [{"color": WALL}, {"style": "fill"}, {"alpha": 0.5}]}},
             {"drawRect": {"left": 12, "top": H - 7,
                           "right": "12 + 376 * fract(continuousSec() / 4)",
                           "bottom": H - 4}}]

    cmds += [{"paint": {"ops": [{"color": LABEL}, {"style": "fill"},
                                {"textSize": 11.0}]}},
             {"drawTextAnchored": {"text": "PINBALL  ·  one particle, %d surfaces of two "
                                           "coordinates  ·  driven by continuousSec()"
                                           % len(S),
                                   "x": 14, "y": H - 14, "panX": -1.0, "panY": 0.0,
                                   "flags": 0}}]
    return cmds, S


def main():
    OUT.mkdir(exist_ok=True)
    cmds, S = build()
    doc = {"header": {"width": W, "height": H, "apiLevel": 7, "profiles": 512,
                      "contentDescription":
                          "A pinball table built from a single particle and nine "
                          "surfaces, each defined by two coordinates. The ball falls "
                          "under gravity and reflects off every surface it meets; a "
                          "surface lights up on the frame it is struck. #particles "
                          "#physics #game"},
           "root": [{"box": {"modifiers": ["fillMaxSize"], "children":
               [{"type": "canvas", "modifiers": ["fillMaxSize"], "commands": cmds}]}}]}
    (OUT / "pinball.json").write_text(json.dumps(doc, indent=1) + "\n")
    print("wrote", OUT / "pinball.json")
    print("  %d surfaces, %d particle variables" % (len(S), 4 + 2 * len(S)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
