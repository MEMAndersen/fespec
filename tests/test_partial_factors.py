"""Partial factors on material strengths (docs/13-materials.md, docs/19-analysis.md)."""

import math
from collections.abc import Callable
from dataclasses import replace

import pytest
from numpy.testing import assert_allclose
from shapemesh import Mesh

from fespec import (
    Analysis,
    Concrete,
    ConcretePartialFactors,
    ModelSpec,
    MohrCoulomb,
    MohrCoulombPartialFactors,
    PartialFactorSet,
    Registries,
    SpecError,
    Steel,
    SteelPartialFactors,
    ValidationError,
    design_materials,
    resolve,
    validate,
)
from fespec.io import spec_from_dict, spec_to_dict

RTOL = 1e-12

PERSISTENT = PartialFactorSet(
    kinds=(ConcretePartialFactors(fc=1.5, ft=1.5), SteelPartialFactors.uniform(1.15))
)
ACCIDENTAL = PartialFactorSet(
    kinds=(ConcretePartialFactors.uniform(1.2), SteelPartialFactors.uniform(1.0))
)


def _with_factors(spec: ModelSpec) -> ModelSpec:
    lb = spec.analyses["lb"]
    return spec.with_(
        factors={"persistent": PERSISTENT, "accidental": ACCIDENTAL},
        analyses={
            "uls": replace(lb, factors="persistent"),
            "als": replace(lb, factors="accidental"),
            "char": lb,
        },
    )


def _codes(spec: ModelSpec, regs: Registries) -> set[str]:
    return {issue.code for issue in validate(spec, registries=regs).issues}


def test_concrete_design_values():
    concrete = Concrete(fc=30.0, ft=2.0, nu_eff=0.6, Ec=33e3, k=4.0)
    design = ConcretePartialFactors(fc=1.5, ft=1.2).design(concrete)
    assert isinstance(design, Concrete)
    assert_allclose([design.fc, design.ft], [20.0, 2.0 / 1.2], rtol=RTOL)
    assert (design.nu_eff, design.Ec, design.k) == (0.6, 33e3, 4.0)


def test_steel_design_values_and_missing_fyc():
    same = SteelPartialFactors.uniform(1.15).design(Steel(fy=500.0, Es=200e3))
    assert isinstance(same, Steel)
    assert_allclose(same.fy, 500.0 / 1.15, rtol=RTOL)
    assert same.fyc is None
    assert same.Es == 200e3
    split = SteelPartialFactors(fy=1.15, fyc=1.25).design(Steel(fy=500.0))
    assert isinstance(split, Steel)
    assert split.fyc is not None
    assert_allclose(split.fyc, 400.0, rtol=RTOL)
    given = SteelPartialFactors(fyc=2.0).design(Steel(fy=500.0, fyc=300.0))
    assert isinstance(given, Steel)
    assert_allclose([given.fy, given.fyc or 0.0], [500.0, 150.0], rtol=RTOL)


def test_mohr_coulomb_factors_tan_phi():
    soil = MohrCoulomb(c=20.0, phi=math.radians(30.0), ft=1.0)
    design = MohrCoulombPartialFactors(c=1.25, tan_phi=1.25, ft=2.0).design(soil)
    assert isinstance(design, MohrCoulomb)
    assert_allclose(design.c, 16.0, rtol=RTOL)
    assert_allclose(math.tan(design.phi), math.tan(math.radians(30.0)) / 1.25, rtol=RTOL)
    assert_allclose(design.ft or 0.0, 0.5, rtol=RTOL)
    undrained = MohrCoulombPartialFactors.uniform(1.4).design(MohrCoulomb(c=50.0, phi=0.0))
    assert isinstance(undrained, MohrCoulomb)
    assert undrained.phi == 0.0
    assert undrained.ft is None


def test_uniform_and_defaults():
    assert ConcretePartialFactors.uniform(1.5) == ConcretePartialFactors(fc=1.5, ft=1.5)
    concrete = Concrete(fc=30.0)
    assert ConcretePartialFactors().design(concrete) == concrete


@pytest.mark.parametrize(
    ("make", "match"),
    [
        (lambda: ConcretePartialFactors(fc=0.9), r"ConcretePartialFactors\.fc must be >= 1"),
        (lambda: SteelPartialFactors(fy=math.nan), "finite"),
        (lambda: MohrCoulombPartialFactors.uniform(0.5), "divides the strength"),
        (
            lambda: PartialFactorSet(kinds=(SteelPartialFactors(), SteelPartialFactors())),
            "two entries",
        ),
        (lambda: ConcretePartialFactors().design(Steel(fy=500.0)), "applies to 'concrete'"),
    ],
)
def test_bad_factors_raise(make: Callable[[], object], match: str):
    with pytest.raises(SpecError, match=match):
        make()


def test_set_prefers_material_override():
    factor_set = PartialFactorSet(
        kinds=(ConcretePartialFactors.uniform(1.5),),
        materials={"special": ConcretePartialFactors.uniform(1.3)},
    )
    concrete = Concrete(fc=30.0)
    assert factor_set.for_material("special", concrete) == ConcretePartialFactors.uniform(1.3)
    assert factor_set.for_material("other", concrete) == ConcretePartialFactors.uniform(1.5)
    assert factor_set.for_material("bars", Steel(fy=500.0)) is None
    assert factor_set.design("bars", Steel(fy=500.0)) == Steel(fy=500.0)


