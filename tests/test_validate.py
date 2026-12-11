from dataclasses import dataclass, replace

from shapemesh import ElementType

from fespec import (
    LOAD_FACTOR,
    Analysis,
    AnalysisKind,
    Basis,
    Carrier,
    Combination,
    Dof,
    Domain,
    Label,
    Load,
    LoadCase,
    ModelSpec,
    Per,
    Plate,
    Registries,
    Slots,
    SmearedReinforcement,
    Steel,
    Support,
    Thickness,
    validate,
)

from .conftest import DISC, PLATE

TOP = Label("top_edge", 1)


def _codes(spec: ModelSpec, regs: Registries) -> list[tuple[str, tuple[str | int, ...]]]:
    return [(i.code, i.ref) for i in validate(spec, registries=regs)]


def _load(**kw: object) -> Load:
    args: dict[str, object] = {"target": TOP, "components": {"fy": -1.0}} | kw
    return Load(**args)  # pyright: ignore[reportArgumentType]


# -- stage 1: spec only ------------------------------------------------------


def test_invalid_key(r3: ModelSpec, regs: Registries):
    spec = r3.with_item("sections", " bad", Thickness(t=0.1))
    assert ("name.invalid", ("sections", " bad")) in _codes(spec, regs)


def test_dangling_references(r3: ModelSpec, regs: Registries):
    spec = r3.with_(
        domains={
            "beam": Domain(target="beam", formulation=DISC.name, material="C35", section="t1")
        },
        overlays={"h": SmearedReinforcement(target="beam", material="B550", rho=0.01)},
        supports={"s": Support(target=TOP, restrained=("uy",), frame="local")},
        combinations={"ULS": Combination(factors={"LC9": 1.0})},
        analyses={"lb": Analysis(kind="test.fela", loading="SLS")},
    )
    codes = _codes(spec, regs)
    for ref in [
        ("domains", "beam", "material"),
        ("domains", "beam", "section"),
        ("overlays", "h", "material"),
        ("supports", "s", "frame"),
        ("combinations", "ULS", "factors", "LC9"),
        ("analyses", "lb", "loading"),
    ]:
        assert ("ref.dangling", ref) in codes
    issue = next(i for i in validate(spec, registries=regs) if i.ref[-1] == "material")
    assert "unknown material 'C35' (known: B500, C30)" in issue.message


def test_ambiguous_loading_name(r3: ModelSpec, regs: Registries):
    spec = r3.with_item("combinations", "LC1", Combination(factors={"LC1": 1.0}))
    assert ("name.ambiguous", ("combinations", "LC1")) in _codes(spec, regs)


def test_load_named_twice_in_one_case(r3: ModelSpec, regs: Registries):
    spec = r3.with_(load_cases={"LC1": LoadCase(scaled={"q": _load()}, constant={"q": _load()})})
    assert ("name.duplicate", ("load_cases", "LC1", "constant", "q")) in _codes(spec, regs)


def test_load_names_and_frames(r3: ModelSpec, regs: Registries):
    spec = r3.with_(
        load_cases={
            "LC1": LoadCase(scaled={"": _load(frame="n"), "f": _load(components={"fn": 1})})
        }
    )
    codes = _codes(spec, regs)
    assert ("name.invalid", ("load_cases", "LC1", "scaled", "")) in codes
    assert ("ref.dangling", ("load_cases", "LC1", "scaled", "", "frame")) in codes
    assert ("frame.required", ("load_cases", "LC1", "scaled", "f")) in codes


def test_local_support_components_need_frame(r3: ModelSpec, regs: Registries):
    spec = r3.with_item("supports", "n", Support(target=TOP, restrained=("un",)))
    assert ("frame.required", ("supports", "n")) in _codes(spec, regs)
    framed = spec.with_item("frames", "f", Basis(e1=(1.0, 0.0))).with_item(
        "supports", "n", Support(target=TOP, restrained=("un",), frame="f")
    )
    assert validate(framed, registries=regs).ok


