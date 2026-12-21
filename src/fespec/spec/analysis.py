"""Analyses (see docs/19-analysis.md)."""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from fespec.spec._checks import JsonValue, freeze_map
from fespec.spec.names import check_name

__all__ = ["LOAD_FACTOR", "LOAD_FACTORS", "Analysis"]

LOAD_FACTOR = "load_factor"
"""Reserved option name: a fixed factor on the scaled loads (constant loads stay), e.g. FESA at
a given load level. Only kinds whose options dataclass declares it accept it."""
LOAD_FACTORS = "load_factors"
"""Reserved option name: a sequence of such factors, e.g. a load-deformation curve."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Analysis:
    """One analysis to run on the model.

    A fixed load level is an option, not part of the load case, so one case serves several
    analyses: ``analysis.with_options(load_factor=1.5)``. See `LOAD_FACTOR`.

    Attributes:
        kind: Registered analysis kind, e.g. ``"fela.lower_bound"``.
        loading: Name of a load case or combination.
        options: Checked against the kind's options dataclass.
        factors: Name of a `PartialFactorSet` in ``ModelSpec.factors``; None means no partial
            factors (1.0). ``resolve(spec, mesh, analysis=...)`` applies it.
    """

    kind: str
    loading: str
    options: Mapping[str, JsonValue] = field(default_factory=dict[str, JsonValue], hash=False)
    factors: str | None = None

    def __post_init__(self) -> None:
        check_name(self.kind, what="Analysis.kind")
        check_name(self.loading, what="Analysis.loading")
        if self.factors is not None:
            check_name(self.factors, what="Analysis.factors")
        object.__setattr__(self, "options", freeze_map(self.options, what="Analysis.options"))

    def with_options(self, **changes: JsonValue) -> "Analysis":
        """Return a copy with ``changes`` merged into ``options``.

        Validation still checks the result against the kind's options dataclass.
        """
        return replace(self, options={**self.options, **changes})
