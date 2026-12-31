"""Golden spec files: older documents must stay readable (see docs/22-serialization.md).

``tests/data/spec_v<MAJOR>.<MINOR>.json`` holds one document per format version, written once
by `save_spec(golden_spec())` and never edited afterwards. When the writer output changes,
bump ``FORMAT_VERSION``, add ``docs/format-history.md`` and write a new golden file; keep the
old ones until ``MIN`` support for them is dropped on purpose.
"""

import json
from collections.abc import Mapping
from dataclasses import MISSING, fields, is_dataclass
from pathlib import Path
from typing import Any, cast

import pytest

from fespec import (
    AllOf,
    Analysis,
    AnyOf,
    Around,
    At,
    Bar,
    BarEnd,
    Basis,
    BeamBars,
    Between,
    Bond,
    BondPartialFactors,
    Combination,
    Concrete,
    ConcretePartialFactors,
    Continued,
    Domain,
    EmbeddedBars,
    IBeam,
    KinematicCoupling,
    Label,
    LinearAlongPath,
    LinearElastic,
    Load,
    LoadCase,
    Minus,
    ModelSpec,
    MohrCoulomb,
    MohrCoulombPartialFactors,
    Normal,
    ParabolaRectangle,
    PartialFactorSet,
    Per,
    Plate,
    PlateBars,
    PlateYieldMoments,
    PolygonBeam,
    RectangularBeam,
    Registries,
    Row,
    SmearedReinforcement,
    Steel,
    SteelPartialFactors,
    StressStrain,
    Support,
    Taper,
    TBeam,
    Thickness,
)
from fespec.io import FORMAT_VERSION, load_spec, save_spec, spec_from_dict, spec_to_dict

DATA = Path(__file__).parent / "data"
GOLDEN = sorted(DATA.glob("spec_v*.json"))
CURRENT = DATA / f"spec_v{FORMAT_VERSION}.json"
HEADER = ("format", "format_version")


