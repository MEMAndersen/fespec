import json
from pathlib import Path

import pytest

from fespec import (
    AllOf,
    Analysis,
    Basis,
    Domain,
    Label,
    LinearElastic,
    Load,
    LoadCase,
    Minus,
    ModelSpec,
    Normal,
    Per,
    Registries,
    ValidationError,
)
from fespec.io import FORMAT_VERSION, load_spec, save_spec, spec_from_dict, spec_to_dict


def _round_trip(spec: ModelSpec, regs: Registries) -> ModelSpec:
    text = json.dumps(spec_to_dict(spec))
    return spec_from_dict(json.loads(text), registries=regs)


def test_reference_round_trips_exactly(
    r1: ModelSpec, r2: ModelSpec, r3: ModelSpec, regs: Registries
):
    for spec in (r1, r2, r3):
        back = _round_trip(spec, regs)
        assert back == spec
        assert spec_to_dict(back) == spec_to_dict(spec)
        assert json.dumps(spec_to_dict(back)) == json.dumps(spec_to_dict(spec))


def test_document_shape(r3: ModelSpec):
    doc = spec_to_dict(r3)
    assert doc["format"] == "fespec"
    assert doc["format_version"] == FORMAT_VERSION
    assert doc["materials"]["C30"] == {"kind": "concrete", "fc": 30.0, "nu_eff": 0.6}
    assert doc["domains"]["beam"]["target"] == "beam"
    assert doc["supports"]["shear"] == {
        "target": {"label": "shear_support", "dim": 1},
        "restrained": ["uy"],
    }
    assert "skip_missing" in doc["supports"]["sym"]
    load = doc["load_cases"]["LC1"]["scaled"]["q"]
    assert load == {
        "target": {"label": "top_edge", "dim": 1},
        "components": {"fy": -1.0},
        "per": "length",
    }
    assert "couplings" not in doc


def test_selectors_frames_and_distributions_round_trip(r2: ModelSpec, regs: Registries):
    sel = Minus(Label("a", 2) | Label("b", 2), AllOf(Label("c", 2), Label("d", 2)))
    spec = r2.with_item("frames", "f", Basis(e1=(0.0, 1.0))).with_(
        domains={"plate": Domain(target=sel, formulation="test.plate.tri3", material="m")}
    )
    back = _round_trip(spec, regs)
    assert back == spec
    assert back.domains["plate"].target == sel
    assert spec_to_dict(spec)["load_cases"]["LC1"]["scaled"]["line"]["distribution"]["kind"] == (
        "linear_along_path"
    )


def test_plain_string_target_stays_string(regs: Registries):
    load = Load(target="top", per=Per.LENGTH, components={"fy": 1.0})
    spec = ModelSpec(load_cases={"LC": LoadCase(constant={"g": load})}, description="d")
    back = _round_trip(spec, regs)
    assert back.load_cases["LC"].constant["g"].target == "top"
    assert back.description == "d"


def test_save_and_load(tmp_path: Path, r3: ModelSpec, regs: Registries):
    path = tmp_path / "model.json"
    save_spec(r3, path)
    assert load_spec(path, registries=regs) == r3
    assert path.read_text(encoding="utf-8").endswith("}\n")


def _errors(doc: object, regs: Registries) -> list[tuple[str, tuple[str | int, ...]]]:
    with pytest.raises(ValidationError) as info:
        spec_from_dict(doc, registries=regs)
    return [(i.code, i.ref) for i in info.value.report]


