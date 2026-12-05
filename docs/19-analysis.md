# 19 Analysis and solver settings

[Index](../README.md) | Prev: [couplings](18-couplings.md) | Next: [validation](20-validation.md)

```python
Analysis(
    name="ULS",
    kind="fela.lower_bound",        # registered by consumer
    loading="LC1",                   # load case or combination name
    options={"solver": "clarabel"}, # validated against the kind's options type
)
```

- `kind` is a registered name, like formulations. Each kind declares the formulations it
  supports and its options dataclass.
- Suggested kinds: `fela.lower_bound`, `fela.upper_bound`, `fesa.linear`,
  `fesa.complementary_energy` (ReCoDeAn), `fesa.incremental` (steps of load factor).
- Several analyses per spec. Resolve takes an optional analysis name to validate against it.
- Solver options are opaque to the core beyond the dataclass check. Solver backends stay in
  consumers.

## Staged analyses (later)

ReCoDeAn idea: FELA to find collapse, then FESA in steps. Model as a list of analyses with a
`depends_on` name. Not in v1.
