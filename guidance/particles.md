# Particles

Three operations, and together they are the only way a document can hold state that changes
over time. Everything else in RemoteCompose is a function of the clock: give it the same
instant twice and you get the same picture. A particle system remembers.

```jsonc
{"impulse": {"duration": 1000000, "start": 0, "commands": [
    {"createParticles": {"id": "sys", "variables": ["px","py","vx","vy"],
                         "initialValues": ["200","90","2.6","0"], "count": 1}}]}},

{"impulseProcess": {"commands": [
    {"particlesLoop": {"system": "@sys",
                       "equations": ["px + vx", "py + vy", "vx", "vy + 0.16"],
                       "commands": [ /* draw this particle */ ]}},

    {"particlesComparison": {"systemId": "@sys", "flags": 0, "min": -1, "max": -1,
                             "condition": "<above zero means hit>",
                             "then1": [ /* one per variable: the particle afterwards */ ],
                             "commands": [ /* drawn on the frame it fires */ ]}},

    {"wakeIn": {"seconds": 0.016}}]}}
```

| | |
|---|---|
| `createParticles` | defines the set. `variables` names the per-particle slots; `initialValues` gives one expression each, evaluated once per particle when seeded. |
| `particlesLoop` | once per frame, per particle: evaluate one equation per variable, then draw. |
| `particlesComparison` | once per frame, per particle: if `condition` is above zero, replace every variable from `then1` and run the children. |

`impulse` runs **once** and is where the system is created. `impulseProcess` runs **for the
duration** and is where the loop and the comparisons live. Put `createParticles` in the
process block and it is re-seeded every frame, which looks like a system that never moves.

---

## The four things that will bite you

### 1. Equations are applied sequentially, not simultaneously

This is the big one. The engine assigns and publishes each variable as it goes:

```java
for (int j = 0; j < particle.length; j++) {
    particle[j] = eval(equations[j]);           // assign
    context.loadFloat(varId[j], particle[j]);   // and publish immediately
}
```

So equation *j* sees variables *0..j-1* already holding their **new** values. The order you
declare `variables` in is part of the physics.

It bites hardest on a reflection, `v - 2(v·n)n`, where both components need the *old*
velocity:

```jsonc
// WRONG. vy's reflection is computed from the vx that was just overwritten.
"variables": ["px","py","vx","vy"],
"then1": ["px", "py", "vx - 2*nx*(vx*nx + vy*ny)", "vy - 2*ny*(vx*nx + vy*ny)"]

// RIGHT. Compute the dot product into its own variable, declared BEFORE both velocities.
"variables": ["px","py","vn","vx","vy"],
"then1": ["px", "py", "vx*nx + vy*ny", "vx - 2*nx*vn", "vy - 2*ny*vn"]
```

The wrong version still runs, still bounces, and is wrong in a way no still frame shows.

### 2. Nothing repaints unless something asks

A particle system's state lives in the system, not in a variable the player is watching, so
painting one frame does not imply there will be another. **Two ways to ask:**

- **Read the clock.** Any expression containing `continuousSec()` changes every frame, and
  the player repaints because a value it watches moved. Incidental, but it works.
- **`wakeIn`.** `{"wakeIn": {"seconds": 0.016}}` inside `impulseProcess` says it directly:
  paint again in that many seconds. Takes a literal, not an expression.

Without one of them the document draws frame one and stops — which looks exactly like a
physics bug and is not one. `pinball` uses the first, `breakout` the second.

### 3. The comparison cannot compare two particles — from JSON

`particlesComparison` has a pairwise form in the engine: with both `then1` and `then2` it
walks every unordered pair and updates both. **It is unreachable from JSON.** Selecting
which particle an expression refers to needs CMD1/CMD2 markers in the compiled expression
stream, and the JSON layer has no spelling for them. The TypeScript player does not define
those opcodes at all.

From JSON, a comparison tests one particle against values that are constant for the frame.
That is enough for walls, and not enough for particles colliding with each other.

It is also why `breakout` keeps one flag **per brick on the ball itself**. The bricks cannot
be particles the ball is tested against, so they are constants in the condition and the only
thing that varies — whether a brick is still there — rides along on the ball. The limit is
2000 particle variables, so this scales much further than it looks.

### 4. Every expression is capped at 32 RPN tokens

Enforced by the reader, not the writer: an over-long expression builds, renders on a
desktop, and fails to load on a device. It applies to `equations`, `then1`, `then2`,
`condition` and `restart` alike.

This is what decides how a physics step gets written. An arbitrary-angle wall test costs 46
tokens inline:

```
step(r, |d|)    d = px*nx + py*ny - c        12
step(0, v·n)    vn = vx*nx + vy*ny            9
step(s, 0)      s = px*ux + py*uy - c2       11
step(L, s)                                   11
three multiplies                              3
```

Precomputing `d` and `s` as **particle variables** in the loop — nine tokens each, and they
have to be computed every frame anyway — brings the same test to 22. Two variables per
surface buy the surface back into budget. An axis-aligned wall needs neither:
`step(x0,px) * step(0,vx)` is six.

---

## Writing a bounce

`condition` above zero means hit; `then1` is the particle afterwards. Built from `step`,
which is `step(a, b) = a > b`:

```
touching          step(radius, abs(d))
moving into it    step(0, vx*nx + vy*ny)
between the ends  step(s, 0) * step(L, s)
```

Multiply them: a product of 0/1 terms is 1 only when all hold.

**Two coordinates do not say which side is inside.** The perpendicular is determined up to a
sign, and that sign is the whole bounce — the test asks whether the ball is moving *into*
the surface, so a normal pointing outward is true exactly when the ball is leaving. Taking
the sign from winding order is the obvious thing and it silently gave outward normals for a
whole box; the ball fell through the floor without a single bounce. Derive it from a point
known to be inside.

**A discrete step cannot catch a wall it jumps over.** With gravity `g` and drag `k` the
terminal velocity is `g·k/(1-k)`, and that must stay under the ball's radius. At `k=0.992`
it is 19.8 px/frame against a radius of 7, and the ball tunnels through everything. At
`k=0.974` it is 6.0 and the same table works.

---

## You cannot check any of this with a still

Particles advance once per **paint**, and a single-frame renderer paints once. Every still
of a particle document shows frame one: the ball exactly where it was seeded, the picture
looking fine. `--anim` does not help; it pins `animationTime` and does not paint again.

So `recipes/particles/check_particles.py` is a simulator. It reads the shipped JSON, runs
the system with the semantics above, and asserts behaviour: the ball stays on the table, it
actually bounces, it neither gains energy nor stalls, it is never *pinned* against a
surface, and bricks fall and stay fallen. It caught both of the pinball's original bugs —
inverted normals and tunnelling — on its first run, against a document whose still frame
looked perfect.

It tests the document, not the player. For the player, the document has to run on one.

---

## The demos

| | |
|---|---|
| `recipes/particles/mk_pinball.py` | One particle, nine surfaces each given as two coordinates, reflected off all of them. Driven by `continuousSec()`. |
| `recipes/particles/mk_breakout.py` | A ball, four walls, fifteen bricks that go out as they are struck. Driven by `wakeIn`. |

Both are byte-identical through the reference Java writer, so what they demonstrate is the
real JSON surface and not a convention this converter happens to accept.
