# S0 Decisions before code

[Plan](README.md) | Next: [S1](s1-core.md)

All settled 2026-12-06 as the leaning column below; see [decisions](decisions.md). Doc edits
below are applied.

| # | Decision | Options | Leaning |
|---|---|---|---|
| D1 | Data classes ([Q2](../41-open-questions.md)) | frozen `dataclass(slots=True, kw_only=True)` + own codec / pydantic | dataclasses |
| D2 | Registry ([Q3](../41-open-questions.md)) | explicit `register_*` / entry points / both | explicit now, entry points in S8 |
| D3 | **Stable names on all items** (GUI review) | items in `dict[str, Item]` keyed by name / `name` field in a list | dict keyed by name for every collection: domains, overlays, supports, loads, couplings too |
| D4 | **Where cross-references are checked** (GUI review) | constructors / `validate()` only | constructors check only their own fields; dangling names, kinds and mesh checks only in `validate()`, so a GUI can hold an incomplete spec |
| D5 | **Structured error references** (GUI review) | `path: str` / tuple of keys | `Issue.ref: tuple[str \| int, ...]` e.g. `("domains", "web", "material")`, plus `labels` and `tags` fields; string form only for printing |
| D6 | Mutability | frozen + `replace()` / mutable builder | frozen items; `ModelSpec.with_(...)` helpers for GUI edits |
| D7 | Keyword-only constructors | all kw-only / first arg positional | kw-only, except selector-like `Label(label, dim)` |
| D8 | Naming conventions | see [naming](naming.md) | settle N1-N6 now, rest at their stage |

## Doc changes if leanings hold

- [02-architecture](../02-architecture.md): `domains`, `overlays`, `supports`, `couplings` become
  dicts; load cases hold `dict[str, Load]`.
- [20-validation](../20-validation.md): `path: str` becomes `ref` tuple; drop "stage 1 runs
  in the builders".
- [01-principles](../01-principles.md): add "constructors validate locally, `validate()`
  globally".

## Pause

Are D3-D5 enough for the GUI, or does it also need ordering, comments or UI metadata on items?
