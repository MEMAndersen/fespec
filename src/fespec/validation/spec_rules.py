"""Validation stages 1 (spec only) and 2 (registry), see docs/20-validation.md."""

import math
from collections.abc import Mapping
from dataclasses import fields, is_dataclass

from fespec.kinematics import CONJUGATE, Carrier, Dof, LoadComp
from fespec.registries import Registries
from fespec.registry import Formulation, Registry
from fespec.spec._checks import JsonValue
from fespec.spec.couplings import Continued, Coupling, EmbeddedBars, KinematicCoupling
from fespec.spec.domains import BeamBars, Domain, Taper
from fespec.spec.loads import WEIGHTS, Load, Per
from fespec.spec.materials import Bond
from fespec.spec.model import COLLECTIONS, ModelSpec
from fespec.spec.names import name_problem
from fespec.spec.sections import Bar, Section, same_shape
from fespec.spec.selectors import Selector
from fespec.targets import holds_section_bars, overlay_dims
from fespec.validation.collector import Collector

__all__ = ["LOCAL_COMPONENTS", "check_spec"]

LOCAL_COMPONENTS = frozenset({Dof.UN, Dof.UT1, Dof.UT2, LoadComp.FN, LoadComp.FT1, LoadComp.FT2})
"""Components that only make sense in a frame."""
DIRECTION_TOL = 1e-9
"""A bar has no force in a direction below this share of its unit direction."""
_TRANSLATIONS = (Dof.UX, Dof.UY, Dof.UZ)


def check_spec(spec: ModelSpec, registries: Registries, out: Collector) -> None:
    """Add stage 1 and stage 2 issues for ``spec`` to ``out``."""
    _names(spec, out)
    _references(spec, out)
    _loads(spec, out)
    if not spec.supports:
        out.warning("supports.none", ("supports",), "the model has no supports")
    _registry(spec, registries, out)


# -- stage 1 -----------------------------------------------------------------


def _names(spec: ModelSpec, out: Collector) -> None:
    for collection in COLLECTIONS:
        for key in spec.collection(collection):
            problem = name_problem(key)
            if problem is not None:
                out.error("name.invalid", (collection, key), f"name {problem}")
    shared = set(spec.load_cases) & set(spec.combinations)
    for name in sorted(shared):
        out.error(
            "name.ambiguous",
            ("combinations", name),
            f"{name!r} names both a load case and a combination",
        )


def _ref(
    out: Collector, ref: tuple[str | int, ...], name: str | None, pool: Mapping[str, object]
) -> None:
    if name is not None and name not in pool:
        known = ", ".join(sorted(pool)) or "none defined"
        out.error("ref.dangling", ref, f"unknown {ref[-1]} {name!r} (known: {known})")


def _references(spec: ModelSpec, out: Collector) -> None:
    for name, domain in spec.domains.items():
        _ref(out, ("domains", name, "material"), domain.material, spec.materials)
        section = domain.section
        for each in section.sections if isinstance(section, Taper) else (section,):
            _ref(out, ("domains", name, "section"), each, spec.sections)
    for name, overlay in spec.overlays.items():
        material: object = getattr(overlay, "material", None)
        if isinstance(material, str):
            _ref(out, ("overlays", name, "material"), material, spec.materials)
        if isinstance(overlay, BeamBars):
            _ref(out, ("overlays", name, "section"), overlay.section, spec.sections)
    _coupling_references(spec, out)
    for name, frame in spec.frames.items():
        outward: object = getattr(frame, "outward_from", None)
        if isinstance(outward, str):
            _ref(out, ("frames", name, "outward_from"), outward, spec.domains)
    for name, support in spec.supports.items():
        _ref(out, ("supports", name, "frame"), support.frame, spec.frames)
        comps = (*support.restrained, *support.prescribed)
        _need_frame(out, ("supports", name), comps, support.frame)
    _loading_references(spec, out)


def _loading_references(spec: ModelSpec, out: Collector) -> None:
    for name, combination in spec.combinations.items():
        for case in combination.factors:
            _ref(out, ("combinations", name, "factors", case), case, spec.load_cases)
    loadings = {**spec.load_cases, **spec.combinations}
    for name, analysis in spec.analyses.items():
        _ref(out, ("analyses", name, "loading"), analysis.loading, loadings)
        _ref(out, ("analyses", name, "factors"), analysis.factors, spec.factors)
    for name, factor_set in spec.factors.items():
        for material in factor_set.materials:
            _ref(out, ("factors", name, "materials", material), material, spec.materials)