def golden_spec() -> ModelSpec:
    """A spec that uses every collection, built-in kind, selector form and optional field."""
    left = Label("left", 1)
    plate = Label("plate", 2)
    return ModelSpec(
        description="Golden spec: every item kind and optional field",
        materials={
            "elastic": LinearElastic(E=210e3, nu=0.3, density=7.85e-9, unit_weight=77e-6),
            "yield": PlateYieldMoments(mpx=10.0, mpxn=12.0, mpy=8.0, mpyn=9.0, unit_weight=24e-6),
            "C30": Concrete(
                fc=30.0,
                ft=2.0,
                nu_eff=0.6,
                Ec=33e3,
                k=3.5,
                Hc=3.3e3,
                Gc=14e3,
                Hgc=1.2e3,
                unit_weight=25e-6,
                curve=ParabolaRectangle(peak=0.0022, ultimate=0.0031, exponent=1.6),
            ),
            "B500": Steel(
                fy=500.0,
                fyc=450.0,
                Es=200e3,
                eps_u=0.05,
                Hs=2e3,
                unit_weight=78e-6,
                curve=StressStrain(
                    points=((-0.0025, -500.0), (0.0, 0.0), (0.0025, 500.0), (0.05, 540.0)),
                    compression=0.02,
                    tension=0.05,
                ),
            ),
            "C30_bond": Bond(fb=3.0),
            "clay": MohrCoulomb(c=20.0, phi=0.5, ft=1.0, unit_weight=20e-6),
        },
        sections={
            "t200": Thickness(t=200.0),
            "slab": Plate(t=250.0, offset=10.0),
            "bar": Bar(area=314.0, perimeter=63.0),
            "3d20": Bar(diameter=20.0, count=3),
            "b300": RectangularBeam(width=300.0, height=500.0, up=(0.0, 1.0, 0.0), offset=-50.0),
            "tee": TBeam(
                width=1200.0,
                height=600.0,
                web=300.0,
                flange=150.0,
                up=(0.0, 0.0, 1.0),
                offset=-300.0,
            ),
            "tee_low": TBeam(
                width=1200.0,
                height=400.0,
                web=300.0,
                flange=150.0,
                up=(0.0, 0.0, 1.0),
                offset=-200.0,
            ),
            "box": PolygonBeam(
                points=((-300.0, 0.0), (300.0, 0.0), (500.0, 800.0), (-500.0, 800.0)),
                holes=(((-200.0, 200.0), (200.0, 200.0), (300.0, 600.0), (-300.0, 600.0)),),
                up=(0.0, 1.0, 0.0),
                offset=20.0,
            ),
            "heb200": IBeam(
                width=200.0, height=200.0, web=9.0, flange=15.0, up=(0.0, 0.0, 1.0), offset=100.0
            ),
        },
        domains={
            "beam": Domain(
                target="beam",
                formulation="consumer.disc",
                material="C30",
                section="t200",
                options={"order": 2, "tags": ["a", "b"], "strict": True, "note": None},
            ),
            "slab": Domain(
                target=Minus(plate | Label("deck", 2), plate & Label("hole", 2)),
                formulation="consumer.plate",
                material="yield",
            ),
            "haunch": Domain(
                target=Label("haunch", 1),
                formulation="consumer.beam",
                material="C30",
                section=Taper((((0.0, 0.0), "tee"), ((2000.0, 0.0, 0.0), "tee_low"))),
            ),
        },
        overlays={
            "rebar": SmearedReinforcement(target="beam", material="B500", rho=0.01, angle=30.0),
            "ties": SmearedReinforcement(
                target=Label("block", 3), material="B500", rho=0.01, direction=(0.6, 0.0, 0.8)
            ),
            "bottom": BeamBars(
                target=Label("girder", 1),
                material="B500",
                section="3d20",
                place=Row(face="bottom", distance=60.0, side=50.0),
            ),
            "cage": BeamBars(
                target=Label("girder", 1),
                material="B500",
                section="3d20",
                place=Around(distance=50.0),
            ),
            "skin": BeamBars(
                target=Label("girder", 1),
                material="B500",
                section="3d20",
                place=Between(start=(-100.0, -50.0), end=(-100.0, 50.0)),
            ),
            "extra": BeamBars(
                target=Label("girder", 1),
                material="B500",
                section="3d20",
                place=At(points=((0.0, 0.0), (10.0, 0.0), (20.0, 5.0))),
            ),
            "mesh": PlateBars(
                target=Label("deck", 2),
                material="B500",
                diameter=12.0,
                spacing=150.0,
                face="top",
                distance=35.0,
                angle=90.0,
            ),
        },
        frames={
            "skew": Basis(e1=(1.0, 1.0, 0.0), e2=(-1.0, 1.0, 0.0)),
            "flat": Basis(e1=(0.0, 1.0)),
            "rim": Normal(
                of=Label("rim", 1) | Label("top", 1),
                flip=True,
                ref=(0.0, 1.0),
                outward_from="slab",
            ),
        },
        supports={
            "left": Support(
                target=left,
                restrained=("ux", "uy"),
                prescribed={"uz": -0.5},
                frame=None,
            ),
            "skew": Support(
                target=AnyOf(Label("edge_a", 1), Label("edge_b", 1)),
                restrained=("un",),
                frame="skew",
                skip_missing=True,
            ),
        },
        load_cases={
            "LC1": LoadCase(
                scaled={
                    "q": Load(target=Label("top", 1), components={"fy": -1.0}, per=Per.LENGTH),
                    "ramp": Load(
                        target=AllOf(Label("top", 1), Label("span", 1)),
                        components={"fy": -1.0, "fx": 0.5},
                        per=Per.LENGTH,
                        distribution=LinearAlongPath(path_start=(0.0, 0.0), end={"fy": -2.0}),
                        frame="flat",
                    ),
                },
                constant={
                    "g": Load(target="beam", components={"fy": -0.025}, per=Per.AREA),
                    "weight": Load(target=Label("beam", 2), components={"gy": -1.0}),
                    "water": Load.pressure(Label("rim", 1), 0.4, into="beam"),
                },
            ),
            "LC2": LoadCase(
                constant={"p": Load(target=Label("corner", 0), components={"fx": 3.0})},
            ),
        },
        couplings={
            "joint": KinematicCoupling(
                target=Label("pier_top", 1),
                point=Label("ref", 0),
                components=("ux", "uy", "rz"),
            ),
            "tie": EmbeddedBars(
                lines=[((0.0, 50.0), (900.0, 50.0), (950.0, 100.0)), ((0.0, 90.0), (900.0, 90.0))],
                hosts={"beam": "C30_bond", "slab": None},
                material="B500",
                section="bar",
                start=BarEnd.ANCHORED,
                end=Continued("joint"),
                averaging_width=1000.0,
            ),
        },
        combinations={"ULS": Combination(factors={"LC1": 1.5, "LC2": 1.2})},
        factors={
            "persistent": PartialFactorSet(
                kinds=(
                    ConcretePartialFactors(fc=1.5, ft=1.5),
                    SteelPartialFactors(fy=1.15, fyc=1.2),
                    BondPartialFactors(fb=1.5),
                    MohrCoulombPartialFactors(c=1.25, tan_phi=1.25, ft=1.4),
                ),
                materials={"C30": ConcretePartialFactors.uniform(1.3)},
            ),
        },
        analyses={
            "collapse": Analysis(kind="consumer.fela", loading="ULS", factors="persistent"),
            "service": Analysis(kind="consumer.fesa", loading="LC1", options={"load_factor": 0.8}),
        },
    )


