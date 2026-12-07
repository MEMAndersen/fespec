# 03 Authoring

[Index](../README.md) | Prev: [architecture](02-architecture.md) | Next: [tooling](04-tooling.md)

The plain spec is precise and verbose on purpose. Day-to-day writing should be short.

## Three levels

| Level | Who writes it | Purpose |
|---|---|---|
| 1. Plain spec | JSON, tools, tests | Exact, every field explicit |
| 2. Helpers and defaults | users | `Support.clamped()`, `SelfWeight()`, implicit default case/analysis |
| 3. Consumer facade | plato, ReCoDeAn | e.g. `plato.PlateModel(...)` fills formulation and component names |

All levels produce the same level-1 objects. Nothing exists only in a facade.

## Defaults (level 2)

- Spec with one load case and no `combinations`/`analyses`: resolve uses that case.
- `section=None` allowed when the formulation accepts no section kinds (solids).
- `Load.per` inferred from target dim when omitted.
- Presets expand to plain data: `Support.clamped(t)`, `Support.pinned(t)`, `Support.symmetry(t, "x")`.

## Enums and IntelliSense

| Vocabulary | Open or closed | Type |
|---|---|---|
| Kinematic components, load components | closed core + registered extras | `Dof`, `LoadComp` `StrEnum`; fields typed `str` |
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
    materials={"C30": Concrete(fc=30.0, nu_eff=0.6), "B500": Steel(fy=500.0, fyc=0.0)},
    sections={"t200": Thickness(t=0.2)},
    domains={"beam": Domain(target="beam", formulation=recodean.F.DISC_TRI6_LB,
                            material="C30", section="t200")},
    overlays={
        "rx": SmearedReinforcement(target="beam", material="B500", rho=0.015, angle=0.0),
        "ry": SmearedReinforcement(target="beam", material="B500", rho=0.015, angle=90.0),
    },
    supports={"left": Support(target=Label("left", 1), restrained=(Dof.UY,)),
              "sym": Support.symmetry(Label("right", 1), "x")},
    load_cases={"LC1": LoadCase(scaled={"q": Load(target=Label("top", 1),
                                                   components={LoadComp.FY: -1.0})})},
)
model = resolve(spec, mesh)
```

About 20 lines for the model part. If a reference case needs much more than its geometry
plus one line per physical concept, revise the defaults.
