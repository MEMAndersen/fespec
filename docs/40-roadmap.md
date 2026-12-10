# 40 Roadmap

[Index](../README.md) | Prev: [reference-cases](30-reference-cases.md) | Next: [open-questions](41-open-questions.md)

| M | Content | Done when |
|---|---|---|
| M0 | Repo, CI, package skeleton, [tooling](04-tooling.md) (done), settle [open-questions](41-open-questions.md) Q1-Q3 | CI green on empty package |
| M1 | Spec dataclasses, selectors, registry, spec-only validation, JSON round trip | round trip tests for every item (drafted S1-S3, PRs 3-5) |
| M2 | `resolve()`: nodes, selectors, domains, overlays, DOF layout, supports, mesh validation | R1 and R3 tables resolve (drafted S4-S5, PRs 6-7) |
| M3 | Loads, distributions, line paths, load cases, combinations | R1, R2, R3 complete (drafted S6, PR 8) |
| M4 | Port plato onto the library (replace `model_specification.py`) | plato tests pass |
| M5 | Couplings: conforming embedded, rigid_to_point, frames | R4, R5 |
| M6 | Solids and self weight | R6 |
| M7 | Port ReCoDeAn `ProblemDefinition` onto the library | ReCoDeAn examples run |
| M8 | Shells, mixed models | R7, R8 |
| Later | Non-conforming embedding, ties, interfaces, springs, staged analyses, result package |

Stages, pause points and naming: [implementation plan](impl/README.md).

Porting plato early (M4) tests the API with the smallest real consumer before the big one.