def _coupling_references(spec: ModelSpec, out: Collector) -> None:
    for name, coupling in spec.couplings.items():
        if isinstance(coupling, EmbeddedBars):
            ref = ("couplings", name)
            for host, bond in coupling.hosts.items():
                _ref(out, (*ref, "hosts"), host, spec.domains)
                _ref(out, (*ref, "hosts", host, "bond"), bond, spec.materials)
            _ref(out, (*ref, "material"), coupling.material, spec.materials)
            _ref(out, (*ref, "section"), coupling.section, spec.sections)
            for side, end in (("start", coupling.start), ("end", coupling.end)):
                if isinstance(end, Continued):
                    _ref(out, (*ref, side, "coupling"), end.coupling, spec.couplings)


def _need_frame(
    out: Collector, ref: tuple[str | int, ...], comps: tuple[str, ...], frame: str | None
) -> None:
    local = sorted(c for c in comps if c in LOCAL_COMPONENTS)
    if local and frame is None:
        out.error("frame.required", ref, f"components {local} need a frame")


def _loads(spec: ModelSpec, out: Collector) -> None:
    for case_name, case in spec.load_cases.items():
        if not case.scaled and not case.constant:
            out.warning("load_case.empty", ("load_cases", case_name), "load case has no loads")
        for name in sorted(set(case.scaled) & set(case.constant)):
            out.error(
                "name.duplicate",
                ("load_cases", case_name, "constant", name),
                f"load {name!r} is both scaled and constant",
            )
        for role, loads in (("scaled", case.scaled), ("constant", case.constant)):
            for name, load in loads.items():
                ref = ("load_cases", case_name, role, name)
                if name_problem(name) is not None:
                    out.error("name.invalid", ref, f"name {name_problem(name)}")
                _ref(out, (*ref, "frame"), load.frame, spec.frames)
                _ref(out, (*ref, "into"), load.into, spec.domains)
                _need_frame(out, ref, tuple(load.components), load.frame)


# -- stage 2 -----------------------------------------------------------------


def _registered[T](
    out: Collector, ref: tuple[str | int, ...], kind: str, registry: Registry[T]
) -> bool:
    if kind in registry:
        return True
    out.error("kind.unregistered", ref, registry.unknown_message(kind))
    return False


def _registry(spec: ModelSpec, regs: Registries, out: Collector) -> None:
    for name, material in spec.materials.items():
        _registered(out, ("materials", name), material.kind, regs.materials)
    for name, section in spec.sections.items():
        _registered(out, ("sections", name), section.kind, regs.sections)
    for name, frame in spec.frames.items():
        _registered(out, ("frames", name), frame.kind, regs.frames)
    _factors(spec, regs, out)
    used = _domains(spec, regs, out)
    _overlays(spec, regs, out)
    _couplings(spec, regs, used, out)
    _components(spec, used, out)
    _analyses(spec, regs, used, out)


def _factors(spec: ModelSpec, regs: Registries, out: Collector) -> None:
    for name, factor_set in spec.factors.items():
        ref = ("factors", name)
        for i, entry in enumerate(factor_set.kinds):
            _registered(out, (*ref, "kinds", i), entry.kind, regs.partial_factors)
        for material_name, entry in factor_set.materials.items():
            entry_ref = (*ref, "materials", material_name)
            _registered(out, entry_ref, entry.kind, regs.partial_factors)
            material = spec.materials.get(material_name)
            if material is not None and material.kind != entry.kind:
                out.error(
                    "factors.kind",
                    entry_ref,
                    f"factors for kind {entry.kind!r} given to material {material_name!r} "
                    f"of kind {material.kind!r}",
                )
    _factors_cover(spec, out)


def _factors_cover(spec: ModelSpec, out: Collector) -> None:
    """Warn when an analysis's factor set leaves a used material unfactored."""
    used = [d.material for d in spec.domains.values()]
    for overlay in spec.overlays.values():
        material: object = getattr(overlay, "material", None)
        if isinstance(material, str):
            used.append(material)
    for coupling in spec.couplings.values():
        if isinstance(coupling, EmbeddedBars):
            used += [m for m in (coupling.material, *coupling.hosts.values()) if m is not None]
    for name, analysis in spec.analyses.items():
        factor_set = spec.factors.get(analysis.factors) if analysis.factors else None
        if factor_set is None:
            continue
        for material_name in dict.fromkeys(used):
            material = spec.materials.get(material_name)
            if material is not None and factor_set.for_material(material_name, material) is None:
                out.warning(
                    "factors.not_covered",
                    ("analyses", name, "factors"),
                    f"set {analysis.factors!r} has no factors for material {material_name!r} "
                    f"(kind {material.kind!r}); it is used with factor 1.0",
                )