def _items(doc: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in doc.items() if k not in HEADER}


def test_golden_files_exist():
    assert CURRENT in GOLDEN, (
        f"no golden file for format {FORMAT_VERSION}: write {CURRENT.name} with "
        "save_spec(golden_spec(), path) and never edit it afterwards"
    )


@pytest.mark.parametrize("path", GOLDEN, ids=[p.name for p in GOLDEN])
def test_golden_file_still_reads(path: Path):
    """Every golden document loads with today's reader and keeps all its content."""
    spec = load_spec(path, registries=Registries.with_builtins())
    stored = json.loads(path.read_text(encoding="utf-8"))
    for item in stored.get("overlays", {}).values():
        if item["kind"] == "beam_bars" and "z" in item:
            # Before 0.12 a row had its height, middle and spread: y = 5, spread = 200.
            z = item.pop("z")
            assert (item.pop("y"), item.pop("spread")) == (5.0, 200.0)
            item["place"] = {"kind": "between", "start": [-95.0, z], "end": [105.0, z]}
    assert _items(spec_to_dict(spec)) == _items(stored)


def test_writer_matches_current_golden_file():
    """Any change to the written format needs a version bump and a new golden file."""
    stored = json.loads(CURRENT.read_text(encoding="utf-8"))
    assert spec_to_dict(golden_spec()) == stored, (
        f"the writer no longer reproduces {CURRENT.name}: bump FORMAT_VERSION and add a new "
        "golden file instead of editing this one"
    )
    assert spec_from_dict(stored, registries=Registries.with_builtins()) == golden_spec()


def test_save_spec_writes_the_golden_text(tmp_path: Path):
    path = tmp_path / "spec.json"
    save_spec(golden_spec(), path)
    assert path.read_text(encoding="utf-8") == CURRENT.read_text(encoding="utf-8")


def _walk(value: object, seen: dict[type, set[str]], targets: list[object]) -> None:
    """Record, per dataclass type, the fields that hold a non-default value somewhere."""
    if is_dataclass(value) and not isinstance(value, type):
        used = seen.setdefault(type(value), set())
        for f in fields(value):
            item = getattr(value, f.name)
            if f.name == "target":
                targets.append(item)
            default = (
                f.default
                if f.default is not MISSING
                else f.default_factory()
                if f.default_factory is not MISSING
                else MISSING
            )
            if default is MISSING or item != default:
                used.add(f.name)
            _walk(item, seen, targets)
    elif isinstance(value, Mapping):
        for item in cast("Mapping[object, object]", value).values():
            _walk(item, seen, targets)
    elif isinstance(value, tuple):
        for item in cast("tuple[object, ...]", value):
            _walk(item, seen, targets)


def test_golden_spec_covers_everything():
    """New built-in kinds, items and optional fields must be added to `golden_spec`."""
    regs = Registries.with_builtins()
    required: set[type] = {
        ModelSpec,
        Domain,
        EmbeddedBars,
        Continued,
        KinematicCoupling,
        Support,
        Load,
        LoadCase,
        Combination,
        Analysis,
        PartialFactorSet,
        Taper,
        Around,
        At,
        Between,
        Row,
        ParabolaRectangle,
        StressStrain,
        Label,
        AnyOf,
        AllOf,
        Minus,
    }
    for registry in (
        regs.materials,
        regs.sections,
        regs.overlays,
        regs.frames,
        regs.distributions,
        regs.couplings,
        regs.partial_factors,
    ):
        required |= {registry.get(name) for name in registry}
    seen: dict[type, set[str]] = {}
    targets: list[object] = []
    _walk(golden_spec(), seen, targets)
    missing = sorted(cls.__name__ for cls in required - set(seen))
    assert not missing, f"golden_spec() has no {missing}"
    unused = {
        cls.__name__: sorted({f.name for f in fields(cls)} - seen[cls])
        for cls in required
        if {f.name for f in fields(cls)} - seen[cls]
    }
    assert not unused, f"golden_spec() never sets these fields: {unused}"
    assert any(isinstance(t, str) for t in targets), "golden_spec() needs a plain-string target"
