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
`validate(spec, mesh)` returns the report without raising.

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

## Carry over from plato

Overlap message with labels and tags, wrong-dim label lookup, line path branch/closed checks,
XY-plane check (now per formulation).
