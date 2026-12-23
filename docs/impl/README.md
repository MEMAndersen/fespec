# Implementation plan

[Index](../../README.md) | [Roadmap](../40-roadmap.md) | [Naming](naming.md) | [Decisions](decisions.md)

Small stages, one PR each. Every stage ends with a **pause**: we stop, review, and change the
outline docs before the next stage if something felt forced.

| Stage | Content | Roadmap | Reference check |
|---|---|---|---|
| [S0](s0-decisions.md) | Settle decisions that shape every class | M0 | none |
| [S1](s1-core.md) | Names, selectors, issues, registry skeleton | M1 | unit tests |
| [S2](s2-spec-items.md) | All spec item types, `ModelSpec`, `validate(spec)` | M1 | R1, R3 written as specs (no mesh) |
| [S3](s3-json.md) | JSON codec, format version, bundle with shapemesh shapes | M1 | R1, R3 round trip |
| [S4](s4-resolve-domains.md) | `resolve()`: mesh tables, selectors, domains, overlays | M2 | R1, R3 tables |
| [S5](s5-resolve-dofs.md) | DOF layout (node carrier), frames, supports | M2 | R1, R3 supports |
| [S6](s6-resolve-loads.md) | Loads, distributions, line paths, cases, combinations | M3 | R1, R2, R3 complete |
| [S7](s7-plate-port.md) | Port the plate solver onto fespec (in its own repo) | M4 | its tests pass |
| [S8](s8-couplings.md) | Couplings: `kinematic` with constraint rows | M5 | R5 |
| [S9](s9-embedded-bars.md) | Embedded bars: bond, anchorage, segments per host element | M5 | R4, R6 bars |
| [rotations](local-rotations.md) | Local rotations `rn rt1 rt2` and moments `mn mt1 mt2` (unnumbered, small) | M5 | rotated plate symmetry in the plate solver |
| [later](s8-later.md) | Solids, RC solver port, edge/face carriers, shells | M5-M8 | R6-R8 |

## Pause protocol

At the end of each stage, before merging, answer in the PR description:

1. **Forced?** Did any code bend to fit a doc, or did a doc describe something no reference
   case needed? Name it.
2. **Verbosity.** Is the reference spec for this stage still short? (see
   [authoring](../03-authoring.md))
3. **Naming.** Which names in [naming](naming.md) felt wrong in use? Propose changes.
4. **Outline changes.** List doc edits made in this PR, or proposed for the next.
5. **Decision log.** Add settled items to [decisions](decisions.md).

Then Mads decides: continue, adjust the outline first, or defer something.

## Rules for every stage

- Docs are the spec. If code diverges, change the doc in the same PR.
- Public names are provisional until their stage's pause; after that, changing them is a
  decision log entry.
- Nothing from a later stage is stubbed "for later". Build only what the stage's reference
  check needs.
