# M8.1.4 Profile Validation & Safe Overrides

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M8.1.4 adds safe configurability around M8.1.3 without changing geometry.

```text
immutable built-in profile
          +
copied user override
          |
property validation
          |
          +-- accepted user properties
          +-- built-in fallback for invalid properties
          v
immutable effective profile + structured diagnostics
```

## Profiles and ownership

The built-in production representation is
`profiles/doom3_authoring.json`; the runtime immutable default is
`BUILT_IN_DOOM3_AUTHORING_PROFILE`. Historical
`doom3_dimensions_v1_1.json` remains research evidence and is never loaded as
a user configuration.

The global authoring profile contains height guidance, whether Custom is
offered by authoring tools, grid policy, thickness guidance, and evidence
semantics. It does not replace per-object `BuiltInHeight` or `CustomHeight`.
A Room may therefore use Custom 176 even when 176 is absent from global
guidance.

## Merge and rollback

Overrides are partial. Missing properties inherit built-ins. Each independent
property is validated separately; an invalid primary grid does not discard a
valid complex grid or height list. "Rollback" means selecting the corresponding
built-in value in the effective profile. The source file and caller dictionary
are never rewritten or mutated.

```json
{
  "vertical": {"height_guidance": [128, 176, 256]},
  "grid": {"primary_structural": -16, "complex_structural": 8}
}
```

This resolves to primary 16 (fallback), complex 8 (accepted), and heights
128/176/256 (accepted).

## Validation and diagnostics

Dimensions must be numeric, finite, and positive. Guidance lists are sorted
and deduplicated deterministically. Grids must use the supported power-of-two
DoomEdit/DMD representation from 0.125 through 256. Grid 4 or lower is valid
but emits `PROFILE_FINE_GRID` with `WARNING`; it is not automatically replaced.
Grid remains independent from structural thickness.

Diagnostics provide severity, code, path, message, fallback state, original
value, and effective value. Unknown fields are ignored with
`PROFILE_UNKNOWN_FIELD`. Malformed/empty/wrong-root JSON returns the complete
built-in profile plus `PROFILE_PARSE_FAILED`; arbitrary JSON repair is not
attempted.

## Boundaries

No automatic snapping, 16→8 geometry conversion, Hollow change, SVG change,
patch change, Deck, connector, Door, GUI, or `.dmd` serialization is included.
Invalid configuration therefore cannot become geometry input: only the
validated immutable effective representation is exposed.