def test_malformed_documents_report_every_problem(r3: ModelSpec, regs: Registries):
    doc = spec_to_dict(r3)
    doc["format_version"] = "1.0"
    doc["materials"]["C30"]["kind"] = "konkrete"
    del doc["materials"]["B500"]["kind"]
    doc["sections"]["t200"]["t"] = -1.0
    doc["domains"]["beam"]["colour"] = "red"
    doc["supports"]["shear"]["target"] = {"label": "x"}
    doc["supports"]["sym"] = []
    del doc["load_cases"]["LC1"]["scaled"]["q"]["components"]
    doc["load_cases"]["LC1"]["scaled"]["r"] = {
        "target": "top",
        "per": "length",
        "components": {"fy": 1.0},
        "distribution": {"kind": "parabolic"},
    }
    doc["analyses"] = []
    doc["extra"] = 1
    codes = _errors(doc, regs)
    assert codes == [
        ("doc.version", ("format_version",)),
        ("kind.unregistered", ("materials", "C30", "kind")),
        ("doc.kind", ("materials", "B500", "kind")),
        ("doc.value", ("sections", "t200")),
        ("doc.unknown_key", ("domains", "beam", "colour")),
        ("doc.selector", ("supports", "shear", "target")),
        ("doc.type", ("supports", "sym")),
        ("doc.missing", ("load_cases", "LC1", "scaled", "q")),
        ("doc.type", ("analyses",)),
        ("doc.unknown_key", ("extra",)),
    ]


def test_unknown_distribution_and_case_fields(r3: ModelSpec, regs: Registries):
    doc = spec_to_dict(r3)
    doc["load_cases"]["LC1"]["scaled"]["q"]["distribution"] = {"kind": "parabolic"}
    doc["load_cases"]["LC2"] = {"variable": {}}
    codes = _errors(doc, regs)
    assert (
        "kind.unregistered",
        ("load_cases", "LC1", "scaled", "q", "distribution", "kind"),
    ) in codes
    assert ("doc.unknown_key", ("load_cases", "LC2", "variable")) in codes


@pytest.mark.parametrize(
    ("doc", "code"),
    [
        ([], "doc.type"),
        ({"format": "other", "format_version": "0.1"}, "doc.format"),
        ({"format": "fespec", "format_version": "0.x"}, "doc.version"),
        ({"format": "fespec", "format_version": "0.99"}, "doc.version"),
        ({"format": "fespec", "format_version": "0.1", "description": 3}, "doc.type"),
    ],
)
def test_bad_headers(doc: object, code: str, regs: Registries):
    assert _errors(doc, regs)[0][0] == code


def test_older_minor_is_readable(regs: Registries):
    spec = spec_from_dict({"format": "fespec", "format_version": "0.0"}, registries=regs)
    assert spec == ModelSpec()


def test_unknown_kind_message_says_how_to_fix(regs: Registries):
    doc = {
        "format": "fespec",
        "format_version": "0.1",
        "materials": {"m": {"kind": "mohr_coulomb"}},
    }
    with pytest.raises(ValidationError, match="Import the package that provides it"):
        spec_from_dict(doc, registries=regs)


def test_bad_json_file(tmp_path: Path):
    path = tmp_path / "bad.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(ValidationError, match="not valid JSON"):
        load_spec(path)


def test_options_round_trip(regs: Registries):
    spec = ModelSpec(materials={"e": LinearElastic(E=210e3, nu=0.3, density=7.85)})
    assert _round_trip(spec, regs) == spec


def test_option_lists_stay_lists(regs: Registries):
    spec = ModelSpec(analyses={"a": Analysis(kind="k", loading="LC", options={"steps": [1, 2]})})
    back = _round_trip(spec, regs)
    assert back.analyses["a"].options["steps"] == [1, 2]
    assert back == spec


def test_normal_frame_round_trip(r3: ModelSpec, regs: Registries):
    rim = Label("rim", 1) | Label("top_edge", 1)
    spec = r3.with_item("frames", "n", Normal(of=rim, flip=True, ref=(0.0, 1.0)))
    doc = spec_to_dict(spec)
    assert doc["frames"]["n"]["of"] == {
        "any_of": [{"label": "rim", "dim": 1}, {"label": "top_edge", "dim": 1}]
    }
    assert _round_trip(spec, regs) == spec
