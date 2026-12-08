# S3 JSON

[Plan](README.md) | Prev: [S2](s2-spec-items.md) | Next: [S4](s4-resolve-domains.md)

## Build

- `io/codec.py` (not `json.py`, which would shadow the stdlib): `spec_to_dict`,
  `spec_from_dict`, `save_spec`, `load_spec`. Stdlib `json`.
- `kind` discriminator from the registry; unknown kind error names the entry point group.
- `format_version` `MAJOR.MINOR`, same policy as shapemesh (same major, minor up to ours);
  `docs/format-history.md`.
- Bundle: one JSON with `{"spec": ..., "shapes": ..., "mesh_settings": ...}` using shapemesh
  `shapes_to_dict` / `shapes_from_dict` from shapemesh PR 11 (open). If PR 11 is not merged,
  ship spec-only and add the bundle later.

## Tests

R1, R3 exact round trip; malformed documents give `Issue` refs into the document.
Golden file `tests/data/spec_v0.1.json` (S3 review): still reads, writer drift, coverage.

## Pause

- Did any spec field resist serialization (a callable, a numpy value, a class reference)?
  That is a design smell, not a codec problem.
- Should the bundle be the main file format, so a GUI saves one file?
