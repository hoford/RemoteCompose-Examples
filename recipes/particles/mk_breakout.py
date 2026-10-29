#!/usr/bin/env python3
"""breakout — a ball, four walls, and bricks that go out when you hit them.

The second half of the particle story. Pinball shows a bounce; this shows STATE: something
the document remembers and changes, which is the part a drawing cannot fake.

WHERE THE BRICKS LIVE, and why it is not where you would expect. The obvious design is a
second particle system — one particle per brick — and then ask `particlesComparison` to
test the ball against it. That is not possible. The comparison walks ONE system, and its
pairwise form, which compares particles with each other, is reachable only by marking an
expression with CMD1/CMD2 selectors that the JSON layer has no spelling for. From JSON,
`particlesComparison` tests a particle against values that are constant for the frame.

So the bricks are constants in the condition, and the only thing that varies — whether a
brick is still there — is a per-brick variable carried ON THE BALL. Fifteen bricks, fifteen
flags, one for each, and the hit that destroys a brick is the same `then1` that reflects
the ball. The limit is 2000 particle variables, so this scales further than it looks.

WHAT KEEPS IT MOVING. A particle system does not animate by itself. Its state lives in the
system, not in a variable the player is watching, so nothing tells the player another frame
is wanted. There are two ways to ask, and this file uses the second:

    read the clock      an expression containing continuousSec() changes every frame, and
                        the player repaints because a value it watches moved. `pinball.py`
                        does this.
    wakeIn              say so directly: paint again in N seconds. One command inside
                        impulseProcess, and the only one of the two that says what it means.

Without one of them the document draws its first frame and stops, which looks exactly like
a physics bug and is not one.
"""

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "out"

W, H = 420, 520

BG = "#FF0A0E16"
WALL = "#FF3F6880"
BALL = "#FFFFE9A8"
BRICK = "#FF59C9E8"
BRICK_HOT = "#FFFFFFFF"
LABEL = "#FF42647D"

R = 7.0
SPEED = 3.2
FPS = 0.016                 # what wakeIn asks for: about sixty frames a second

MARGIN = 14.0
COLS, ROWS = 5, 3
BRICK_TOP = 90.0
BRICK_W = (W - 2 * MARGIN) / COLS
BRICK_H = 26.0
BRICK_GAP = 3.0


def bricks():
    out = []
    for r in range(ROWS):
        for c in range(COLS):
            x0 = MARGIN + c * BRICK_W + BRICK_GAP
            y0 = BRICK_TOP + r * (BRICK_H + BRICK_GAP)
            out.append((x0, y0, x0 + BRICK_W - 2 * BRICK_GAP, y0 + BRICK_H))
    return out


