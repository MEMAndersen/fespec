# 04 Tooling

[Index](../README.md) | Prev: [authoring](03-authoring.md) | Next: [mesh-link](10-mesh-link.md)

All configuration lives in [pyproject.toml](../pyproject.toml). Baseline is shapemesh's setup,
tightened where a spec library benefits.

| Concern | Tool | Setting |
|---|---|---|
| Python | CPython | `>=3.13`, `.python-version` pins 3.13 for dev |
| Packaging, env, lock | uv | `uv.lock` committed, dev tools in `[dependency-groups].dev` |
| Build backend | hatchling | version read from `src/fespec/__init__.py`; MIT license via `license`/`license-files` |
| Distribution | sdist + wheel | sdist holds only `src/`, `tests/`, `README.md`, `LICENSE`, `CHANGELOG.md`; `docs/` and `CLAUDE.md` stay in the repository |
| Layout | src | `src/fespec/`, ships `py.typed` |
| Lint | ruff | shapemesh rule set plus `D PL PT PIE RET RSE ARG PTH TC FBT SLF TID ICN ISC ERA PERF FURB NPY PGH S EM LOG G` |
| Docstrings | ruff `D` | google convention |
| Format | ruff format | line length 100; `docs/` excluded (sketches, not code) |
| Types | pyright | `strict` on `src` and `tests`, plus unnecessary-ignore, implicit-override, import-cycle checks |
| Tests | pytest | warnings are errors, strict markers/config, strict xfail, `importlib` import mode |
| Coverage | pytest-cov | branch coverage on `fespec` |
| Release | GitHub Actions | `release.yml` on `v*` tags: build, check tag = version, check sdist contents, `twine check`, publish with PyPI trusted publishing |
| CI | GitHub Actions | quality job (ruff, format, pyright) + tests on Linux/macOS/Windows, 3.13 and 3.14 (pull requests run macOS on 3.13 only; pushes to main run the full matrix); stale runs on a branch are cancelled |

## Rule notes

- Tests skip `ANN`, `D`, `S101` (assert), `PLR2004`, `SLF001`, `FBT`.
- Ignored everywhere: `ANN401` (numpy/shapemesh boundary), `D105`, `D107` (document init args
  on the class), `PLR0913` (spec constructors take many keyword args), `PLR2004` (FE code is
  full of meaningful small integers), `ISC001` (conflicts with the formatter).
- `RUF001`-`RUF003` catch ambiguous unicode, which backs the "no special characters" rule.
- `FBT` forces boolean flags to be keyword-only in the public API.
- `TID` bans `from .. import`; sibling relative imports are allowed.

## Commands

```
uv sync                         # create .venv with dev tools
uv run ruff check --fix .
uv run ruff format .
uv run pyright
uv run pytest
uv run pytest --cov
```

## Releasing

1. Bump `__version__` in `src/fespec/__init__.py` and move the `Unreleased` entry in
   `CHANGELOG.md` to the version and date.
2. Run the checks above, then merge to `main`.
3. Tag the merge commit `vX.Y.Z` and push the tag. The release workflow builds, checks and
   publishes to PyPI. It fails without publishing if the tag and `__version__` differ.

One-time setup: on PyPI, add a trusted publisher for the `fespec` project with owner
`MEMAndersen`, repository `fespec`, workflow `release.yml` and environment `pypi`; on GitHub,
create the `pypi` environment (optionally with required reviewers).