def _domains(spec: ModelSpec, regs: Registries, out: Collector) -> list[Formulation]:
    used: list[Formulation] = []
    for name, domain in spec.domains.items():
        ref = ("domains", name)
        if not _registered(out, (*ref, "formulation"), domain.formulation, regs.formulations):
            continue
        formulation = regs.formulations.get(domain.formulation)
        used.append(formulation)
        if isinstance(domain.target, Selector) and domain.target.dim != formulation.dim:
            out.error(
                "target.dim",
                (*ref, "target"),
                f"target has dim {domain.target.dim} but formulation "
                f"{formulation.name!r} has dim {formulation.dim}",
                labels=tuple(lbl.name for lbl in domain.target.labels()),
            )
        material = spec.materials.get(domain.material)
        if material is not None and material.kind not in formulation.material_kinds:
            out.error(
                "material.kind",
                (*ref, "material"),
                f"formulation {formulation.name!r} accepts material kinds "
                f"{sorted(formulation.material_kinds)}, got {material.kind!r}",
            )
        _section(spec, formulation, domain, (*ref, "section"), out)
        _options(formulation.params, domain.options, (*ref, "options"), out)
    return used


def _section(
    spec: ModelSpec,
    formulation: Formulation,
    domain: Domain,
    ref: tuple[str | int, ...],
    out: Collector,
) -> None:
    kinds = formulation.section_kinds
    if domain.section is None:
        material = spec.materials.get(domain.material)
        optional = material is not None and material.kind in formulation.section_optional_for
        if kinds and not optional:
            out.error("section.missing", ref, f"formulation needs a section of {sorted(kinds)}")
        return
    section = _first_section(spec, formulation, domain, ref, out)
    if section is None:
        return
    if not kinds:
        out.error("section.unexpected", ref, f"formulation {formulation.name!r} takes no section")
    elif section.kind not in kinds:
        out.error("section.kind", ref, f"expected one of {sorted(kinds)}, got {section.kind!r}")


def _first_section(
    spec: ModelSpec,
    formulation: Formulation,
    domain: Domain,
    ref: tuple[str | int, ...],
    out: Collector,
) -> Section | None:
    """The section of a domain, or the first of a taper; reports ``section.taper``."""
    if not isinstance(domain.section, Taper):
        return None if domain.section is None else spec.sections.get(domain.section)
    names = domain.section.sections
    sections = [spec.sections[name] for name in names if name in spec.sections]
    if len(sections) < len(names):
        return None
    if formulation.section_kinds and not formulation.tapers:
        msg = f"formulation {formulation.name!r} takes no section that varies"
        out.error("section.taper", ref, msg)
    for name, other in zip(names[1:], sections[1:], strict=True):
        problem = same_shape(sections[0], other)
        if problem is not None:
            out.error("section.taper", ref, f"{names[0]!r} and {name!r}: {problem}")
    return sections[0]


def _options(
    params: type | None,
    options: Mapping[str, JsonValue],
    ref: tuple[str | int, ...],
    out: Collector,
) -> None:
    if params is None:
        if options:
            out.error("options.invalid", ref, f"no options accepted, got {sorted(options)}")
        return
    if is_dataclass(params):
        allowed = {f.name for f in fields(params)}
        extra = sorted(set(options) - allowed)
        if extra:
            out.error("options.invalid", ref, f"unknown options {extra}; known {sorted(allowed)}")
            return
    try:
        params(**options)
    except (TypeError, ValueError) as exc:
        out.error("options.invalid", ref, str(exc))


def _overlays(spec: ModelSpec, regs: Registries, out: Collector) -> None:
    for name, overlay in spec.overlays.items():
        ref = ("overlays", name)
        if not _registered(out, ref, overlay.kind, regs.overlays):
            continue
        if isinstance(overlay, BeamBars):
            section = spec.sections.get(overlay.section)
            if section is not None and not isinstance(section, Bar):
                msg = f"expected a bar, got {section.kind!r}"
                out.error("section.kind", (*ref, "section"), msg)
        dims = overlay_dims(overlay, spec, regs)
        if not dims:
            out.error(
                "overlay.not_accepted",
                ref,
                f"no domain's formulation accepts overlay kind {overlay.kind!r}",
            )
        elif isinstance(overlay.target, str) and len(dims) > 1:
            out.error(
                "target.ambiguous",
                (*ref, "target"),
                f"plain label {overlay.target!r} could mean dims {sorted(dims)}; "
                "write Label(name, dim)",
            )


