import inspect
from dataclasses import replace

from fespec import AnyOf, Label, ModelSpec, Registries, validate
from fespec.targets import domain_selector, load_selector, overlay_selector

from .conftest import r1_spec, r3_spec


def test_reference_specs_validate_clean(
    r1: ModelSpec, r2: ModelSpec, r3: ModelSpec, regs: Registries
):
    for spec in (r1, r2, r3):
        report = validate(spec, registries=regs)
        assert report.issues == (), str(report)


def test_reference_specs_are_short():
    # Pause check (docs/impl/s2-spec-items.md): about 20 lines of model code each.
    for fn in (r1_spec, r3_spec):
        lines = inspect.getsource(fn).splitlines()
        assert len(lines) <= 30, fn.__name__


def test_unknown_formulation_without_test_registry(r1: ModelSpec):
    report = validate(r1)
    assert [i.code for i in report.errors] == ["kind.unregistered", "kind.unregistered"]
    assert report.errors[0].ref == ("domains", "plate", "formulation")


def test_targets_apply_shorthand(r1: ModelSpec, r3: ModelSpec, regs: Registries):
    assert domain_selector(r1.domains["plate"], regs) == Label("domain", 2)
    assert domain_selector(r1.domains["plate"], Registries()) is None
    assert overlay_selector(r3.overlays["h_bars"], r3, regs) == Label("beam", 2)
    assert overlay_selector(r3.overlays["h_bars"], r3, Registries()) is None
    load = r1.load_cases["LC1"].scaled["p"]
    assert load_selector(load) == Label("domain", 2)
    framed = AnyOf(Label("a", 2), Label("b", 2))
    assert overlay_selector(replace(r3.overlays["h_bars"], target=framed), r3, regs) is framed
    assert domain_selector(replace(r1.domains["plate"], target=framed), regs) is framed
