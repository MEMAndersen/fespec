# 22 Serialization

[Index](../README.md) | Prev: [resolved-model](21-resolved-model.md) | Next: [reinforced-sections](23-reinforced-sections.md)

- Free functions in `fespec.io` (N19, shapemesh style): `save_spec(spec, path)`,
  `load_spec(path)`, `spec_to_dict(spec)`, `spec_from_dict(data)`. Only the spec is
  serialized; the mesh has its own MSH 4.1 I/O in shapemesh, and resolved models are rebuilt.
- Document: `{"format": "fespec", "format_version": "0.12", "materials": {...}, ...}`. Empty
  collections and fields equal to their default are left out. A plain-string target stays a
  string; selectors are `{"label": n, "dim": d}`, `{"any_of": [...]}`, `{"all_of": [...]}`,
  `{"minus": [base, cut]}`.
- Reading collects every problem as an `Issue` with a ref into the document (`doc.*` codes,
  `kind.unregistered`) and raises one `ValidationError`.
- Polymorphic items carry a `kind` discriminator; lookup through `Registries`.
- Unknown kind on load: error naming the kind, close matches, and telling the user to import
  the package that registers it (entry point groups come in S9).
- `format_version` is `MAJOR.MINOR` (shapemesh policy): same major, minor up to ours is
  readable. See [format-history](format-history.md).
- Bundle (`{"spec": ..., "shapes": ..., "mesh_settings": ...}`) waits for shapemesh PR 11
  (shape graph JSON, still open). Spec-only until then.
- Implementation: frozen dataclasses with a small hand-written codec (D1), `fespec/io/codec.py`.
- Golden files: `tests/data/spec_v<MAJOR>.<MINOR>.json`, one per format version, written once
  with `save_spec(golden_spec())` and never edited. Tests check that every golden file still
  reads with all its content, that the writer reproduces the current one exactly (so any
  format change forces a version bump and a new file), and that `golden_spec()` uses every
  built-in kind, item, selector form and optional field. Dropping an old file means dropping
  read support for that version on purpose.
- A saved spec reads back equal: normalizing an already unit `Basis` axis changes nothing, and
  `options` keep JSON lists as lists.
