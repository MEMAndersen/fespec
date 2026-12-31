# 15 Domains

[Index](../README.md) | Prev: [sections](14-sections.md) | Next: [loads](16-loads.md)

A **domain** assigns behaviour to a region: formulation + material + section.

```python
Domain(
    target=Label("web", 2),
    formulation="disc.stress.tri6",
    material="C30",
    section="t200",
    options={},                 # validated against Formulation.params
)
```

`section` is a name, or a [`Taper`](23-reinforced-sections.md#tapers) between named sections.

## Rules

- **Exclusive coverage in the highest dim.** Every element of the highest dim used by any
  domain must be covered by exactly one exclusive domain. Overlaps and gaps are errors with
  element tags listed.
- Lower dims are not gap-checked: a lower-dim domain (bars in a disc, a shell in a solid)
  covers part of its dim by nature, and the 1D boundary lines stay free for supports and
  loads. A model of bars only is checked, since dim 1 is then its highest. Overlaps are
  checked in every dim.
- Domains may target selector unions/differences, so overlapping shapemesh labels can be split
  cleanly: `Minus(Label("slab",2), Label("strip",2))`.

## Overlays (additive)

Some data stacks on top of a domain instead of replacing it:

```python
Overlay(
    target=Label("zone_a", 2),
    kind="smeared_reinforcement",
    material="B500",
    data={"rho": 0.005, "angle": 0.0},
)
```

- Overlay kinds are registered classes; `SmearedReinforcement(target, material, rho, angle)`
  is the typed form of the example above. In a solid the layer takes `direction=(x, y, z)`, a
  global vector of any length, instead of `angle`; in the XY plane it may take either.
  `SmearedReinforcement.axis` is the unit vector along the bars in both cases. A layer in a solid
  without a direction, or one that leaves the XY plane, is an error (`overlay.direction`).
- `BeamBars(target, material, section, place)` is a group of bars along a beam
  ([reinforced sections](23-reinforced-sections.md#bars-placed-in-a-section)). Its `section` is resolved to `ResolvedOverlay.section`.
- `PlateBars(target, material, diameter, spacing, face, distance, angle)` is one layer of evenly spaced
  bars in a plate. `distance` runs from the `face`, `"bottom"` or `"top"`, to the middle of the bars, and
  the top is the side of the plate's normal. `area` is the area of the bars per width, and
  `height(t)` their height above the middle of the plate. The plate needs a `Plate` section with a
  thickness, and bars outside it are an error (`overlay.position`).
- Overlays require the target to be inside an exclusive domain whose formulation accepts that
  overlay kind.
- Multiple overlays accumulate, in deterministic order (spec list order).

## Embedded line domains

Discrete bars lie inside a host domain. They are an `embedded_bars`
[coupling](18-couplings.md) to their hosts, not an overlay.