def _couplings(spec: ModelSpec, regs: Registries, used: list[Formulation], out: Collector) -> None:
    known = {c for f in used for c in f.components}
    known |= {d.value for d in Dof if d not in LOCAL_COMPONENTS}
    for name, coupling in spec.couplings.items():
        ref = ("couplings", name)
        if not _registered(out, ref, coupling.kind, regs.couplings):
            continue
        if isinstance(coupling, KinematicCoupling):
            for comp in coupling.components:
                if comp not in known:
                    out.error(
                        "component.unknown",
                        (*ref, "components"),
                        f"coupling components must be global; {comp!r} is not one of "
                        f"{sorted(known)}",
                    )
        elif isinstance(coupling, EmbeddedBars):
            _embedded_bars(coupling, spec, regs, ref, out)


def _continued(
    group: EmbeddedBars, side: str, coupling: Coupling, ref: tuple[str | int, ...], out: Collector
) -> None:
    """The coupling must be able to take the force of every bar that continues into it."""
    if not isinstance(coupling, KinematicCoupling):
        out.error(
            "coupling.continued",
            (*ref, side, "coupling"),
            f"bars can continue into a kinematic coupling, not into {coupling.kind!r}",
        )
        return
    needed: set[str] = set()
    for line in group.lines:
        tip, inner = (line[0], line[1]) if side == "start" else (line[-1], line[-2])
        length = math.dist(tip, inner)
        for comp, a, b in zip(_TRANSLATIONS, tip, inner, strict=True):
            if abs(a - b) > DIRECTION_TOL * length:
                needed.add(comp.value)
    missing = sorted(needed - set(coupling.components))
    if missing:
        out.error(
            "coupling.continued",
            (*ref, side, "coupling"),
            f"the bars pull in {missing}, which the coupling does not carry "
            f"(components {list(coupling.components)})",
        )


def _embedded_bars(
    group: EmbeddedBars,
    spec: ModelSpec,
    regs: Registries,
    ref: tuple[str | int, ...],
    out: Collector,
) -> None:
    material = spec.materials.get(group.material)
    if isinstance(material, Bond):
        out.error(
            "material.kind", (*ref, "material"), "the bars need their own material, got a bond"
        )
    section = spec.sections.get(group.section)
    if section is not None and not isinstance(section, Bar):
        out.error("section.kind", (*ref, "section"), f"expected a bar, got {section.kind!r}")
    limited = any(bond is not None for bond in group.hosts.values())
    if limited and isinstance(section, Bar) and section.total_perimeter is None:
        out.error(
            "section.perimeter",
            (*ref, "section"),
            f"bar section {group.section!r} needs a diameter or a perimeter for its bond strength",
        )
    for side, end in (("start", group.start), ("end", group.end)):
        if isinstance(end, Continued) and end.coupling in spec.couplings:
            _continued(group, side, spec.couplings[end.coupling], ref, out)
    for host, bond_name in group.hosts.items():
        bond = spec.materials.get(bond_name) if bond_name is not None else None
        if bond is not None and not isinstance(bond, Bond):
            out.error(
                "material.kind",
                (*ref, "hosts", host, "bond"),
                f"expected a bond material, got {bond.kind!r}",
            )
        domain = spec.domains.get(host)
        if domain is None or domain.formulation not in regs.formulations:
            continue
    _section_hosts(group, spec, regs, ref, out)


