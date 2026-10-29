#!/usr/bin/env python3
"""op-swatches — one minimal document per expression function that had no example.

The index reported eleven functions used nowhere in the corpus. A function with no example
is a function nobody can copy, and three of them carry documented argument-order traps —
the mistakes that still compile and still render.

EACH SWATCH SAYS WHAT IT SHOWS AND SHOWS ITS WORKING. Three numbers appear on every one:

    want    what the function should return, worked out away from the player
    got     what the player actually returned, printed with textFromFloat
    marker  a dot drawn at (got - want), magnified, against a fixed tick

The first two you read. The third is for `check_swatches.py`, which renders the document
and measures where the dot landed, so the claim is tested against the real player rather
than against this file's opinion. The gain is set per swatch so the plausible WRONG
argument order throws the dot clean off the canvas.

The first version of this drew only the marker, and the honest feedback was "I am not sure
what I am supposed to see" — which was exactly right. A verdict you have to infer from the
position of an unlabelled dot is not a verdict. Printing the number was always possible;
textFromFloat has been there the whole time.

Four functions get no swatch, recorded rather than quietly skipped because "nobody has
written one" and "nobody CAN write one" are different answers:

  spline      an alias — the same opcode as arraySpline, which the corpus does exercise,
              so its gap was a naming artifact.
  seed        no opcode in this converter.
  seed_2arg
  splineLoop  needs a float array, which needs dynamicFloatArray, which this converter does
              not implement. addDataList looks like the way in and is not: it builds a list
              of TEXT ids for textLookup.
  anim        not written as a call at all — {"value": expr, "anim": seconds}.
"""

import json
import math
import pathlib
import sys
import textwrap

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "out"

W = 440
CX = W / 2.0

# The height is computed per swatch, not fixed. A fixed 250 was fine until smooth_step —
# whose note is the longest, because its argument order is the most surprising — wrapped to
# one more line than the rest and pushed the verdict marker to y=267 on a 250-tall canvas.
# Nothing complained: the marker was simply drawn outside the document, and the checker
# reported "off the canvas entirely", which is also what a wrong argument order looks like.
# Two different faults with one symptom is a good reason not to hard-code a layout.

BG = "#FF0B0E14"
INK = "#FFCFE4F5"
DIM = "#FF6E8EA6"
FAINT = "#FF2E4456"
MARK = "#FF00FF00"        # pure green, and ONLY the marker. check_swatches finds it
                          # by colour, so nothing else may be this exact green
MEASURED = "#FF7FE8A8"    # the printed value: green enough to read as "measured",
                          # far enough from pure that the checker ignores it
TICK = "#FFFF00FF"        # magenta: where it belongs


def text(s, x, y, size=12.0, colour=INK, pan=-1.0):
    return [{"paint": {"ops": [{"color": colour}, {"style": "fill"},
                               {"textSize": size}]}},
            {"drawTextAnchored": {"text": s, "x": x, "y": y,
                                  "panX": pan, "panY": 0.0, "flags": 0}}]


# ── the swatches ─────────────────────────────────────────────────────────────
#
# `test` is the call under test. `ref` recomputes the same number inside the document from
# arithmetic alone, and `expect` is the same number again worked out here in Python. Three
# independent routes to one value: if all three agree the function does what it says.

