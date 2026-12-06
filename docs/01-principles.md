# 01 Principles

[Index](../README.md) | Prev: [scope](00-scope.md) | Next: [architecture](02-architecture.md)

1. **Spec is plain data.** Frozen, hashable where possible, JSON-serializable, no numpy, no
   mesh objects, no solver objects. Builders are optional sugar on top.
2. **Mesh link by label only.** The spec names shapemesh physical groups `(label, dim)`.
   Never element tags, node tags or coordinates (except where geometry is the data, e.g. a
   load path start point).
3. **Nothing hard-wired to one model kind.** DOF components, load components, stress
   components, element types and materials are declared by registered types, not by
   enums in the core (see [dofs](11-dofs.md), [formulations](12-formulations.md)).
4. **Open for extension by registry.** Consumers register formulations, material models and
   section types. Core never imports a consumer.
5. **Resolve, don't solve.** The library stops at index tables and validated parameters.
6. **Fail with everything.** Validation collects all problems with labels and tags in the
   message, then raises one error (see [validation](20-validation.md)).
7. **Rows, not tags, after resolve.** Resolved data uses zero-based row indices; tags are kept
   alongside for reporting only (as in plato).
8. **3D coordinates always.** Planar models are checked by the formulation, not assumed by
   the core.
9. **Local checks on construction, global checks in `validate()`.** Constructors check only
   their own fields (D4). Dangling names, registry kinds and mesh checks run in `validate()`,
   so an incomplete spec can exist (GUI). `resolve()` always validates.
10. **Frozen, keyword-only.** Items are frozen (D6) and take keyword-only arguments (D7),
    except selectors such as `Group("web", 2)`.
11. **Small public API.** `ModelSpec`, the spec item types, `resolve`, `ResolvedModel`,
   registries, errors.
