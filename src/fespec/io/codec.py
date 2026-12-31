"""JSON codec for `ModelSpec` (see docs/22-serialization.md).

The document is plain JSON::

    {"format": "fespec", "format_version": "0.12", "materials": {...}, ...}

Kinded items (materials, sections, overlays, couplings, frames, distributions, partial factors)
carry ``"kind"`` and are looked up in the registries. Fields equal to their default are left
out.
A plain-string target stays a string; selectors are ``{"label": name, "dim": d}``,
``{"any_of": [...]}``, ``{"all_of": [...]}`` and ``{"minus": [base, cut]}``.

Reading never stops at the first problem: every problem becomes an `Issue` whose ref points
into the document, and `spec_from_dict` raises one `ValidationError`.
"""

import json
from collections.abc import Mapping
from dataclasses import MISSING, fields, is_dataclass
from enum import Enum
from pathlib import Path
from typing import Any, NoReturn, cast

from fespec.errors import SpecError, ValidationError
from fespec.registries import Registries
from fespec.registries import default as default_registries
from fespec.registry import Registry
from fespec.spec._checks import JsonValue
from fespec.spec.analysis import Analysis
from fespec.spec.couplings import BarEnd, Continued
from fespec.spec.curves import CURVES, Curve
from fespec.spec.domains import Domain, Taper
from fespec.spec.factors import PartialFactors, PartialFactorSet
from fespec.spec.loads import Combination, Load, LoadCase
from fespec.spec.model import COLLECTIONS, ModelSpec
from fespec.spec.placement import PLACEMENTS, Placement
from fespec.spec.selectors import AllOf, AnyOf, Label, Minus, Selector, Target
from fespec.spec.supports import Support
from fespec.validation.collector import Collector
from fespec.validation.issues import Ref

__all__ = ["FORMAT_VERSION", "load_spec", "save_spec", "spec_from_dict", "spec_to_dict"]

FORMAT = "fespec"
FORMAT_VERSION = "0.12"
"""Current document version, ``MAJOR.MINOR``. See docs/format-history.md."""

type Json = dict[str, Any]

_OPTIONS = Mapping[str, JsonValue]
"""Field type of ``options``: decoded as written, not thawed into tuples."""


# -- writing -------------------------------------------------------------------


def spec_to_dict(spec: ModelSpec) -> Json:
    """Return ``spec`` as a JSON-ready dict."""
    doc: Json = {"format": FORMAT, "format_version": FORMAT_VERSION}
    if spec.description:
        doc["description"] = spec.description
    for collection in COLLECTIONS:
        items = spec.collection(collection)
        if items:
            doc[collection] = {name: _encode_item(item) for name, item in items.items()}
    return doc


def save_spec(spec: ModelSpec, path: str | Path) -> None:
    """Write ``spec`` to a JSON file (UTF-8, indented)."""
    text = json.dumps(spec_to_dict(spec), indent=2, ensure_ascii=False)
    Path(path).write_text(text + "\n", encoding="utf-8")


def _encode_item(item: object) -> Json:
    out: Json = {}
    kind = getattr(type(item), "kind", None)
    if isinstance(kind, str):
        out["kind"] = kind
    assert is_dataclass(item)  # noqa: S101 - every spec item is a dataclass
    for f in fields(item):
        value = getattr(item, f.name)
        if f.default is not MISSING and value == f.default:
            continue
        if f.default_factory is not MISSING and value == f.default_factory():
            continue
        out[f.name] = _encode_value(value)
    return out


def _encode_value(value: object) -> Any:
    result: Any
    if isinstance(value, Selector):
        result = _encode_selector(value)
    elif isinstance(value, Enum):
        result = value.value
    elif is_dataclass(value):
        result = _encode_item(value)
    elif isinstance(value, Mapping):
        mapping = cast("Mapping[object, object]", value)
        result = {str(k): _encode_value(v) for k, v in mapping.items()}
    elif isinstance(value, tuple | list | frozenset):
        seq = cast("tuple[object, ...]", tuple(value))  # pyright: ignore[reportUnknownArgumentType]
        result = [_encode_value(v) for v in seq]
    else:
        result = value
    return result


