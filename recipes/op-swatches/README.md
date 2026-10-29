# Operator swatches — minimal, self-checking examples

One document per expression function that had no example anywhere in the corpus. Each is
small enough to read in a screen, and each proves the function behaves the way its
signature says rather than merely calling it.

```
python3 mk_swatches.py        writes out/*.json
python3 check_swatches.py     renders each and reads the verdict out of the pixels
python3 check_swatches.py --selftest   shuffles the arguments; every marker must move
```

## Why self-checking

A document that calls a function proves nothing. Get the arguments backwards and it draws a
picture just the same — only a different one — and nobody can tell by looking. Three of the
functions here carry documented argument-order traps, which exist precisely because they
are the mistakes that still compile and still render.

So each swatch shows three numbers:

| | |
|---|---|
| **want** | what the function should return, worked out away from the player |
| **got** | what the player actually returned, printed with `textFromFloat` |
| **marker** | a dot at `gain * (got - want)` against a fixed tick |

The first two you read. The third is for `check_swatches.py`, which renders the document
and measures where the dot landed, so the claim is tested against the real player rather
than against this folder's opinion. The gain is calibrated per swatch so the plausible
*wrong* argument order throws the dot clean off the canvas.

The first version drew only the marker, and the honest feedback was "I am not sure what I
am supposed to see" — which was exactly right. A verdict you have to infer from the
position of an unlabelled dot is not a verdict. Every swatch now also carries a line
saying, in words, what you should be looking at.

Where no wrong order exists to test against, the reference is an identity instead:
`sin(asin(x))` is `x`, `exp(ln(x))` is `x`, `tan(x)` is `sin(x)/cos(x)`.

## smooth_step deserves its own warning

`smooth_step(value, max, min)` is backwards from every other smoothstep in existence. GLSL,
HLSL and WGSL all spell it `smoothstep(edge0, edge1, x)` — the two edges first, LOW before
HIGH, and the value last. This one reverses all three positions: value first, then the HIGH
edge, then the LOW one.

Its swatch deliberately uses edges of 40 and 10 rather than 1 and 0. With 1 and 0 the
oddity is invisible, because those are the identity edges and the picture looks like any
other smoothstep. With 40 and 10, swapping them takes the answer from 0.5 to 0.

## It found a bug on the first run

`mad(a, b, c)` is `a*b + c`. The C++ player computed `a + b*c`, so `mad(3, 4, 5)` was 23
against the reference's 17, and the marker left the canvas. Java and the TypeScript player
agree with each other; the C++ player did not.

That is the argument for the whole exercise. The function had no example anywhere in the
corpus, so nothing had ever exercised it, and a wrong answer from an unused operator can
sit there indefinitely without anyone noticing. The swatch is now its regression test.

## Four functions get no swatch

Recorded rather than quietly skipped, because "nobody has written one" and "nobody can
write one" are different answers and only one of them is worth acting on.

| | |
|---|---|
| `spline` | An alias — the same opcode as `arraySpline`, which the corpus does exercise. "No example" was a naming artifact. |
| `seed`, `seed_2arg` | No opcode in the converter. Cannot be written from JSON at all. |
| `splineLoop` | Needs a float array, which needs `dynamicFloatArray`, which the converter does not implement. `addDataList` looks like the way in and is not: it builds a list of *text* ids for `textLookup`. |

`anim` is also not a call: the author writes `{"value": expr, "anim": seconds}`.

The index carries these as `alias` and `blocked` rather than leaving them looking like gaps
somebody could fill.

## Adding one

Append to `SWATCHES` in `mk_swatches.py`: the signature, a note, a `see` line saying what
the reader should be looking at, the call under test, and a reference expression built from
arithmetic and well-exercised functions only. Give `wrong` the value the mistaken argument
order would produce and the gain calibrates itself. The document sizes itself to the text,
so a long note is fine.

Then run the checker, and run it again with `--selftest` — a swatch whose shuffled form
still lands on the tick is not testing anything.

A note on the height, since it cost an hour: it used to be a fixed 250. smooth_step has the
longest note, wrapped to one line more than the others, and pushed its marker to y=267 —
off the bottom of the canvas. Nothing complained, and the checker reported "off the canvas
entirely", which is *also* what a wrong argument order looks like. Two faults with one
symptom; hence the layout is computed.
