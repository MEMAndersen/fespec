# 12 Formulations (element registry)

[Index](../README.md) | Prev: [dofs](11-dofs.md) | Next: [materials](13-materials.md)

A **formulation** is a named element family the consumer implements. The spec refers to it
by name; the registry holds its declaration. The library never runs element code.

## Declaration

```python
@dataclass(frozen=True)
class FormulationInfo:
    name: str                          # "plate.kirchhoff.lb", "disc.stress.tri6"
    dim: int                           # topological dim of host elements: 1, 2, 3
    element_types: frozenset[ElementType]   # shapemesh types accepted
    dof_components: tuple[str, ...]    # see dofs
    load_components: tuple[str, ...]   # accepted conjugate loads (usually from dofs)
    section_kinds: frozenset[str]      # accepted section kinds, empty = none needed
    material_kinds: frozenset[str]     # accepted material kinds
    plane: Literal["xy", "any"] = "any"   # geometric requirement checked at resolve
    params: type | None = None         # optional per-domain options dataclass
```

## Registry

```python
register_formulation(info)          # by consumers, at import or via entry point
get_formulation(name) -> FormulationInfo
```

- Entry point group `femspec.formulations` so installing a consumer makes its names known.
- Unknown names during validation give a clear error listing known names.
- The spec can be built and serialized without the registry. Validation needs it.

## Why names not classes

Spec stays plain data and JSON safe. ReCoDeAn stored classes (`TriElement`,
`FELAReinforcedConcretePlaneStress`) and had to map class names back on load.

## Analysis family

A formulation does not say FELA or FESA. The consumer decides which formulations it
supports per analysis type; [analysis](19-analysis.md) checks that.
