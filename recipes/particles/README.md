# Particles — two demos and a simulator

The worked examples behind [`guidance/particles.md`](../../guidance/particles.md). Read that
first; this is where the claims in it are made and tested.

```
python3 mk_pinball.py            writes out/pinball.json
python3 mk_breakout.py           writes out/breakout.json
python3 check_particles.py       replays both and tests what they do
python3 check_particles.py --selftest     breaks them on purpose first
```

| | |
|---|---|
| `pinball` | One particle, nine surfaces each given as two coordinates, reflected off all of them. Repaints driven by `continuousSec()`. |
| `breakout` | A ball, four walls, fifteen bricks that go out as they are struck. Repaints driven by `wakeIn`. |

Both are **byte-identical through the reference Java writer**, so what they demonstrate is
the real JSON surface rather than a convention this converter happens to accept.

## Why there is a simulator

Particles advance once per **paint**, and a single-frame renderer paints once. Every still
of a particle document shows frame one: the ball exactly where it was seeded, the picture
looking perfectly fine. `--anim` does not help — it pins `animationTime` without painting
again.

So `check_particles.py` reads the shipped JSON, pulls out the system, and runs it with the
engine's semantics — including the sequential update, which is the rule most likely to be
violated by accident. It then asserts behaviour rather than shape: the ball stays on the
table, it actually bounces, it neither gains energy nor stalls, it is never *pinned* against
a surface, and bricks fall and stay fallen.

**It caught both of pinball's original bugs on its first run**, against a document whose
still frame looked perfect:

- **Inverted normals.** Two coordinates do not say which side is inside, and taking the sign
  from winding order gave outward normals for the whole box. The hit test asks whether the
  ball is moving *into* the surface, so it was true exactly when the ball was leaving. The
  ball fell through the floor without a single bounce. The sign now comes from a point known
  to be inside.
- **Tunnelling.** With gravity `g` and drag `k` the terminal velocity is `g·k/(1-k)`. At
  `k=0.992` that is 19.8 px/frame against a ball radius of 7, so the ball jumped clean over
  every wall. At `k=0.974` it is 6.0 and the same table works. Drag is not a free parameter
  here; it is set by the radius.

The selftest breaks each document three ways — no surface ever triggers, a bounce that does
not change the velocity, and a reflection computed from an already-updated component — and
all three must fail the same assertions the shipped documents pass. Writing the third one is
what showed the checks had a hole: a bounce that does not turn the ball around leaves it
*pinned* against the wall, never leaving the table and never stopping, which nothing in the
original checks described.

## What shapes the code

**The 32-token budget decides how a physics step is written.** An arbitrary-angle wall test
costs 46 tokens inline; precomputing the signed distance and the along-coordinate as
*particle variables* — which have to be computed every frame anyway — brings it to 22. Two
variables per surface buy the surface back into budget. `check_particles.py` does not test
this, but `tools/` in the parent repo will tell you, and the reader will tell you on a
device.

**The comparison cannot compare two particles from JSON**, which is why breakout carries one
flag per brick on the ball itself rather than making the bricks particles. The reasoning is
in the guidance.

## Adding a surface

In `mk_pinball.py`, append two coordinates to `SURFACES`. Everything else — normal,
orientation, length, the reflection, the two helper variables, the drawn line — is derived
from that pair. Then run the checker: a surface whose normal is wrong, or whose span is
mis-measured, shows up as the ball escaping rather than as anything you would see in a still.
