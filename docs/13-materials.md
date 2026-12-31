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
- `unit_weight` (weight per volume) is optional on every kind but `bond`. [Self weight](16-loads.md#self-weight) needs it.
- One material may hold data for both FELA and FESA (e.g. `fc` plus `Ec`). Formulation and
  analysis decide which fields are required; missing fields are validation errors.

## Core set to ship

| kind | Fields | Used by |
|---|---|---|
| `linear_elastic` | `E, nu, density?` | FESA all |
| `von_mises` / `tresca` | `fy` (+ elastic) | FELA/FESA metals, plates |
| `mohr_coulomb` | `c, phi, ft?` | FELA soils; `phi` in radians, `phi = 0` is Tresca |
| `plate_yield_moments` | `mpx, mpxn, mpy, mpyn` | FELA plates |
| `concrete` | `fc, ft=0, nu_eff?, Ec?, k=4, Hc?, Gc?, Hgc?, curve?` | FELA/FESA concrete (`nu_eff` is the effectiveness factor `nu`; `k` is the modified Coulomb friction parameter, `k s1 - s3 <= nu_eff fc`) |
| `steel` | `fy, fyc?, Es?, eps_u?, Hs?, curve?` | bars, reinforcement layers (`fyc=None` means `fy`) |
| `bond` | `fb` | [embedded bars](18-couplings.md#embedded-bars) |

Shipped in S2: `LinearElastic`, `PlateYieldMoments`, `Concrete`, `Steel`. `MohrCoulomb` followed
for plane strain soil problems (format 0.4) and `Bond` with embedded bars (format 0.6).
The others wait for a reference case.

Plane strain versus plane stress is a property of the formulation, not of the material: a
consumer registers e.g. a plane strain disc formulation and uses `MohrCoulomb` with it. A
`Thickness` section is optional there (unit thickness when omitted, if the formulation says so).

`curve` is a [stress-strain curve](23-reinforced-sections.md#stress-strain-curves) for section analysis.

Consumers add their own kinds. Core ships only what has a reference case.

## FESA moduli

Serviceability analysis by complementary energy splits each stress into an
elastic and a hardening part, so concrete and steel carry hardening moduli next to their
elastic ones (format 0.5):

| Field | Meaning | Rule | Default |
|---|---|---|---|
| `Concrete.Hc` | hardening modulus | needs `Ec`, `0 < Hc < Ec` | none |
| `Concrete.Gc` | shear elastic modulus | `0 < Gc` | `0.5 * Ec` |
| `Concrete.Hgc` | shear hardening modulus | `0 < Hgc < Gc` (effective `Gc`) | `0.5 * Hc` |
| `Steel.Hs` | hardening modulus | needs `Es`, `0 < Hs < Es` | none |

- The spec stores fields as written: an omitted `Gc` stays `None`, also in JSON.
- `material.with_defaults()` returns the copy with derived defaults filled in, and
  `resolve` hands these out on `ResolvedDomain.material`, `ResolvedOverlay.material` and
  `ResolvedModel.materials`. The checks run on the effective values.
- A broken rule is a `SpecError` from the constructor (`doc.value` when reading JSON).
- Moduli are stiffnesses, so partial factors leave them alone.

## Bond

`Bond(fb)` is the bond strength a host such as concrete offers the bars in it, a stress on the bar
surface. It belongs to the host, not to the bar steel, so an
[embedded bar](18-couplings.md#embedded-bars) names one per host domain. It is a material of its
own rather than a field on `Concrete` because bars in the same concrete can differ (ribbed or
plain, good or poor casting position) and because it then has its own partial factor. A consumer
that needs a richer bond law can subclass `Bond` under its own kind.

## Composite / reinforced materials

Reinforced concrete is **not** one material. It is a domain with a concrete material plus
reinforcement layers (see [domains](15-domains.md)). This removes the need to merge
shape-overlap combinations into one parameter object at runtime.

## Partial factors

Design strengths are characteristic strengths divided by a partial factor, `f_d = f_k / gamma`
(EN 1990 "partial factor for a material property", gamma_M). The spec keeps characteristic
values on the materials; factors live in named sets that analyses point to, so a ULS and an
ALS analysis share one spec.

```python
ModelSpec(
    factors={
        "persistent": PartialFactorSet(
            kinds=(ConcretePartialFactors.uniform(1.5), SteelPartialFactors.uniform(1.15)),
        ),
        "accidental": PartialFactorSet(
            kinds=(ConcretePartialFactors.uniform(1.2), SteelPartialFactors.uniform(1.0)),
        ),
    },
    analyses={
        "uls": Analysis(kind="fela.lower_bound", loading="ULS", factors="persistent"),
        "als": Analysis(kind="fela.lower_bound", loading="ALS", factors="accidental"),
    },
)
model = fespec.resolve(spec, mesh)       # one resolve, characteristic materials
uls = model.for_analysis("uls")          # view: shares all arrays, design materials
fc_d = uls.domain("beam").material.fc    # 30 / 1.5, e.g. for a utilization ratio
als = model.for_analysis("als")          # the same stresses against accidental strengths
```

- One `PartialFactors` class per material kind, registered under that kind in
  `registries.partial_factors`. Fields are named after the material field they divide and
  default to 1.0: `ConcretePartialFactors(fc, ft)`, `SteelPartialFactors(fy, fyc)`,
  `BondPartialFactors(fb)`, `MohrCoulombPartialFactors(c, tan_phi, ft)` (EN 1997 factors
  `tan(phi)`, not `phi`).
- Every factor must be >= 1. Unknown fields are rejected when reading JSON.
- A `PartialFactorSet` holds at most one entry per kind in `kinds`, plus overrides by
  material name in `materials`. A material with no entry keeps factor 1.0; an analysis using
  such a set gets the warning `factors.not_covered`.
- Only strengths are factored. Stiffnesses and inputs such as `Concrete.nu_eff` and
  `Concrete.k` pass through (`nu_eff` comes from the characteristic `fck`).
- `Steel.fyc = None` means "same as `fy`"; with different `fy` and `fyc` factors the design
  `fyc` becomes `fy / gamma_fyc`.
- The general model from `resolve` and a view for an analysis without `factors` keep the
  materials as given, with derived defaults filled in (see FESA moduli). A view starts again from the spec, so factors never stack.
- Without a resolved model (e.g. reading a result file), `fespec.design_materials(spec, name)`
  gives the same design materials by name. A result should store the analysis name, since
  the factors belong to the analysis, not to the loading.
- `ResolvedDomain.material_name` and `ResolvedOverlay.material_name` give the material's key
  in the spec in both the general model and a view.
