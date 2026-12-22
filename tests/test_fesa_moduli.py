"""FESA moduli on Concrete and Steel (docs/13-materials.md)."""

from collections.abc import Callable

import pytest
from numpy.testing import assert_allclose
from shapemesh import Mesh

from fespec import (
    Analysis,
    Concrete,
    ConcretePartialFactors,
    ModelSpec,
    PartialFactorSet,
    Registries,
    SpecError,
    Steel,
    ValidationError,
    resolve,
)
from fespec.io import spec_from_dict, spec_to_dict

RTOL = 1e-12


def test_concrete_defaults_follow_recodean():
    concrete = Concrete(fc=30.0, Ec=30e3, Hc=3e3)
    assert (concrete.Gc, concrete.Hgc) == (None, None)
    filled = concrete.with_defaults()
    assert_allclose([filled.Gc or 0.0, filled.Hgc or 0.0], [15e3, 1.5e3], rtol=RTOL)
    assert filled.with_defaults() is filled
    given = Concrete(fc=30.0, Ec=30e3, Hc=3e3, Gc=12e3, Hgc=1e3).with_defaults()
    assert (given.Gc, given.Hgc) == (12e3, 1e3)
    plain = Concrete(fc=30.0)
    assert plain.with_defaults() is plain


def test_tension_hardening_is_off_unless_given():
    assert Concrete(fc=30.0, Ec=30e3, Hc=3e3).with_defaults().Hct is None
    assert Concrete(fc=30.0, Ec=30e3, Hct=3.0).with_defaults().Hct == 3.0


def test_steel_hardening():
    steel = Steel(fy=500.0, Es=200e3, Hs=2e3)
    assert steel.Hs == 2e3
    assert steel.with_defaults() is steel


@pytest.mark.parametrize(
    ("make", "match"),
    [
        (lambda: Concrete(fc=30.0, Hc=1e3), r"Concrete\.Hc needs Ec"),
        (lambda: Concrete(fc=30.0, Ec=30e3, Hc=30e3), r"Concrete\.Hc must be < Ec"),
        (lambda: Concrete(fc=30.0, Ec=30e3, Hc=0.0), r"Concrete\.Hc must be > 0"),
        (lambda: Concrete(fc=30.0, Gc=0.0), r"Concrete\.Gc must be > 0"),
        (lambda: Concrete(fc=30.0, Hgc=1e3), r"Concrete\.Hgc needs Gc or Ec"),
        (lambda: Concrete(fc=30.0, Ec=30e3, Hgc=15e3), r"Concrete\.Hgc must be < Gc"),
        (lambda: Concrete(fc=30.0, Ec=30e3, Hc=3e3, Gc=1e3), r"Concrete\.Hgc must be < Gc"),
        (lambda: Concrete(fc=30.0, Ec=30e3, Hgc=-1.0), r"Concrete\.Hgc must be > 0"),
        (lambda: Concrete(fc=30.0, Hct=1.0), r"Concrete\.Hct needs Ec"),
        (lambda: Concrete(fc=30.0, Ec=30e3, Hct=30e3), r"Concrete\.Hct must be < Ec"),
        (lambda: Concrete(fc=30.0, Ec=30e3, Hct=0.0), r"Concrete\.Hct must be > 0"),
        (lambda: Concrete(fc=30.0, Ec=30e3, Gc=1e3, Hct=2e3), r"Hct / 2 must be < Gc"),
        (lambda: Steel(fy=500.0, Hs=1e3), r"Steel\.Hs needs Es"),
        (lambda: Steel(fy=500.0, Es=200e3, Hs=250e3), r"Steel\.Hs must be < Es"),
    ],
)
def test_bad_moduli_raise(make: Callable[[], object], match: str):
    with pytest.raises(SpecError, match=match):
        make()


def test_resolve_hands_out_filled_moduli(r3: ModelSpec, r3m: Mesh, regs: Registries):
    spec = r3.with_item("materials", "C30", Concrete(fc=30.0, nu_eff=0.6, Ec=30e3, Hc=3e3))
    spec = spec.with_item("materials", "B500", Steel(fy=500.0, fyc=0.0, Es=200e3, Hs=2e3))
    model = resolve(spec, r3m, registries=regs)
    beam = model.domain("beam").material
    assert isinstance(beam, Concrete)
    assert (beam.Gc, beam.Hgc) == (15e3, 1.5e3)
    assert model.materials["C30"] == beam
    assert spec.materials["C30"] == Concrete(fc=30.0, nu_eff=0.6, Ec=30e3, Hc=3e3)
    bars = model.overlays[0].material
    assert isinstance(bars, Steel)
    assert bars.Hs == 2e3

    factored = spec.with_(
        factors={"uls": PartialFactorSet(kinds=(ConcretePartialFactors.uniform(1.5),))},
        analyses={"lb": Analysis(kind="test.fela", loading="ULS", factors="uls")},
    )
    design = resolve(factored, r3m, registries=regs).for_analysis("lb").domain("beam").material
    assert isinstance(design, Concrete)
    assert_allclose(design.fc, 20.0, rtol=RTOL)
    assert (design.Ec, design.Hc, design.Gc, design.Hgc) == (30e3, 3e3, 15e3, 1.5e3)


def test_json_keeps_omitted_defaults(regs: Registries):
    spec = ModelSpec(materials={"c": Concrete(fc=30.0, Ec=30e3, Hc=3e3)})
    doc = spec_to_dict(spec)
    assert doc["materials"]["c"] == {"kind": "concrete", "fc": 30.0, "Ec": 30e3, "Hc": 3e3}
    assert spec_from_dict(doc, registries=regs) == spec
    doc["materials"]["c"]["Hc"] = 40e3
    with pytest.raises(ValidationError, match="Hc must be < Ec"):
        spec_from_dict(doc, registries=regs)
