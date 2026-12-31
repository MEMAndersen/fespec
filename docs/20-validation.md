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

## Logging

`resolve()` logs to Python's `logging`, under the logger `fespec`: each warning of the report at
level `WARNING`, and one line with the element count, DOF count and time at level `INFO`. fespec
adds no handlers and sets no levels. Without any setup Python therefore prints the warnings to
standard error and nothing else. `logging.getLogger("fespec").setLevel(logging.ERROR)` silences
them; they stay on `model.report`. Errors are raised, not logged. `validate()` logs nothing, since
it returns the report.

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
| `factors.kind` | 2 | a per-material partial factor entry of another kind than the material |
| `factors.not_covered` | 2 | warning: an analysis's factor set has no entry for a used material (factor 1.0) |

A partial factor below 1 is a `SpecError` in the constructor, so reading JSON reports it as
`doc.value`. `ref.dangling` also covers `Analysis.factors` and per-material factor names.
`for_analysis` and `design_materials` raise `KeyError` for an unknown analysis name.

Mesh stage (S4): `label.missing`, `label.dim`, `selection.empty`, `element_type.not_accepted`,
`domain.overlap`, `domain.gap`, `domain.plane`, `overlay.outside`. Overlap and gap issues list
up to 20 element tags.

S8: stage 2 `component.unknown` for non-global coupling components; mesh stage
`coupling.point` (the point selects not exactly one node), warning `coupling.unresolved` (a
consumer coupling kind fespec passes through).

Smeared reinforcement: mesh stage `overlay.direction` (a layer in a solid without a `direction`, or
one that leaves the XY plane of its domain).

Beams: `ref.dangling` and `section.kind` for the `Bar` section of `BeamBars`; mesh stage `section.up`
(the section's `up` runs along a beam) and `overlay.position` (bars that lie outside
the beam section or do not fit in it, also along a taper).

Reinforced sections: stage 2 `section.taper` (a formulation without tapers, or sections of different
shapes) and `coupling.averaging_width` (missing for bars in a plate, or given without one). Mesh stage
warning `coupling.averaging_width` (bars further apart than a third of it).

Plates: mesh stage `overlay.position` for `PlateBars` in a plate without a thickness, or outside it.
`section.missing` is left out for the material kinds in `Formulation.section_optional_for`.

S9 (embedded bars): `ref.dangling` covers hosts and their bonds, material and section; stage 2
`material.kind` and `section.kind` when they are of the wrong kind, `section.perimeter` (a bond
strength on a section without a perimeter), `coupling.host_dim` (a beam or
plate whose formulation takes no bars in its section, or hosts of both sorts), `coupling.continued` (a bar continues into something that is not a kinematic coupling, or
that does not carry its force); mesh stage `coupling.outside` (part of a bar lies in no host,
with the line and coordinates) and `coupling.host_type` (element types that bars cannot be split by, e.g.
prisms), warning `coupling.free_end` (a free end where a support or coupling holds the host along
the bar). `factors.not_covered` also looks at the bars' material and bonds.

S5: `dof.count_conflict` (formulations sharing an entity declare different slot counts),
`support.component_missing` (with node tags, unless `skip_missing`), `support.conflict`,
`frame.not_covering`, `frame.plane`, `frame.degenerate`, `frame.ambiguous`,
`frame.outward_from`, warnings `frame.kink`, `frame.no_host`.

Pressures: `ref.dangling` covers `Load.into`; mesh stage `pressure.side` (the target bounds no domain
element, or has them on both sides without `into`), `pressure.plane` (a curve outside the XY plane) and
`pressure.element` (an element type without shape functions here).
Self weight: mesh stage `weight.material` (no `unit_weight`), `weight.section` (the section gives no
thickness or area) and `weight.domain` (elements outside all domains).

Stage 2 checks components against all formulations in the spec; the per-node check needs
the mesh (S5).

Planned, mesh stage: `interface.trace_mismatch` (error). It applies to an **interface**, an edge
between 2D elements or a face between 3D elements, where the adjacent elements belong to two
domains whose formulations declare different [traces](12-formulations.md#traces-planned) for an
action both carry, and no `tie` coupling covers the entity. The rule:
- Reports one issue per domain pair and action, with up to 20 node tags of the interface and
  the hint "add a tie or use compatible formulations".
- Does not flag free boundaries, where only one side exists; there a one-sided row is the
  normal traction-free case.
- Does not flag lower-dim domains on the entity (a bar along a disc edge, a beam on a shell
  edge). They add to the joint and do not separate two sides; S9 and the gap rule treat them the
  same way.
- Uses only declarations and topology (entity to adjacent elements). Numerical checks that need
  element math, such as a loaded row that assembles to zero, stay in the consumer.

## Checks for plates

Overlap message with labels and tags, wrong-dim label lookup, line path branch/closed checks,
XY-plane check (now per formulation).
