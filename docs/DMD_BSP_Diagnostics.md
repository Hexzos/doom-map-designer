# DMD BSP Warning Diagnostics

The non-fatal `FaceBSP` / `MakeTreePortals` warning observed with the M5.1
reference geometry remains under investigation. These isolation maps are meant
to narrow its scope; they do not establish a root cause or certify that a map
is leak-free.

## Isolation Maps

- `dmd_m5_1_bsp_test_a_rectangle.map`: one legacy rectangular Hollow Room.
- `dmd_m5_1_bsp_test_b_concave.map`: one optimized concave L-shaped Hollow Room.
- `dmd_m5_1_bsp_test_c_full.map`: the complete M5.1 Hollow and Solid shape set.

Each map contains exactly one player start and one light. Generate all three
with:

```text
# Historical generator is not distributed; use the maintained regression tests.
```

The files are written to `[historical local artifact; not distributed]`. Copy them into the
game's map directory and run `dmap` manually from the engine console:

```text
dmap maps/test/dmd_m5_1_bsp_test_a_rectangle
dmap maps/test/dmd_m5_1_bsp_test_b_concave
dmap maps/test/dmd_m5_1_bsp_test_c_full
```

Compare the `FaceBSP` and `MakeTreePortals` output rather than treating every
coplanar or touching surface as invalid. Adjacent structural brushes normally
share boundaries, so the generator reports coincident-plane candidates only as
diagnostic information.

## Interpreting the Comparison

| A | B | C | Suggested interpretation |
|---|---|---|---|
| Warning | Warning | Warning | Investigate the baseline room/export path before decomposition-specific geometry. |
| Clean | Warning | Warning | Focus on the concave Hollow shell or its decomposed floor/ceiling contacts. |
| Clean | Clean | Warning | Focus on interactions in the full multi-shape set or Solid geometry. |
| Clean | Clean | Clean | The warning may depend on the earlier generated file, engine state, or another external condition. |

These outcomes are evidence for further isolation, not proof of causation.
