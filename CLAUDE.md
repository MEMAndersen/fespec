# CLAUDE.md

Guidance for AI-assisted implementation of this repository.

- Planning lives in `docs/`. Start from [README.md](README.md). Treat the docs as the spec;
  if code must diverge, update the doc in the same change.
- Python 3.13+, strict typing (pyright strict), numpy arrays for all bulk data.
- Tooling is in `pyproject.toml` and described in [tooling](docs/04-tooling.md). Before
  committing run `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`,
  `uv run pytest`. Do not loosen lint or type settings to make code pass.
- Package management with `uv`. Lint/format with `ruff`. Tests with `pytest`.
- Google-style docstrings. Imports at module top. No emojis or special characters in `.py` files.
- Spec objects are frozen and hold no numpy arrays and no mesh references (see
  [principles](docs/01-principles.md)).
- Every validation failure goes into a `ValidationReport`; do not raise on the first error
  (see [validation](docs/20-validation.md)).
- Tests: `numpy.testing.assert_allclose`, tolerances as module constants. Each reference case in
  [reference-cases](docs/30-reference-cases.md) becomes an integration test.
- Suggest commit messages in past tense ("Added", "Fixed").