def test_warnings(r3: ModelSpec, regs: Registries):
    spec = r3.with_(supports={}, load_cases={"LC1": LoadCase()})
    report = validate(spec, registries=regs)
    assert report.ok
    assert [(i.code, i.ref) for i in report.warnings] == [
        ("load_case.empty", ("load_cases", "LC1")),
        ("supports.none", ("supports",)),
    ]


# -- stage 2: registry -------------------------------------------------------


def test_unregistered_item_kinds(r3: ModelSpec):
    bare = Registries()
    codes = _codes(r3, bare)
    assert ("kind.unregistered", ("materials", "C30")) in codes
    assert ("kind.unregistered", ("sections", "t200")) in codes
    assert ("kind.unregistered", ("domains", "beam", "formulation")) in codes
    assert ("kind.unregistered", ("overlays", "h_bars")) in codes
    assert ("kind.unregistered", ("analyses", "lb", "kind")) in codes


def test_unregistered_frame_kind(r3: ModelSpec):
    regs = Registries.with_builtins()
    regs.frames.unregister("basis")
    spec = r3.with_item("frames", "f", Basis(e1=(1.0, 0.0)))
    assert ("kind.unregistered", ("frames", "f")) in _codes(spec, regs)


def test_domain_rules(r3: ModelSpec, regs: Registries):
    spec = r3.with_(
        domains={
            "d1": Domain(target=TOP, formulation=DISC.name, material="B500", section="t200"),
            "d2": Domain(target="beam", formulation=DISC.name, material="C30"),
            "d3": Domain(target="p", formulation=PLATE.name, material="m", section="t200"),
        },
        materials={**r3.materials, "m": r3.materials["C30"]},
    )
    codes = _codes(spec, regs)
    assert ("target.dim", ("domains", "d1", "target")) in codes
    assert ("material.kind", ("domains", "d1", "material")) in codes
    assert ("section.missing", ("domains", "d2", "section")) in codes
    assert ("section.unexpected", ("domains", "d3", "section")) in codes


def test_section_kind(r3: ModelSpec, regs: Registries):
    spec = r3.with_item("sections", "t200", Plate(t=0.2))
    assert ("section.kind", ("domains", "beam", "section")) in _codes(spec, regs)


@dataclass(frozen=True)
class DiscOptions:
    order: int = 2

    def __post_init__(self) -> None:
        if self.order not in {1, 2}:
            msg = "order must be 1 or 2"
            raise ValueError(msg)


def test_domain_options(r3: ModelSpec, regs: Registries):
    regs.formulations.register(replace(DISC, params=DiscOptions), replace=True)
    ok = r3.with_item("domains", "beam", _beam(options={"order": 1}))
    assert validate(ok, registries=regs).ok
    for options in ({"order": 3}, {"bogus": 1}):
        bad = r3.with_item("domains", "beam", _beam(options=options))
        assert ("options.invalid", ("domains", "beam", "options")) in _codes(bad, regs)


def test_options_without_params(r3: ModelSpec, regs: Registries):
    bad = r3.with_item("domains", "beam", _beam(options={"order": 1}))
    issues = validate(bad, registries=regs).errors
    assert [i.code for i in issues] == ["options.invalid"]
    assert "no options accepted" in issues[0].message


def test_overlay_rules(r1: ModelSpec, r3: ModelSpec, regs: Registries):
    spec = r1.with_(
        materials={**r1.materials, "s": Steel(fy=500.0)},
        overlays={"o": SmearedReinforcement(target="domain", material="s", rho=0.01)},
    )
    assert ("overlay.not_accepted", ("overlays", "o")) in _codes(spec, regs)
    bar = replace(
        DISC,
        name="test.bar",
        dim=1,
        element_types=frozenset({ElementType.LINE2}),
        dofs={Carrier.VERTEX: Slots(Dof.UX, Dof.UY)},
    )
    regs.formulations.register(bar)
    two_dims = r3.with_item(
        "domains", "bars", Domain(target="bars", formulation="test.bar", material="C30")
    )
    assert ("target.ambiguous", ("overlays", "h_bars", "target")) in _codes(two_dims, regs)


