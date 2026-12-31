# Format history

[Index](../README.md) | [Serialization](22-serialization.md)

JSON spec documents carry `"format": "fespec"` and `"format_version": "MAJOR.MINOR"`. A reader
accepts the same major and any minor up to its own. Bump the minor for additive, optional
fields; bump the major for anything an older reader would misread.

| Version | Change |
|---|---|
| 0.1 | First format (S3): collections `materials sections domains overlays frames supports load_cases combinations analyses`, `description`; kinded items carry `kind`; selectors as `label/dim`, `any_of`, `all_of`, `minus`; defaults omitted. |
| 0.2 | Added frame kind `normal` (S5). 0.1 documents still read. |
| 0.3 | Added the optional `couplings` collection (S8), kind `kinematic`; section kind `bar`. 0.1 and 0.2 documents still read. |
| 0.4 | Added material kind `mohr_coulomb` (`c`, `phi` in radians, optional `ft`) and `concrete.k` (default 4.0); collection `factors` (partial factor sets: `kinds` list and `materials` map of kinded partial factors, kinds `concrete`, `steel`, `mohr_coulomb`) and `Analysis.factors`. 0.1 to 0.3 documents still read. |
| 0.5 | Added FESA moduli: `concrete.Hc`, `concrete.Gc`, `concrete.Hgc` and `steel.Hs`, all optional. 0.1 to 0.4 documents still read. |
| 0.6 | Added coupling kind `embedded_bars` (ends are `"free"`, `"anchored"` or `{"coupling": name}`), material kind `bond` (`fb`) with a partial factors kind of the same name, `bar.diameter`, `bar.count` (default 1) and `bar.perimeter`; `bar.area` became optional. 0.1 to 0.5 documents still read. |
| 0.7 | Added the load component `pressure` and the optional `Load.into`. 0.1 to 0.6 documents still read. |
| 0.8 | Added the section kinds `rectangular_beam` and `i_beam`, and the overlay kind `beam_bars`. 0.1 to 0.7 documents still read. |
| 0.9 | Added the optional `smeared_reinforcement.direction`, a unit vector instead of `angle`. 0.1 to 0.8 documents still read. |
| 0.10 | Added the load components `gx`, `gy` and `gz` for self weight, and the optional `unit_weight` of the materials `linear_elastic`, `plate_yield_moments`, `concrete`, `steel` and `mohr_coulomb`. 0.1 to 0.9 documents still read. |
| 0.11 | Added the overlay kind `plate_bars`. 0.1 to 0.10 documents still read. |
| 0.12 | Added the section kinds `t_beam` and `polygon_beam`; a taper as the `section` of a domain (`{"stations": [...]}`); `beam_bars.place` with the kinds `row`, `around`, `between` and `at`, which replaces `z`, `y` and `spread`; the optional `curve` of `concrete` and `steel` with the kinds `parabola_rectangle` and `stress_strain`; the optional `embedded_bars.averaging_width`. 0.1 to 0.11 documents still read, and the old fields of `beam_bars` become a `between`. |
