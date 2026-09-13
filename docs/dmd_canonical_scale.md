# DMD Canonical Scale

DMD stores and calculates geometry in idTech4 engine units. The mapping is
strictly 1:1: one DMD unit equals one SVG viewBox unit, one idTech4 unit, one
inch, 25.4 mm, 2.54 cm, or 0.0254 m. DPI, paper size, monitor size, and SVG
pixel dimensions never rescale geometry. SVG Y-down conversion remains an
orientation transform only; it must not silently mirror or resize a plan.

Grid 16 is the preferred architectural grid and Grid 8 is supported for
construction/detail. Valid imported coordinates are preserved even when they
fall off those grids. Metric values shown by the Inspector are derived display
values; engine units remain editable and authoritative.

## Canonical presets

Wall thicknesses are Thin 8 u, Standard 16 u, and Thick 32 u. Heights are Low
128 u, Standard 160 u, Tall 256 u, Large 384 u, and Arena/Industrial 512 u.
Preview uses these actual Z dimensions.

Gameplay suitability is separate from Brush Safety. Corridors below 128 u or
ceilings below 128 u produce warnings but are not blocked solely for scale.
Player references are 74 u standing height, 38 u crouched height, 32 u width,
59–68 u eye height, 16–18 u normal step, and 24 u maximum reference step.

Rooms are classified from polygon floor area, not bounding boxes: SMALL below
25 m², NORMAL 25–120 m², LARGE 120–400 m², VERY_LARGE 400–1200 m², and ARENA
from 1200 m². SMALL/NORMAL rooms with aspect ratio at least 3 also receive the
informational NARROW tag. These classifications never change semantic type.

The thresholds encode the supplied calibration evidence (18 Doom 3 maps and
more than 1,100 measured regions); runtime classification does not depend on
loading an external CSV.
