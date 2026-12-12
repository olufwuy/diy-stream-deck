# 3D models

Printable parts for the DIY Stream Deck (case, plate, caps). Models are written in [Sculta](https://github.com/wrong-nebula/sculta) and kept as plain-text source, so every change is visible in git.

```
models/<name>/
  spec.md          what the part is for, key sizes, print settings
  <name>.sculta    source of truth (units: mm)
  <name>.3mf       for the slicer
  <name>.png       preview (4 views)
  <name>.svg       blueprint with dimensions
```

Build one model (Node 18+ needed, nothing to install):

```
npx -y sculta-3d@0.4.6 eval --strict --scene --out models/<name>/<name>.3mf --render models/<name>/<name>.png --draw models/<name>/<name>.svg models/<name>/<name>.sculta
```

Measured sizes of the real parts are in [parts.md](parts.md).
