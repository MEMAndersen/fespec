# 20 Validation

[Index](../README.md) | Prev: [analysis](19-analysis.md) | Next: [resolved-model](21-resolved-model.md)

## Reporting

```python
@dataclass(frozen=True)
class Issue:
    code: str            # "label.missing", "domain.overlap", ...
    severity: Literal["error", "warning"]
    path: str            # "domains[2].target", "load_cases.LC1.scaled[0]"
    message: str         # includes labels and up to N element/node tags
```

`ValidationReport(issues)`. `resolve()` raises `ValidationError(report)` if any error.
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

Stage 1 runs in the builders and on JSON load too.

## Carry over from plato

Overlap message with labels and tags, wrong-dim label lookup, line path branch/closed checks,
XY-plane check (now per formulation).
