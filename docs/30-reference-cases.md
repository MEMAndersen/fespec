# 30 Reference cases

[Index](../README.md) | Prev: [reinforced-sections](23-reinforced-sections.md) | Next: [roadmap](40-roadmap.md)

The design is done when each case can be written as a spec without hacks. Each becomes an
integration test (spec -> mesh -> resolve -> assert tables).

| # | Case | Source | Exercises |
|---|---|---|---|
| R1 | Simply supported square plate, uniform pressure, FELA | plate solver | plate formulation, yield-moment material, surface load, scaled case |
| R2 | Plate with linear line load along an edge | plate solver | line path, `LinearAlongPath` |
| R3 | RC deep beam, FELA, smeared reinforcement zones | RC solver | disc, TRI6, thickness section, overlapping overlays |
| R4 | R3 plus discrete bars, FESA | RC solver | `embedded_bars` coupling, bar section, bond, FESA analysis |
| R5 | Corner joint with curve-to-point connection | RC solver | `kinematic` coupling and its constraint rows, local frame load and support |
| R6 | Pile cap solid with rebar | shapemesh `examples/pilecap.py` | solid TET10, 1D embedded bars in 3D, self weight |
| R7 | Shell strip (cylindrical) under pressure | new | shell, local-frame surface load |
| R8 | Mixed plate + disc (box girder idea) | new | two formulations sharing nodes, DOF layout union |

R1 to R5 have existing results in those solvers to compare resolved tables against.
