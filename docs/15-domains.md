# 15 Domains

[Index](../README.md) | Prev: [sections](14-sections.md) | Next: [loads](16-loads.md)

A **domain** assigns behaviour to a region: formulation + material + section.

```python
Domain(
    name="web",
    target=Group("web", 2),
    formulation="disc.stress.tri6",
    material="C30",
    section="t200",
    options={},                 # validated against FormulationInfo.params
)
```

## Rules

- **Exclusive coverage per formulation dim.** Every element of a dim used by any domain must be
  covered by exactly one exclusive domain. Overlaps and gaps are errors with element tags
  listed (port plato's overlap check).
- Elements of a dim no domain uses are ignored (e.g. 1D boundary lines used only for loads).
- Domains may target selector unions/differences, so overlapping shapemesh labels can be split
  cleanly: `Difference(Group("slab",2), Group("strip",2))`.

## Overlays (additive)

Some data stacks on top of a domain instead of replacing it:

```python
Overlay(
    name="mesh_bottom",
    target=Group("zone_a", 2),
    kind="smeared_reinforcement",
    material="B500",
    data={"rho": 0.005, "angle": 0.0},
)
```

- Overlay kinds are registered classes; `SmearedReinforcement(target, material, rho, angle)`
  is the typed form of the example above.
- Overlays require the target to be inside an exclusive domain whose formulation accepts that
  overlay kind.
- Multiple overlays accumulate, in deterministic order (spec list order).
- This is ReCoDeAn's `assign_reinforcement` made general.

## Embedded line domains

Discrete bars are a 1D domain whose elements lie inside a 2D/3D host domain. They are a
[coupling](18-couplings.md) of a 1D domain to a host, not an overlay.
