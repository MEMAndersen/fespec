# 13 Materials

[Index](../README.md) | Prev: [formulations](12-formulations.md) | Next: [sections](14-sections.md)

## Shape

```python
ModelSpec.materials: dict[str, Material]

class Material(Protocol):   # registered types, frozen dataclasses
    kind: ClassVar[str]     # "linear_elastic", "mohr_coulomb", "rc_plane_stress", ...
```

- Material types are registered like formulations (`register_material(cls)`), with `kind`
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
| `mohr_coulomb` | `c, phi, ft?` | FELA soils/concrete |
| `plate_yield_moments` | `mpx, mpxn, mpy, mpyn` | plato |
| `concrete` | `fc, ft, nu_eff?, Ec?` | ReCoDeAn |
| `steel` | `fy, Es?, eps_u?` | bars, reinforcement layers |

Consumers add their own kinds. Core ships only what has a reference case.

## Composite / reinforced materials

Reinforced concrete is **not** one material. It is a domain with a concrete material plus
reinforcement layers (see [domains](15-domains.md)). This removes ReCoDeAn's need to merge
shape-overlap combinations into one parameter object at runtime.