def _encode_selector(selector: Selector) -> Json:
    match selector:
        case Label(name=name, dim=dim):
            return {"label": name, "dim": dim}
        case AnyOf(parts=parts):
            return {"any_of": [_encode_selector(p) for p in parts]}
        case AllOf(parts=parts):
            return {"all_of": [_encode_selector(p) for p in parts]}
        case Minus(base=base, cut=cut):
            return {"minus": [_encode_selector(base), _encode_selector(cut)]}
        case _:
            msg = f"cannot encode selector {selector!r}"
            raise TypeError(msg)


# -- reading -------------------------------------------------------------------


class _DocError(Exception):
    """A document problem at one ref."""

    def __init__(self, code: str, ref: Ref, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.ref = ref
        self.message = message


def _fail(code: str, ref: Ref, message: str) -> NoReturn:
    raise _DocError(code, ref, message)


def load_spec(path: str | Path, *, registries: Registries | None = None) -> ModelSpec:
    """Read a spec from a JSON file.

    Raises:
        ValidationError: If the document is malformed; every problem is reported.
    """
    text = Path(path).read_text(encoding="utf-8")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        out = Collector()
        out.error("doc.json", (), f"not valid JSON: {exc}")
        raise ValidationError(out.report()) from None
    return spec_from_dict(data, registries=registries)


def spec_from_dict(data: object, *, registries: Registries | None = None) -> ModelSpec:
    """Build a spec from a decoded JSON document.

    Raises:
        ValidationError: If the document is malformed; every problem is reported.
    """
    regs = registries or default_registries
    out = Collector()
    if not isinstance(data, dict):
        out.error("doc.type", (), f"document must be an object, got {type(data).__name__}")
        raise ValidationError(out.report())
    doc = cast("Json", data)
    _check_header(doc, out)
    collections: dict[str, dict[str, object]] = {}
    for collection in COLLECTIONS:
        raw = doc.get(collection, {})
        if not isinstance(raw, dict):
            out.error("doc.type", (collection,), "must be an object of named items")
            continue
        items: dict[str, object] = {}
        for name, item in cast("Json", raw).items():
            ref: Ref = (collection, name)
            try:
                items[name] = _decode_item(collection, item, ref, regs)
            except _DocError as bad:
                out.error(bad.code, bad.ref, bad.message)
            except (SpecError, TypeError, ValueError) as exc:
                out.error("doc.value", ref, str(exc))
        collections[collection] = items
    description = doc.get("description", "")
    if not isinstance(description, str):
        out.error("doc.type", ("description",), "must be a string")
        description = ""
    known = {"format", "format_version", "description", *COLLECTIONS}
    for key in sorted(set(doc) - known):
        out.error("doc.unknown_key", (key,), f"unknown top-level key {key!r}")
    report = out.report()
    if not report.ok:
        raise ValidationError(report)
    return ModelSpec(description=description, **collections)  # pyright: ignore[reportArgumentType]


def _check_header(doc: Json, out: Collector) -> None:
    if doc.get("format") != FORMAT:
        out.error(
            "doc.format", ("format",), f"expected format {FORMAT!r}, got {doc.get('format')!r}"
        )
    version = doc.get("format_version")
    ours = _version(FORMAT_VERSION) or (0, 0)
    theirs = _version(version) if isinstance(version, str) else None
    if theirs is None:
        out.error("doc.version", ("format_version",), f"expected 'MAJOR.MINOR', got {version!r}")
    elif theirs[0] != ours[0] or theirs[1] > ours[1]:
        out.error(
            "doc.version",
            ("format_version",),
            f"document version {version} is not readable by fespec format {FORMAT_VERSION} "
            "(same major and a minor up to ours are)",
        )


def _version(text: str) -> tuple[int, int] | None:
    parts = text.split(".")
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        return None
    return int(parts[0]), int(parts[1])


def _obj(value: object, ref: Ref) -> Json:
    if not isinstance(value, dict):
        _fail("doc.type", ref, f"must be an object, got {type(value).__name__}")
    return cast("Json", value)


def _decode_item(collection: str, value: object, ref: Ref, regs: Registries) -> object:
    data = _obj(value, ref)
    kinded: dict[str, Registry[Any]] = {
        "materials": regs.materials,
        "sections": regs.sections,
        "overlays": regs.overlays,
        "couplings": regs.couplings,
        "frames": regs.frames,
    }
    if collection in kinded:
        return _kinded(_bars_before_0_12(data), kinded[collection], ref)
    if collection == "load_cases":
        return _load_case(data, ref, regs)
    if collection == "factors":
        return _factor_set(data, ref, regs)
    plain: dict[str, type[object]] = {
        "domains": Domain,
        "supports": Support,
        "combinations": Combination,
        "analyses": Analysis,
    }
    return _plain(plain[collection], data, ref)


def _kinded[T](data: Json, registry: Registry[type[T]], ref: Ref) -> T:
    kind = data.get("kind")
    if not isinstance(kind, str):
        _fail("doc.kind", (*ref, "kind"), "missing 'kind'")
    if kind not in registry:
        message = registry.unknown_message(kind) + (
            ". Import the package that provides it so it registers itself"
        )
        _fail("kind.unregistered", (*ref, "kind"), message)
    cls = registry.get(kind)
    rest = {k: v for k, v in data.items() if k != "kind"}
    return _plain(cls, rest, ref)


def _plain[T](cls: type[T], data: Json, ref: Ref, decoded: Mapping[str, object] | None = None) -> T:
    assert is_dataclass(cls)  # noqa: S101 - spec items are dataclasses
    names = {f.name for f in fields(cls)}
    unknown = sorted(set(data) - names)
    if unknown:
        _fail("doc.unknown_key", (*ref, unknown[0]), f"unknown field(s) {unknown}")
    types = {f.name: f.type for f in fields(cls)}
    kwargs = {key: _field(types[key], value, (*ref, key)) for key, value in data.items()}
    kwargs.update(decoded or {})
    try:
        return cls(**kwargs)
    except TypeError as exc:
        _fail("doc.missing", ref, str(exc))


def _field(field_type: object, value: object, ref: Ref) -> object:
    result: object
    if field_type is Target:
        result = _target(value, ref)
    elif field_type is Selector:
        result = _selector(value, ref)
    elif field_type == _OPTIONS:
        result = value  # JSON values as written: lists stay lists, matching ``JsonValue``
    elif field_type == BarEnd | Continued and isinstance(value, dict):
        result = _plain(Continued, cast("Json", value), ref)
    elif field_type == str | Taper | None and isinstance(value, dict):
        result = _plain(Taper, cast("Json", value), ref)
    elif field_type is Placement:
        result = _choice(value, PLACEMENTS, ref)
    elif field_type == Curve | None and value is not None:
        result = _choice(value, CURVES, ref)
    else:
        result = _thaw(value)
    return result


def _choice(value: object, kinds: Mapping[str, type[object]], ref: Ref) -> object:
    """An object whose ``kind`` is one of a fixed set."""
    data = _obj(value, ref)
    cls = kinds.get(str(data.get("kind")))
    if cls is None:
        _fail(
            "doc.kind", (*ref, "kind"), f"must be one of {sorted(kinds)}, got {data.get('kind')!r}"
        )
    return _plain(cls, {k: v for k, v in data.items() if k != "kind"}, ref)


def _bars_before_0_12(data: Json) -> Json:
    """`BeamBars` had ``z``, ``y`` and ``spread`` before format 0.12."""
    if data.get("kind") != "beam_bars" or "place" in data or "z" not in data:
        return data
    rest = {k: v for k, v in data.items() if k not in {"z", "y", "spread"}}
    y, half, z = data.get("y", 0.0), data.get("spread", 0.0) / 2, data["z"]
    return {**rest, "place": {"kind": "between", "start": [y - half, z], "end": [y + half, z]}}


def _thaw(value: object) -> object:
    """JSON lists become tuples, recursively; objects stay dicts."""
    if isinstance(value, list):
        return tuple(_thaw(v) for v in cast("list[object]", value))
    if isinstance(value, dict):
        return {k: _thaw(v) for k, v in cast("Json", value).items()}
    return value


def _target(value: object, ref: Ref) -> Target:
    if isinstance(value, str):
        return value
    return _selector(value, ref)


def _selector(value: object, ref: Ref) -> Selector:
    data = _obj(value, ref)
    keys = set(data)
    if keys == {"label", "dim"}:
        return Label(cast("str", data["label"]), cast("int", data["dim"]))
    if len(keys) == 1:
        (key,) = keys
        parts = data[key]
        if isinstance(parts, list) and key in {"any_of", "all_of", "minus"}:
            items = [
                _selector(p, (*ref, key, i)) for i, p in enumerate(cast("list[object]", parts))
            ]
            if key == "any_of":
                return AnyOf(*items)
            if key == "all_of":
                return AllOf(*items)
            if len(items) == 2:
                return Minus(items[0], items[1])
    _fail(
        "doc.selector",
        ref,
        "selector must be {'label', 'dim'}, {'any_of': [...]}, {'all_of': [...]} "
        f"or {{'minus': [base, cut]}}, got {data!r}",
    )


def _load_case(data: Json, ref: Ref, regs: Registries) -> LoadCase:
    unknown = sorted(set(data) - {"scaled", "constant"})
    if unknown:
        _fail("doc.unknown_key", (*ref, unknown[0]), f"unknown field(s) {unknown}")
    roles: dict[str, dict[str, Load]] = {}
    for role in ("scaled", "constant"):
        loads = _obj(data.get(role, {}), (*ref, role))
        roles[role] = {name: _load(v, (*ref, role, name), regs) for name, v in loads.items()}
    return LoadCase(scaled=roles["scaled"], constant=roles["constant"])


def _factor_set(data: Json, ref: Ref, regs: Registries) -> PartialFactorSet:
    unknown = sorted(set(data) - {"kinds", "materials"})
    if unknown:
        _fail("doc.unknown_key", (*ref, unknown[0]), f"unknown field(s) {unknown}")
    raw_kinds = data.get("kinds", [])
    if not isinstance(raw_kinds, list):
        _fail("doc.type", (*ref, "kinds"), "must be a list of kinded partial factors")
    kinds = tuple(
        _kinded(_obj(v, (*ref, "kinds", i)), regs.partial_factors, (*ref, "kinds", i))
        for i, v in enumerate(cast("list[object]", raw_kinds))
    )
    raw_materials = _obj(data.get("materials", {}), (*ref, "materials"))
    materials: dict[str, PartialFactors] = {}
    for name, v in raw_materials.items():
        entry_ref = (*ref, "materials", name)
        materials[name] = _kinded(_obj(v, entry_ref), regs.partial_factors, entry_ref)
    return PartialFactorSet(kinds=kinds, materials=materials)


def _load(value: object, ref: Ref, regs: Registries) -> Load:
    data = _obj(value, ref)
    decoded: dict[str, object] = {}
    if "distribution" in data:
        dist_ref = (*ref, "distribution")
        dist_data = _obj(data["distribution"], dist_ref)
        decoded["distribution"] = _kinded(dist_data, regs.distributions, dist_ref)
    return _plain(Load, data, ref, decoded)
