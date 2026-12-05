# 03 Authoring

[Index](../README.md) | Prev: [architecture](02-architecture.md) | Next: [mesh-link](10-mesh-link.md)

The plain spec is precise and verbose on purpose. Day-to-day writing should be short.

## Three levels

| Level | Who writes it | Purpose |
|---|---|---|
| 1. Plain spec | JSON, tools, tests | Exact, every field explicit |
| 2. Helpers and defaults | users | `Fixed()`, `SelfWeight()`, implicit default case/analysis |
| 3. Consumer facade | plato, ReCoDeAn | e.g. `plato.PlateModel(...)` fills formulation and component names |

All levels produce the same level-1 objects. Nothing exists only in a facade.

## Defaults (level 2)

- Spec with one load case and no `combinations`/`analyses`: resolve uses that case.
- `section=None` allowed when the formulation accepts no section kinds (solids).
- `Load.per` inferred from target dim when omitted.
- Presets expand to plain data: `Fixed()`, `Pinned()`, `RollerX()`, `Symmetry("x")`.

## Enums and IntelliSense

| Vocabulary | Open or closed | Type |
|---|---|---|
| Kinematic components, load components | closed core + registered extras | `Kin`, `LoadComp` `StrEnum`; fields typed `str` |
| Carrier, load measure (`per`), severity, frame kind | closed | `StrEnum` |
| Formulation, material kind, section kind, analysis kind | open (registry) | `str`; consumers export a `StrEnum` of their names |
| Materials, sections, distributions | open | classes, so constructor args autocomplete |

`StrEnum` members are `str`: they serialize as plain strings, compare equal to the string and
fit `str` fields. Enums cannot be extended by consumers, hence `str` fields for open sets.

## Check: ReCoDeAn FELA deep beam (R3) at level 2

```python
beam = Rectangle((0, 0), 4.0, 2.0, label="beam")
left, right, top = (Line(..., label=n) for n in ("left", "right", "top"))
mesh = build([beam, left, right, top], MeshSettings(element_size=0.1, order=2))

spec = ModelSpec(
    materials={"C30": Concrete(fc=30.0, nu=0.6), "B500": Steel(fy=500.0)},
    sections={"t200": Thickness(0.2)},
    domains=[Domain(Group("beam", 2), recodean.F.DISC_TRI6_LB, "C30", "t200")],
    overlays=[
        SmearedReinforcement(Group("beam", 2), "B500", rho=0.015, angle=0.0),
        SmearedReinforcement(Group("beam", 2), "B500", rho=0.015, angle=90.0),
    ],
    supports=[Support(Group("left", 1), fixed=(Kin.UY,)), Symmetry(Group("right", 1), "x")],
    load_cases={"LC1": LoadCase(scaled=[Load(Group("top", 1), {LoadComp.FY: -1.0})])},
)
model = resolve(spec, mesh)
```

About 15 lines for the model part. If a reference case needs much more than its geometry
plus one line per physical concept, revise the defaults.