SWATCHES = [
    dict(name="asin", sig="asin(x)",
         note="Arc sine, in radians. There is no argument order to get wrong, so this is "
              "checked by identity instead: sin(asin(x)) has to give back x.",
         see="The curve is asin over -1..1. The two numbers are sin(asin(0.5)) and 0.5.",
         test="sin(asin(0.5))", ref="0.5", expect=0.5, wrong=None,
         curve="asin(a[0] * 2 - 1)", crange=(-math.pi / 2, math.pi / 2),
         clabel="asin(x) for x in -1..1"),

    dict(name="ceil", sig="ceil(x)",
         note="Rounds UP, towards positive infinity, so ceil(-2.3) is -2 and not -3. The "
              "negative case is the only one that tells rounding-up from rounding-away.",
         see="The staircase steps up at each whole number. The numbers are "
             "ceil(2.3) + ceil(-2.3) and 3 + (-2).",
         test="ceil(2.3) + ceil(-2.3)", ref="3 + (0 - 2)", expect=1.0, wrong=0.0,
         curve="ceil(a[0] * 4 - 2)", crange=(-2, 2), clabel="ceil(x) for x in -2..2"),

    dict(name="lerp", sig="lerp(a, b, t)",
         note="a + (b - a) * t. The blend factor t is the LAST argument, which is the "
              "usual order elsewhere but the opposite of clamp in this same system.",
         see="The line runs from a to b as t goes 0..1. The numbers are lerp(10, 90, 0.25) "
             "and 10 + (90-10)*0.25.",
         test="lerp(10, 90, 0.25)", ref="10 + (90 - 10) * 0.25", expect=30.0,
         wrong=10 + (0.25 - 10) * 90,
         curve="lerp(-1, 1, a[0])", crange=(-1, 1), clabel="lerp(-1, 1, t) for t in 0..1"),

    dict(name="ln", sig="ln(x)",
         note="NATURAL logarithm. log() in this system is base 10, which is the easy one "
              "to reach for by mistake. Checked by identity: exp(ln(x)) gives back x.",
         see="The curve is ln rising steeply out of zero. The numbers are exp(ln(3)) "
             "and 3.",
         test="exp(ln(3))", ref="3", expect=3.0, wrong=None,
         curve="ln(a[0] * 3 + 0.05)", crange=(-3, 1.2), clabel="ln(x) for x just above 0"),

    dict(name="mad", sig="mad(a, b, c)",
         note="a*b + c in one operation. Worth reaching for because the expression budget "
              "is counted in RPN tokens and this spends one where a*b+c spends two.",
         see="The curve is mad(x, x, 0), which is x squared. The numbers are mad(3, 4, 5) "
             "and 3*4 + 5. This swatch is what caught the C++ player computing a + b*c.",
         test="mad(3, 4, 5)", ref="3 * 4 + 5", expect=17.0, wrong=3 + 4 * 5,
         curve="mad(a[0], a[0], 0)", crange=(0, 1), clabel="mad(x, x, 0) = x squared"),

    dict(name="smooth_step", sig="smooth_step(value, max, min)",
         note="An eased 0..1 ramp. THE ARGUMENT ORDER IS BACKWARDS from every other "
              "smoothstep: GLSL, HLSL and WGSL all take smoothstep(edge0, edge1, x) with "
              "the low edge first and the value last. This one takes the value FIRST and "
              "then the HIGH edge before the LOW one.",
         see="The curve is the familiar S, smooth_step(x, 1, 0) over 0..1. The numbers "
             "below use edges 40 and 10 instead, because with edges 1 and 0 you cannot "
             "tell the order is odd — swap those two and this reads 0 instead of 0.5.",
         pre=[("v", "(25 - 10) / (40 - 10)")],
         test="smooth_step(25, 40, 10)", ref="v * v * (3 - 2 * v)", expect=0.5,
         wrong=0.0,
         curve="smooth_step(a[0], 1, 0)", crange=(0, 1),
         clabel="smooth_step(x, 1, 0) for x in 0..1"),

    dict(name="tan", sig="tan(radians)",
         note="Radians, not degrees — as for sin and cos. Checked against sin/cos, which "
              "the corpus uses everywhere.",
         see="The curve is tan over -1..1 radians. The numbers are tan(0.7) and "
             "sin(0.7)/cos(0.7).",
         test="tan(0.7)", ref="sin(0.7) / cos(0.7)", expect=math.tan(0.7), wrong=None,
         curve="tan(a[0] * 2 - 1)", crange=(-1.6, 1.6), clabel="tan(x) for x in -1..1 rad"),
]


def layout(sw):
    """Where every row lands, and therefore how tall the document has to be."""
    note = textwrap.wrap(sw["note"], 74)[:4]
    y = 46 + 13 * len(note)
    top, bot = y + 10, y + 74
    see = textwrap.wrap(sw["see"], 74)[:3]
    y = bot + 20 + 13 * len(see)
    numbers = y + 12
    verdict = numbers + 24
    return {"note": note, "top": top, "bot": bot, "see": see,
            "numbers": numbers, "verdict": verdict, "height": verdict + 26}


