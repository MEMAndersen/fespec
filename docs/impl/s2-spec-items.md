# S2 Spec items

[Plan](README.md) | Prev: [S1](s1-core.md) | Next: [S3](s3-json.md)

## Build

All items from [13](../13-materials.md)-[19](../19-analysis.md) as frozen classes, but only the
kinds R1-R3 need:

- Materials: `LinearElastic`, `PlateYieldMoments`, `Concrete`, `Steel`.
- Sections: `Thickness`, `Plate`.
- `Domain`, `SmearedReinforcement` overlay.
- `Support` + presets, `Frame` (`Basis` only; `Normal` in S5).
- `Load`, `Constant`, `LinearAlongPath`, `LoadCase`, `Combination`.
- `Analysis`.
- `ModelSpec` container and `validate(spec, registries=None)` for spec-only and registry rules.
- Test-only formulations registered in `tests/` (plate, disc) to validate R1, R3.

## Tests

R1 and R3 written as specs without a mesh; every spec-only rule in
[validation](../20-validation.md) has a failing case.

## Pause

- Count lines for R1 and R3. Over ~20 lines of model code: which default is missing?
- Did `Overlay` as a separate concept pay off, or should reinforcement be a section layer
  ([Q4](../41-open-questions.md))?
- Naming: [N7-N11, N14-N18](naming.md).