def test_unknown_components(r3: ModelSpec, regs: Registries):
    spec = r3.with_(
        supports={"s": Support(target=TOP, restrained=("uz",))},
        load_cases={"LC1": LoadCase(scaled={"q": _load(components={"mz": 1.0})})},
    )
    codes = _codes(spec, regs)
    assert ("component.unknown", ("supports", "s")) in codes
    assert ("component.unknown", ("load_cases", "LC1", "scaled", "q", "components")) in codes


def test_presets_skip_missing_components(r3: ModelSpec, regs: Registries):
    spec = r3.with_item("supports", "c", Support.clamped(TOP))
    assert validate(spec, registries=regs).ok


def test_plain_string_load_target(r3: ModelSpec, regs: Registries):
    load = Load(target="top_edge", per=Per.LENGTH, components={"fy": -1.0})
    spec = r3.with_(load_cases={"LC1": LoadCase(scaled={"q": load})})
    assert validate(spec, registries=regs).ok


def test_analysis_rules(r1: ModelSpec, regs: Registries):
    @dataclass(frozen=True)
    class Opts:
        solver: str = "clarabel"

    regs.analyses.register(
        AnalysisKind(name="disc.only", formulations=frozenset({DISC.name}), options=Opts)
    )
    spec = r1.with_(analyses={"a": Analysis(kind="disc.only", loading="LC1", options={"x": 1})})
    codes = _codes(spec, regs)
    assert ("analysis.formulation", ("analyses", "a", "kind")) in codes
    assert ("options.invalid", ("analyses", "a", "options")) in codes


def _beam(**kw: object) -> Domain:
    args: dict[str, object] = {
        "target": "beam",
        "formulation": DISC.name,
        "material": "C30",
        "section": "t200",
    } | kw
    return Domain(**args)  # pyright: ignore[reportArgumentType]


def test_report_refs_are_tuples(r3: ModelSpec, regs: Registries):
    spec = r3.without_item("materials", "C30")
    issue = validate(spec, registries=regs).errors[0]
    assert issue.ref == ("domains", "beam", "material")
    assert str(issue).startswith("error: domains.beam.material:")


def test_load_factor_is_an_analysis_option(r3: ModelSpec, regs: Registries):
    @dataclass(frozen=True)
    class FesaOptions:
        load_factor: float = 1.0
        load_factors: tuple[float, ...] | None = None

    names = frozenset({DISC.name})
    regs.analyses.register(AnalysisKind(name="test.fesa2", formulations=names, options=FesaOptions))
    base = Analysis(kind="test.fesa2", loading="LC1")
    at = base.with_options(load_factor=1.5)
    assert at.options == {LOAD_FACTOR: 1.5}
    assert base.options == {}
    assert at.with_options(load_factor=2.0).options[LOAD_FACTOR] == 2.0
    assert validate(r3.with_(analyses={"sls": at}), registries=regs).ok
    # The FELA test kind declares no options, so it rejects a load factor.
    fela = r3.analyses["lb"].with_options(load_factor=1.5)
    assert ("options.invalid", ("analyses", "lb", "options")) in _codes(
        r3.with_(analyses={"lb": fela}), regs
    )


def test_load_components_by_per(r1: ModelSpec, regs: Registries):
    plate = replace(PLATE, load_components_by_per={Per.AREA: ("fz",)})
    regs.formulations.register(plate, replace=True)
    area = Load(target="domain", per=Per.AREA, components={"mx": 1.0})
    spec = r1.with_(load_cases={"LC1": LoadCase(scaled={"m": area})})
    assert _codes(spec, regs) == [
        ("component.unknown", ("load_cases", "LC1", "scaled", "m", "components"))
    ]
    line = Load(target=Label("edge12", 1), per=Per.LENGTH, components={"mx": 1.0})
    spec = r1.with_(load_cases={"LC1": LoadCase(scaled={"m": line})})
    assert validate(spec, registries=regs).ok