def build(sw):
    L = layout(sw)
    H = L["height"]
    cmds = [{"paint": {"ops": [{"color": BG}, {"style": "fill"}]}},
            {"drawRect": {"left": 0, "top": 0, "right": W, "bottom": H}}]
    cmds += [{"rem": "%s -- %s" % (sw["sig"], sw["note"])}]

    cmds += text(sw["sig"], 16, 26, 16.0)
    y = 46
    for line in L["note"]:
        cmds += text(line, 16, y, 10.0, DIM)
        y += 13

    # ── the curve ────────────────────────────────────────────────────────────
    top, bot = L["top"], L["bot"]
    cmds += text(sw["clabel"], 16, top - 4, 9.5, FAINT)
    lo, hi = sw["crange"]
    cmds += [{"paint": {"ops": [{"color": FAINT}, {"style": "stroke"}, {"width": 1.0}]}},
             {"drawPath": {"path": "M 16 %.0f L %.0f %.0f" % (bot, W - 16, bot)}}]
    for pre in sw.get("pre", []):
        cmds.append({"variable": {"name": pre[0], "value": pre[1], "commit": True}})
    cmds.append({"pathExpression": {
        "id": "curve",
        "expressionX": "16 + %.1f * a[0]" % (W - 32),
        "expressionY": "%.4f + %.6f * (%s)" % (bot, (top - bot) / (hi - lo) if hi != lo
                                               else 0, sw["curve"]),
        "start": 0, "end": 1, "count": 260, "flags": 4}})
    cmds += [{"paint": {"ops": [{"color": INK}, {"style": "stroke"}, {"width": 1.5}]}},
             {"drawPath": {"path": "curve"}}]

    # ── what you should see ──────────────────────────────────────────────────
    y = bot + 20
    for line in L["see"]:
        cmds += text(line, 16, y, 10.0, DIM)
        y += 13

    # ── the two numbers, side by side ────────────────────────────────────────
    #
    # `got` is printed by the player from the call under test. `want` is the same number
    # worked out away from it. Reading one against the other is the whole verdict; the
    # marker below only exists so a script can read the same verdict without eyes.
    y = L["numbers"]
    cmds.append({"variable": {"name": "gotText",
                              "value": {"type": "textFromFloat", "value": sw["test"],
                                        "whole": 1, "decimal": 5}}})
    cmds += text("want", 16, y, 10.0, FAINT)
    cmds += text("%.5f" % sw["expect"], 62, y, 15.0, INK)
    cmds += text("got", 180, y, 10.0, FAINT)
    cmds += text("@gotText", 214, y, 15.0, MEASURED)
    cmds += text(sw["test"], W - 16, y, 10.0, DIM, pan=1.0)

    # ── the machine-readable verdict ─────────────────────────────────────────
    gain = sw.get("gain")
    if gain is None:
        if sw.get("wrong") is not None:
            gain = (W * 1.2) / (abs(sw["wrong"] - sw["expect"]) or 1.0)
        else:
            gain = 600.0
    y = L["verdict"]
    cmds += [{"variable": {"name": "got", "value": sw["test"], "commit": True}},
             {"variable": {"name": "want", "value": sw["ref"], "commit": True}},
             {"variable": {"name": "mark",
                           "value": "%.4f + %.6f * (got - want)" % (CX, gain),
                           "commit": True}}]
    cmds += [{"paint": {"ops": [{"color": TICK}, {"style": "stroke"}, {"width": 1.4}]}},
             {"drawPath": {"path": "M %.1f %.0f L %.1f %.0f" % (CX, y - 6, CX, y + 16)}}]
    cmds += [{"paint": {"ops": [{"color": MARK}, {"style": "fill"}]}},
             {"drawRect": {"left": "mark - 3", "top": y + 1.0,
                           "right": "mark + 3", "bottom": y + 9.0}}]
    cmds += text("dot on the line = the player agrees with the signature",
                 16, y + 5, 9.5, FAINT)
    return cmds


def main():
    OUT.mkdir(exist_ok=True)
    for sw in SWATCHES:
        doc = {
            "header": {"width": W, "height": layout(sw)["height"], "apiLevel": 7, "profiles": 512,
                       "contentDescription":
                           "A minimal, self-checking example of the %s expression "
                           "function. %s It prints what the player computed next to what "
                           "the answer should be, so the two can simply be read against "
                           "each other. #swatch #expressions"
                           % (sw["sig"], sw["note"])},
            "root": [{"box": {"modifiers": ["fillMaxSize"], "children":
                [{"type": "canvas", "modifiers": ["fillMaxSize"],
                  "commands": build(sw)}]}}],
        }
        (OUT / ("%s.json" % sw["name"])).write_text(json.dumps(doc, indent=1) + "\n")
        print("  wrote %s.json" % sw["name"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
