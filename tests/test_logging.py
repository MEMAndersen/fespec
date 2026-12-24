"""What `resolve` logs, and that fespec leaves the logging setup to the application."""

import logging

import pytest
from shapemesh import Mesh

from fespec import LoadCase, ModelSpec, Registries, ValidationError, resolve


def test_resolve_logs_warnings_and_one_line_with_the_size(
    r3: ModelSpec, r3m: Mesh, regs: Registries, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.INFO, logger="fespec")
    spec = r3.with_item("load_cases", "empty", LoadCase())
    model = resolve(spec, r3m, registries=regs)
    *warnings, info = caplog.records
    assert model.report.warnings
    assert [r.getMessage() for r in warnings] == [str(i) for i in model.report.warnings]
    assert {r.levelno for r in warnings} == {logging.WARNING}
    assert info.levelno == logging.INFO
    size = f"{len(model.report.warnings)} warnings"
    assert f"{model.dof_layout.size} DOFs, {size}" in info.getMessage()
    assert info.name.startswith("fespec.")


def test_errors_are_raised_and_not_logged(
    r3: ModelSpec, r3m: Mesh, regs: Registries, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.DEBUG, logger="fespec")
    spec = r3.with_(load_cases={"empty": LoadCase()}, materials={})
    with pytest.raises(ValidationError):
        resolve(spec, r3m, registries=regs)
    assert not caplog.records


def test_no_handlers_or_levels_are_set():
    logger = logging.getLogger("fespec")
    assert not logger.handlers
    assert logger.level == logging.NOTSET
