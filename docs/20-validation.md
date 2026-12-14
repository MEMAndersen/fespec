# 20 Validation

[Index](../README.md) | Prev: [analysis](19-analysis.md) | Next: [resolved-model](21-resolved-model.md)

## Reporting

```python
@dataclass(frozen=True)
class Issue:
    code: str            # "label.missing", "domain.overlap", ...
    severity: Severity      # StrEnum: "error", "warning"
    ref: tuple[str | int, ...]   # ("domains", "web", "material"); stable names (D3, D5)
    message: str                 # human text; str(issue) prints ref + message
    labels: tuple[str, ...] = () # mesh labels involved
    tags: tuple[int, ...] = ()   # up to N element/node tags involved
```

`ValidationReport(issues)` with `errors`, `warnings`, `ok` and `under(*prefix)` (issues
for one item, e.g. `report.under("domains", "web")`, for a GUI). `resolve()` raises `ValidationError(report)` if any error.
`validate(spec, mesh=None, *, registries=None)` returns the report without raising; without a
mesh it runs stages 1-2 only.

## Stages

1. **Spec only** (no mesh, no registry): dangling names, duplicate names, value ranges.
2. **Registry**: unknown formulation/material/section/analysis kinds, wrong kinds combined,
   unknown components, missing required material fields.
3. **Mesh**: missing labels, wrong dim, empty selections, element types not accepted,
   planarity, domain overlaps and gaps, line path checks, support/load on nodes without that
   DOF.
4. **Analysis**: formulations supported by the analysis kind, load case exists, model not
   trivially unsupported (no supports at all: warning).

Constructors only check their own fields (D4). Stages 1-4 run in `validate()`; JSON load
reports document errors as `Issue`s with refs into the document.

## Codes (S2)

| Code | Stage | Meaning |
|---|---|---|
| `name.invalid` | 1 | dict key breaks the name rules |
| `name.ambiguous` | 1 | a load case and a combination share a name |
| `name.duplicate` | 1 | a load is both scaled and constant in one case |
| `ref.dangling` | 1 | material, section, frame, load case or loading not defined |
| `frame.required` | 1 | `un ut1 ut2` / `fn ft1 ft2` without a frame |
| `load_case.empty`, `supports.none` | 1 | warnings |
| `kind.unregistered` | 2 | item kind, formulation or analysis kind not registered |
| `target.dim`, `target.ambiguous` | 2 | selector dim vs formulation; plain overlay label with two possible dims |
| `material.kind`, `section.missing`, `section.unexpected`, `section.kind` | 2 | domain vs formulation |
| `options.invalid` | 2 | options do not build the params/options dataclass |
| `overlay.not_accepted` | 2 | no domain formulation accepts the overlay kind |
| `component.unknown` | 2 | support or load component no formulation in the model has |
| `analysis.formulation` | 2 | analysis kind does not support a domain's formulation |

Mesh stage (S4): `label.missing`, `label.dim`, `selection.empty`, `element_type.not_accepted`,
`domain.overlap`, `domain.gap`, `domain.plane`, `overlay.outside`. Overlap and gap issues list
up to 20 element tags.

S8: stage 2 `component.unknown` for non-global coupling components; mesh stage
`coupling.point` (the point selects not exactly one node), warning `coupling.unresolved` (a
consumer coupling kind fespec passes through).

S5: `support.component_missing` (with node tags, unless `skip_missing`), `support.conflict`,
S5: `dof.count_conflict` (formulations sharing an entity declare different slot counts),
`support.component_missing` (with node tags, unless `skip_missing`), `support.conflict`,
`frame.not_covering`, `frame.plane`, `frame.degenerate`, `frame.ambiguous`,
`frame.outward_from`, warnings `frame.kink`, `frame.no_host`.

Stage 2 checks components against all formulations in the spec; the per-node check needs
the mesh (S5).

## Carry over from plato

Overlap message with labels and tags, wrong-dim label lookup, line path branch/closed checks,
XY-plane check (now per formulation).
