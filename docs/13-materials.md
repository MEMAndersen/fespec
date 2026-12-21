# 13 Materials

[Index](../README.md) | Prev: [formulations](12-formulations.md) | Next: [sections](14-sections.md)

## Shape

```python
ModelSpec.materials: dict[str, Material]

class Material(Protocol):   # registered types, frozen dataclasses
    kind: ClassVar[str]     # "linear_elastic", "mohr_coulomb", "rc_plane_stress", ...
```

- Material types are registered like formulations (a `Registry`, from S2), with `kind`
  as the JSON discriminator.
- A material carries only its own parameters. Thickness, reinforcement ratio per direction
  and orientation belong to [sections](14-sections.md) or [domains](15-domains.md).
- One material may hold data for both FELA and FESA (e.g. `fc` plus `Ec`). Formulation and
  analysis decide which fields are required; missing fields are validation errors.

## Core set to ship

| kind | Fields | Used by |
|---|---|---|
| `linear_elastic` | `E, nu, density?` | FESA all |
| `von_mises` / `tresca` | `fy` (+ elastic) | FELA/FESA metals, plates |
| `mohr_coulomb` | `c, phi, ft?` | FELA soils (isostat); `phi` in radians, `phi = 0` is Tresca |
| `plate_yield_moments` | `mpx, mpxn, mpy, mpyn` | plato |
| `concrete` | `fc, ft=0, nu_eff?, Ec?, k=4` | ReCoDeAn (`nu_eff` is ReCoDeAn's effectiveness `nu`; `k` is the modified Coulomb friction parameter, `k s1 - s3 <= nu_eff fc`) |
| `steel` | `fy, fyc?, Es?, eps_u?` | bars, reinforcement layers (`fyc=None` means `fy`) |

Shipped in S2: `LinearElastic`, `PlateYieldMoments`, `Concrete`, `Steel`. `MohrCoulomb` followed
for isostat's plane strain soil problems (format 0.4). The others wait for a reference case.

Plane strain versus plane stress is a property of the formulation, not of the material: a
consumer registers e.g. a plane strain disc formulation and uses `MohrCoulomb` with it. A
`Thickness` section is optional there (unit thickness when omitted, if the formulation says so).

Consumers add their own kinds. Core ships only what has a reference case.

## Composite / reinforced materials

Reinforced concrete is **not** one material. It is a domain with a concrete material plus
reinforcement layers (see [domains](15-domains.md)). This removes ReCoDeAn's need to merge
shape-overlap combinations into one parameter object at runtime.
