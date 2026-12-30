# DoomEdit grid ground truth

`doomedit_grid8_reference.map` and `doomedit_grid16_reference.map` were authored
externally in DoomEdit by the project owner. They are intentional regression
references, not generated DMD output. Originally supplied in analysis/doom3_grid.

Classification: **DMD/HEXZOS AUTHORED TEST FIXTURE**. Content review found only
owner-authored primitive geometry, MAP plane/texture-matrix data, and textual
material identifiers (`unnamed`/`_emptyname`). No copied game-map geometry or
game asset payload is present.

Preserve their physical plane coordinates. Do not regenerate them from DMD or
normalize them to match DMD behavior. Texture paths are material references;
no game texture data is included in these MAP files.
