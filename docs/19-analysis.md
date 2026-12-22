# 19 Analysis and solver settings

[Index](../README.md) | Prev: [couplings](18-couplings.md) | Next: [validation](20-validation.md)

```python
Analysis(
    kind="fela.lower_bound",        # registered by consumer
    loading="LC1",                   # load case or combination name
    options={"solver": "clarabel"}, # validated against the kind's options type
    factors="persistent",           # PartialFactorSet in spec.factors; None = no factors
)
```

- `kind` is a registered name, like formulations. Each kind declares the formulations it
  supports and its options dataclass.
- Suggested kinds: `fela.lower_bound`, `fela.upper_bound`, `fesa.linear`,
  `fesa.complementary_energy` (ReCoDeAn), `fesa.incremental` (steps of load factor).
- Several analyses per spec, one resolve. `model.for_analysis(name)` is a cheap view of the
  resolved model for one analysis: it shares every table and array, its partial factor set
  turns the materials into design materials, and its loading becomes the default
  `model.loading()`. See [partial factors](13-materials.md#partial-factors).
- Solver options are opaque to the core beyond the dataclass check. Solver backends stay in
  consumers.

## Load level

A fixed load level belongs to the analysis, not the load case, so one case serves FELA (where
the load factor is the unknown) and FESA at several levels without copies.

- Reserved option names, spelled the same by every consumer: `load_factor` (a factor on the
  scaled loads; constant loads stay, default 1) and `load_factors` (a sequence, e.g. for a
  load-deformation curve). Constants `fespec.LOAD_FACTOR`, `fespec.LOAD_FACTORS`.
- A kind accepts them only if its options dataclass declares them, so a FELA kind rejects them
  (`options.invalid`).
- `analysis.with_options(load_factor=1.5)` returns a copy at another level.

```python
@dataclass(frozen=True)
class FesaOptions:
    load_factor: float = 1.0
    load_factors: tuple[float, ...] | None = None

Analysis(kind="recodean.fesa", loading="LC1", options={"load_factor": 1.5})
```

## Staged analyses (later)

ReCoDeAn idea: FELA to find collapse, then FESA in steps. Model as a list of analyses with a
`depends_on` name. Not in v1.
