# VR demo documents

The documents the RcVr Wall demo shows. The app syncs this folder from the published site
(`https://hoford.github.io/RemoteCompose-Examples/vrDemoDocs/`) and keeps a copy on the
device, so it works offline once it has synced.

The folder holds only:
- `*.rc`: the documents;
- `manifest.json`: generated, one line per document with its name, size and SHA-256.

There's nothing else to edit. Everything the app needs to know about a document is inside the
document.

## Adding or updating a document

1. Put the `.rc` file here. Its file name is its identity:
   - it may use letters, digits, `.`, `_` and `-`, and ends in `.rc`;
   - keep the name when updating a document, because placed copies and QR codes refer to it;
   - a document may be at most 5 MB.
2. Optionally, check it: `python3 tools/vrdemo.py check vrDemoDocs/<name>.rc`.
3. Run `python3 tools/vrdemo.py manifest`.
4. Commit and push.

When GitHub Pages has published the site (about a minute), press **Sync** in the app. Only the
files whose hash changed are downloaded. A document that is already placed in the room updates
where it is.

To remove a document, delete its `.rc`, run `manifest`, then commit and push. The app keeps
copies that are placed in the room until they are removed there.

## The `vr` string

A document describes itself to the app with **one exported string named `vr`**:
- it holds `key=value` pairs separated by `;`;
- spaces around keys and values are ignored;
- each pair splits at its first `=`, so a value may contain `=`;
- a value can't contain `;`;
- keys are lower case, and unknown keys are ignored.

In RemoteCompose JSON:

```json
{"variable": {"name": "vr", "vtype": "string", "export": true,
              "value": "title=Movie Robot; mode=3d; place=table; width=0.5; author=Jane Doe"}}
```

**Put it at the top level of `root`.** Inside a canvas, an exported variable that nothing reads
is left out of the `.rc`.

Every key is optional, and a document with no `vr` string at all works too:

| Key | Values | Default |
|---|---|---|
| `title` | the name shown in the picker | the file name, tidied: `movie_robot.rc` is "Movie Robot" |
| `mode` | `2d`: a flat panel in a frame. `3d`: a transparent volume | `2d` (a document that draws 3D inside a panel is still 2D: only `mode=3d` makes a free-standing 3D object) |
| `frame` | the frame around a 2D document: `wood`, `gold`, `black`, `white`, `metal`, `bezel`, `none`, `round-chrome`, `round-brass`, `round-wood`, `round-black` | `wood` |
| `width` | the width in metres when it opens from a QR code; the height follows the document's shape | 0.6 for 2D, 0.5 for 3D |
| `place` | where it snaps when placed: `wall` (flat on a wall within 20 cm), `table` (standing on the table under it), `floor` (standing on the floor below where it is placed, at its own `width`; can be picked up and put down elsewhere on the floor), `surface` (on the table or desk below where it is placed, else the floor; can be moved to any horizontal surface), `free` (stays where it is put) | `wall` for 2D, `table` for 3D |
| `scene` | for a 3D document that moves itself: `panel` (the panel carries the object, drawn at the camera's look-at point) or `room` (the scene stands still in the room and the panel is a window moving over it; the app moves the camera's look-at point with the panel) | `panel` |
| `ground` | for a `floor` or `surface` document: where the object's floor is in the frame, as a fraction of the height above the bottom edge. That line is placed on the floor or table and the strip below it reaches under the surface (transparent), so the front of the object, seen from above, is not cut off by the bottom edge | `0` (the bottom edge) |
| `group` | the picker sorts by group, then title | `2D` or `3D` |
| `author` | credit shown in the picker ("by …") | none |
| `blurb` | one line shown in the picker | the document's content description |

`frame.style`, a separate exported string, is still honoured for the frame when `vr` doesn't
name one.

## QR codes

A QR code whose text is `rcvr:<name>` opens the document `<name>.rc` where the code is, if it
isn't already showing. A size can be added: `rcvr:movie_robot;w=0.6`. If the app doesn't have
the name yet, it syncs once to look for it.

## Trying documents before publishing them

Serve your checkout to the headset over USB, with nothing published:

```sh
cd RemoteCompose-Examples && python3 -m http.server 8000      # on the computer
adb reverse tcp:8000 tcp:8000                                  # the headset's localhost:8000 is the computer's
adb shell am start -n dev.rcvr.wall/.WallActivity --es docs_url http://localhost:8000/vrDemoDocs/
```

Then edit, rebuild the `.rc`, run `tools/vrdemo.py manifest`, and press **Sync**. The app
remembers the address. When you're done, go back to the published folder:
`--es docs_url default`. Plain `http` is allowed only for `localhost`.

Other testing options:
- `--ez sync true`: sync now.
- `--es doc <name>.rc`: open the picker at a document.