def build():
    B = bricks()

    # px, py, vx, vy, then one flag per brick: 1 while it is there, 0 once it is not.
    names = ["px", "py", "vx", "vy"] + ["b%d" % i for i in range(len(B))]
    inits = ["%.1f" % (W / 2), "%.1f" % (H - 120), "%.3f" % SPEED, "%.3f" % -SPEED] \
        + ["1"] * len(B)

    # Every equation is evaluated with the variables before it ALREADY updated, so px must
    # come before vx or it would step by the new velocity. Here the velocities pass through
    # untouched and only the comparisons change them.
    eqs = ["px + vx", "py + vy", "vx", "vy"] + ["b%d" % i for i in range(len(B))]
    passthru = ["b%d" % i for i in range(len(B))]

    cmds = [{"paint": {"ops": [{"color": BG}, {"style": "fill"}]}},
            {"drawRect": {"left": 0, "top": 0, "right": W, "bottom": H}}]

    cmds += [{"rem": "impulse: runs once, seeds the system."},
             {"impulse": {"duration": 1000000, "start": 0, "commands": [
                 {"createParticles": {"id": "game", "variables": names,
                                      "initialValues": inits, "count": 1}}]}}]

    body = []

    body.append({"paint": {"ops": [{"color": WALL}, {"style": "stroke"}, {"width": 2.0}]}})
    body.append({"drawRect": {"left": MARGIN, "top": MARGIN,
                              "right": W - MARGIN, "bottom": H - MARGIN}})

    # ── the bricks, drawn from the ball's own flags ──────────────────────────
    #
    # alpha takes an expression, so the flag IS the visibility. A destroyed brick is not
    # removed from the document; it is drawn at zero alpha, which is the only kind of
    # "removal" a document with no control flow has.
    body.append({"rem": "a brick's alpha is its flag: 1 while it stands, 0 once hit."})
    body.append({"particlesLoop": {
        "system": "@game", "equations": eqs,
        "commands": (
            [c for i, (x0, y0, x1, y1) in enumerate(B) for c in (
                {"paint": {"ops": [{"color": BRICK}, {"style": "fill"},
                                   {"alpha": "b%d" % i}]}},
                {"drawRect": {"left": x0, "top": y0, "right": x1, "bottom": y1}})]
            + [{"paint": {"ops": [{"color": BALL}, {"style": "fill"}]}},
               {"drawCircle": {"cx": "px", "cy": "py", "radius": R}}])}})

    def compare(cond, then, extra=None):
        body.append({"particlesComparison": {
            "systemId": "@game", "flags": 0, "min": -1, "max": -1,
            "condition": cond, "then1": then, "commands": extra or []}})

    # ── the four walls ───────────────────────────────────────────────────────
    #
    # Axis aligned, so no normal is needed and no helper variable either: the reflection is
    # a sign flip on one component. "touching AND moving into it" is two step() terms.
    L, Rt = MARGIN + R, W - MARGIN - R
    T, Bm = MARGIN + R, H - MARGIN - R
    for cond, then in (
        ("step(%.2f, px) * step(0, vx)" % L,
         ["%.2f" % L, "py", "abs(vx)", "vy"]),
        ("step(px, %.2f) * step(vx, 0)" % Rt,
         ["%.2f" % Rt, "py", "0 - abs(vx)", "vy"]),
        ("step(%.2f, py) * step(0, vy)" % T,
         ["px", "%.2f" % T, "vx", "abs(vy)"]),
        ("step(py, %.2f) * step(vy, 0)" % Bm,
         ["px", "%.2f" % Bm, "vx", "0 - abs(vy)"]),
    ):
        compare(cond, then + passthru)

    # ── the bricks ───────────────────────────────────────────────────────────
    #
    # The ball inside the brick's box, and the brick still standing. Bricks are wide and
    # short, so a hit is overwhelmingly from above or below and the bounce flips vy; a
    # proper breakout would compare the two overlaps to decide, which does not fit in
    # 32 tokens alongside the rest. Said here rather than left to be discovered.
    for i, (x0, y0, x1, y1) in enumerate(B):
        flag = "b%d" % i
        cond = ("%s * step(px, %.1f) * step(%.1f, px) * step(py, %.1f) * step(%.1f, py)"
                % (flag, x0 - R, x1 + R, y0 - R, y1 + R))
        then = ["px", "py", "vx",
                "ifElse(abs(vy), 0 - abs(vy), %.1f - py)" % ((y0 + y1) / 2)]
        then += ["0" if j == i else "b%d" % j for j in range(len(B))]
        body.append({"rem": "brick %d: hit flips vy and clears its flag" % i})
        compare(cond, then,
                [{"paint": {"ops": [{"color": BRICK_HOT}, {"style": "fill"}]}},
                 {"drawRect": {"left": x0, "top": y0, "right": x1, "bottom": y1}}])

    # ── what keeps the frames coming ─────────────────────────────────────────
    body.append({"rem": "wakeIn: ask the player for another frame. Without this or a "
                        "clock-reading expression the document draws once and stops."})
    body.append({"wakeIn": {"seconds": FPS}})

    cmds.append({"impulseProcess": {"commands": body}})

    cmds += [{"paint": {"ops": [{"color": LABEL}, {"style": "fill"},
                                {"textSize": 11.0}]}},
             {"drawTextAnchored": {
                 "text": "BRICK OUT  ·  %d bricks, one flag each, carried on the ball  ·  "
                         "driven by wakeIn" % len(B),
                 "x": 14, "y": H - 4, "panX": -1.0, "panY": 0.0, "flags": 0}}]
    return cmds, B


def main():
    OUT.mkdir(exist_ok=True)
    cmds, B = build()
    doc = {"header": {"width": W, "height": H, "apiLevel": 7, "profiles": 512,
                      "contentDescription":
                          "A breakout game drawn with one particle: a ball bouncing off "
                          "four walls and fifteen bricks, each brick going out as it is "
                          "struck. The bricks' state is carried as one flag per brick on "
                          "the ball itself, because the comparison operator can only test "
                          "a particle against values constant for the frame. #particles "
                          "#physics #game"},
           "root": [{"box": {"modifiers": ["fillMaxSize"], "children":
               [{"type": "canvas", "modifiers": ["fillMaxSize"], "commands": cmds}]}}]}
    (OUT / "breakout.json").write_text(json.dumps(doc, indent=1) + "\n")
    print("wrote", OUT / "breakout.json")
    print("  %d bricks, %d particle variables" % (len(B), 4 + len(B)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