def test_for_analysis_gives_design_materials(r3: ModelSpec, r3m: Mesh, regs: Registries):
    spec = _with_factors(r3)
    model = resolve(spec, r3m, registries=regs)
    assert model.analysis is None
    assert model.domain("beam").material == spec.materials["C30"]
    assert model.domain("beam").material_name == "C30"
    assert model.overlays[0].material_name == "B500"

    uls = model.for_analysis("uls")
    beam = uls.domain("beam").material
    assert isinstance(beam, Concrete)
    assert_allclose(beam.fc, 20.0, rtol=RTOL)
    assert beam.nu_eff == 0.6
    bars = uls.overlays[0].material
    assert isinstance(bars, Steel)
    assert_allclose(bars.fy, 500.0 / 1.15, rtol=RTOL)
    assert uls.materials["B500"] == bars
    assert uls.analysis == "uls"
    assert repr(uls).startswith("ResolvedModel(analysis='uls', nodes=")
    assert uls.spec.materials["C30"] == Concrete(fc=30.0, nu_eff=0.6)
    assert model.domain("beam").material == spec.materials["C30"]

    als_beam = model.for_analysis("als").domain("beam").material
    assert isinstance(als_beam, Concrete)
    assert_allclose(als_beam.fc, 25.0, rtol=RTOL)
    assert uls.for_analysis("als").domain("beam").material == als_beam
    assert model.for_analysis("char").domain("beam").material == spec.materials["C30"]


def test_view_shares_the_resolved_tables(r3: ModelSpec, r3m: Mesh, regs: Registries):
    model = resolve(_with_factors(r3), r3m, registries=regs)
    uls = model.for_analysis("uls")
    assert uls.index is model.index
    assert uls.dof_layout is model.dof_layout
    assert uls.topology is model.topology
    assert uls.load_cases is model.load_cases
    assert uls.domain("beam").blocks is model.domain("beam").blocks
    assert uls.overlays[0].blocks is model.overlays[0].blocks


def test_design_materials_without_a_model(r3: ModelSpec):
    spec = _with_factors(r3)
    materials = design_materials(spec, "als")
    concrete = materials["C30"]
    assert isinstance(concrete, Concrete)
    assert_allclose(concrete.fc, 25.0, rtol=RTOL)
    assert design_materials(spec, "char") == dict(spec.materials)


def test_view_default_loading_follows_analysis(r3: ModelSpec, r3m: Mesh, regs: Registries):
    spec = _with_factors(r3).with_(
        analyses={
            "uls": Analysis(kind="test.fela", loading="LC1", factors="persistent"),
            "als": Analysis(kind="test.fela", loading="ULS", factors="accidental"),
        }
    )
    model = resolve(spec, r3m, registries=regs)
    assert model.for_analysis("als").loading() is model.combinations["ULS"]
    assert model.for_analysis("uls").loading() is model.load_cases["LC1"]


def test_unknown_analysis(r3: ModelSpec, r3m: Mesh, regs: Registries):
    model = resolve(r3, r3m, registries=regs)
    with pytest.raises(KeyError, match="unknown analysis 'nope'"):
        model.for_analysis("nope")
    with pytest.raises(KeyError, match="unknown analysis 'nope'"):
        design_materials(r3, "nope")


def test_validation_of_factor_references(r3: ModelSpec, regs: Registries):
    spec = _with_factors(r3)
    assert _codes(spec, regs) == set()
    dangling = spec.with_item(
        "analyses", "x", Analysis(kind="test.fela", loading="LC1", factors="nope")
    )
    assert "ref.dangling" in _codes(dangling, regs)
    wrong_kind = spec.with_item(
        "factors",
        "bad",
        PartialFactorSet(materials={"C30": SteelPartialFactors(), "ghost": SteelPartialFactors()}),
    )
    assert {"factors.kind", "ref.dangling"} <= _codes(wrong_kind, regs)


def test_uncovered_material_warns(r3: ModelSpec, regs: Registries):
    concrete_only = PartialFactorSet(kinds=(ConcretePartialFactors.uniform(1.5),))
    spec = r3.with_(
        factors={"c": concrete_only},
        analyses={"lb": replace(r3.analyses["lb"], factors="c")},
    )
    report = validate(spec, registries=regs)
    assert report.ok
    (issue,) = [i for i in report.issues if i.code == "factors.not_covered"]
    assert "'B500'" in issue.message


def test_unregistered_factor_kind(r3: ModelSpec):
    regs = Registries()
    doc = spec_to_dict(_with_factors(r3))
    with pytest.raises(ValidationError) as info:
        spec_from_dict(doc, registries=regs)
    assert "kind.unregistered" in {i.code for i in info.value.report.issues}


def test_json_round_trip_and_bad_documents(r3: ModelSpec, regs: Registries):
    spec = _with_factors(r3)
    doc = spec_to_dict(spec)
    assert doc["factors"]["persistent"]["kinds"][0] == {"kind": "concrete", "fc": 1.5, "ft": 1.5}
    assert spec_from_dict(doc, registries=regs) == spec
    doc["factors"]["persistent"]["kinds"][0]["fcc"] = 1.5
    doc["factors"]["accidental"]["kinds"][0]["fc"] = 0.8
    with pytest.raises(ValidationError) as info:
        spec_from_dict(doc, registries=regs)
    codes = {(i.code, i.ref) for i in info.value.report.issues}
    assert ("doc.unknown_key", ("factors", "persistent", "kinds", 0, "fcc")) in codes
    assert ("doc.value", ("factors", "accidental")) in codes
