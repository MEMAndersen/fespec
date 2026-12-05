# 22 Serialization

[Index](../README.md) | Prev: [resolved-model](21-resolved-model.md) | Next: [reference-cases](30-reference-cases.md)

- `spec.to_json(path)` / `ModelSpec.from_json(path)`. Only the spec is serialized; the mesh
  has its own MSH 4.1 I/O in shapemesh, and resolved models are rebuilt.
- Polymorphic items carry a `kind` (or `type`) discriminator; lookup through the registry.
- Unknown kind on load: error naming the kind and the entry point group to install.
- Top-level `format_version`, semver string, same policy as ReCoDeAn snapshots: bump on
  breaking changes, additive optional fields do not bump. Keep a `docs/format-history.md`.
- Optional bundle: `.zip` with `model.json` + `mesh.msh` + shapemesh shape graph if shapemesh
  later serializes shapes.
- Implementation: frozen dataclasses with a small hand-written codec, or pydantic. See
  [open-questions](41-open-questions.md).
