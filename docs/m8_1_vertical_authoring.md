# M8.1 Vertical Authoring Profiles — integration contract

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M8.1 is closed as an authoring layer over the M8.0 vertical model. It supplies
validated guidance and explicit height selections; it does not replace local
object geometry, snap coordinates, or introduce gameplay requirements.

The final DMD authoring policy prefers grid 16 for primary structure, grid 8
for complex structure, and an adaptive 16-to-8 fallback when grid 16 cannot
preserve geometry cleanly. Grid 4 or smaller is valid only for explicit
fine/manual precision and should produce guidance or a warning. These values
are `DMD_AUTHORING_POLICY`, never a Doom 3 engine requirement.

## Authority and resolution

- `height_profile.py` is the runtime authority for the built-in clear heights:
  128, 144, 160, 192, and 256 units.
- `config.DEFAULT_GRID_SIZE` is the authority for the primary structural grid.
- `authoring_profile.py` derives its built-in values from those authorities and
  validates optional project overrides with structured diagnostics and safe
  field-level fallback.
- `profiles/doom3_authoring.json` is the shipped, versioned representation of
  that contract. A regression test prevents it from drifting from runtime.
- `selection_from_guidance()` is the explicit bridge from effective project
  guidance to object input: known values become `BuiltInHeight`; override-only
  values become `CustomHeight`.

Resolution is deterministic. A height profile describes `clear_height` only.
Every Room or Corridor owns its selection and resolves its final ceiling from
its local `base_z`. Floor, ceiling, and wall thickness remain independent local
dimensions. Grid values are authoring guidance only; invalid values fall back
and never trigger destructive snapping or silent geometry repair.

## Supported authoring paths

- Built-in profile selection: 128 / 144 / 160 / 192 / 256.
- Explicit custom height, including valid values introduced by an override.
- Legacy numeric height input, with no invented profile identity.
- Different profiles at the same base plane.
- The same profile at different base planes.
- Straight brush shells and curved hybrid rooms. Structural brushes remain the
  sealing authority; patches are visual companions and use the same resolved
  bottom/top planes.

The community authoring review remains evidence and guidance. It is not loaded
as runtime configuration and does not become an engine or gameplay rule.

## Final demonstration

Run `python tests/support/generate_vertical_authoring.py` to write
`[historical local artifact; not distributed]`. The map includes all
five built-ins, a controlled custom 176-unit override, two 160-unit rooms at
different base Z values, a corridor, independent invalid-property fallback,
and a 192-unit curved hybrid room.

## Readiness review

Deck work may assign base planes independently because profiles carry no
absolute Z and objects already expose `deck_id`/`z_offset`. Vertical Connector
work may connect independently resolved objects because no global active
height, global base plane, or implicit snapping is assumed. M8.2 can therefore
build on M8.1 without redesigning its profile model.

Automated regression establishes serialization and geometry consistency. The
generated map still requires the milestone's manual DoomEdit load, `dmap`, and
visual inspection before that external validation is marked complete.