def _section_hosts(
    group: EmbeddedBars,
    spec: ModelSpec,
    regs: Registries,
    ref: tuple[str | int, ...],
    out: Collector,
) -> None:
    """Bars lie in discs and solids, or in the sections of beams and plates."""
    hosts = {h: spec.domains[h] for h in group.hosts if h in spec.domains}
    in_section = {
        h: holds_section_bars(d, spec, regs)
        for h, d in hosts.items()
        if d.formulation in regs.formulations
    }
    for host, is_member in in_section.items():
        formulation = regs.formulations.get(hosts[host].formulation)
        if is_member and not formulation.bars_in_section:
            out.error(
                "coupling.host_dim",
                (*ref, "hosts"),
                f"formulation {formulation.name!r} of {host!r} takes no bars in space",
            )
    if len(set(in_section.values())) > 1:
        out.error(
            "coupling.host_dim",
            (*ref, "hosts"),
            "a group of bars cannot lie in both a disc or solid and a beam or plate",
        )
    plates = [h for h, member in in_section.items() if member and _dim(hosts[h], regs) == 2]
    if plates and group.averaging_width is None:
        out.error(
            "coupling.averaging_width",
            (*ref, "averaging_width"),
            f"bars in the plate {plates[0]!r} need a width to average them over, e.g. 1 m",
        )
    if in_section and not plates and group.averaging_width is not None:
        out.error(
            "coupling.averaging_width",
            (*ref, "averaging_width"),
            "only bars in plates are averaged, and no host is a plate",
        )
    if any(in_section.values()):
        for side, end in (("start", group.start), ("end", group.end)):
            if isinstance(end, Continued):
                out.error(
                    "coupling.continued",
                    (*ref, side),
                    "bars in beams and plates cannot continue into a coupling yet",
                )


def _dim(domain: Domain, regs: Registries) -> int:
    return regs.formulations.get(domain.formulation).dim


def _point_components(spec: ModelSpec) -> set[str]:
    couplings = spec.couplings.values()
    return {c for k in couplings if isinstance(k, KinematicCoupling) for c in k.components}


def _has_entity_axes(formulation: Formulation) -> bool:
    """Whether its edges or faces carry ``un ut1 ut2``."""
    slots = [formulation.dofs.get(carrier) for carrier in (Carrier.EDGE, Carrier.FACE)]
    return any(s is not None and LOCAL_COMPONENTS & set(s.components) for s in slots)


def _components(spec: ModelSpec, used: list[Formulation], out: Collector) -> None:
    if not used:
        return
    ref_dofs = _point_components(spec)
    dofs = {c for f in used for c in f.components} | ref_dofs
    if any(_has_entity_axes(f) for f in used):
        dofs |= set(_TRANSLATIONS)  # they hold the axes of edges and faces along them
    point_loads: set[str] = {str(CONJUGATE[Dof(c)]) for c in ref_dofs if c in Dof}
    loads: dict[Per, set[str]] = {}
    for per in Per:
        loads[per] = {c for f in used for c in f.accepted_loads(per)}
        if per is Per.POINT:
            loads[per] |= point_loads
    for name, support in spec.supports.items():
        local_ok = support.frame is not None
        for comp in (*support.restrained, *support.prescribed):
            if comp in dofs or support.skip_missing or (local_ok and comp in LOCAL_COMPONENTS):
                continue
            out.error(
                "component.unknown",
                ("supports", name),
                f"no formulation in the model has component {comp!r}; have {sorted(dofs)}",
            )
    for case_name, case in spec.load_cases.items():
        for role, items in (("scaled", case.scaled), ("constant", case.constant)):
            for load_name, load in items.items():
                ref = ("load_cases", case_name, role, load_name)
                _load_components(load, loads, ref, out)


def _load_components(
    load: Load, accepted: Mapping[Per, set[str]], ref: tuple[str | int, ...], out: Collector
) -> None:
    local_ok = load.frame is not None
    assert load.per is not None  # noqa: S101 - set by Load.__post_init__
    here = accepted[load.per]
    for comp in load.components:
        if comp in here or (local_ok and comp in LOCAL_COMPONENTS):
            continue
        if comp == LoadComp.PRESSURE and here & {LoadComp.FX, LoadComp.FY, LoadComp.FZ}:
            continue
        if WEIGHTS.get(comp) in here:
            continue
        out.error(
            "component.unknown",
            (*ref, "components"),
            f"no formulation in the model accepts load component {comp!r} per "
            f"{load.per.value}; accepted {sorted(here)}",
        )


def _analyses(spec: ModelSpec, regs: Registries, used: list[Formulation], out: Collector) -> None:
    for name, analysis in spec.analyses.items():
        ref = ("analyses", name)
        if not _registered(out, (*ref, "kind"), analysis.kind, regs.analyses):
            continue
        kind = regs.analyses.get(analysis.kind)
        for formulation in used:
            if formulation.name not in kind.formulations:
                out.error(
                    "analysis.formulation",
                    (*ref, "kind"),
                    f"analysis {kind.name!r} does not support formulation {formulation.name!r}",
                )
        _options(kind.options, analysis.options, (*ref, "options"), out)
