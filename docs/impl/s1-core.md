# S1 Core

[Plan](README.md) | Prev: [S0](s0-decisions.md) | Next: [S2](s2-spec-items.md)

## Build

| Module | Content |
|---|---|
| `errors.py` | `FespecError`, `SpecError`, `ValidationError(report)` |
| `validation/issues.py` | `Issue`, `Severity`, `ValidationReport` (D5) |
| `spec/names.py` | name rules (non-empty, no quotes/newlines, like shapemesh labels) |
| `spec/selectors.py` | `Label(label, dim)`, `Union`, `Intersection`, `Difference`; equality, hashing, `labels()` |
| `kinematics.py` | `Dof`, `LoadComp` `StrEnum`, conjugate map, `Carrier` |
| `registry.py` | `Registry[T]` generic; instances for formulations, materials, sections, overlays, analyses; `Formulation` |

## Tests

Selector algebra and equality, name rules, enum string behaviour, registry duplicate/unknown
errors with known names listed.

## Pause

- Is the plain-string shorthand rule ([mesh-link](../10-mesh-link.md)) easy to explain in
  error messages?
- Is one generic `Registry[T]` clearer than five functions?
- Naming: [N1-N6, N12, N13](naming.md).
