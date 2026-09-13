# M14.11 — Editor layout, contextual UI and ProtoBrush

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M14.11 reorganizes the editor presentation layer without changing semantic-to-physical generation. The default composition is Project on the left, the active viewport in the center, contextual Tools on the right, and Inspector / Problems / Output / History in the bottom workflow dock. Docks remain movable, collapsible and persistent; **View > Maximize Viewport** and **View > Reset Editor Layout** provide explicit recovery paths.

## Contextual workflow

The right Tools dock follows SVG, 2.5D, Brush and 3D. The extrusion workflow has moved out of the central viewport into the 2.5D Tools page. The bottom Inspector keeps selection changes from resizing the right-hand tool area. Import Review remains available as an additional bottom tab.

Labels default to `SELECTED_ONLY`; `OFF` and `ALL` are available under **View > Labels**. Persistent UUIDs stay hidden from viewport labels by default and remain available through Inspector/advanced diagnostics.

## ProtoBrush and spatial views

The 2.5D viewport builds its preview through `PhysicalCommitService.propose(..., CommitScope.ALL)`. It renders vertices reconstructed by `PlaneSolidService` from each proposed convex brush, so hollow walls, floors, ceilings, solids, void behavior and CSG opening results are represented by the same candidate data used by physical commit. Preview creation does not mutate Physical World.

Spatial view modes are Perspective, Top, Front, Back, Left, Right and Bottom. Perspective supports right-button look, middle-button pan, wheel dolly and WASD/QE keyboard navigation. `F` and `Home` retain selection/project framing. Camera changes are editor state: they do not enter undo/redo or dirty `.dmd` content.

## Validation

- M14.11 automated contract: `tests/test_m14_11_editor_layout_and_spatial_preview.py`
- Reference project: `[historical local artifact; not distributed]`
- Machine-readable report: `[historical local artifact; not distributed]`
- M14.10 physical semantics, openings, coordinate orientation, autosnap and export behavior are unchanged.

Current gate: `READY_FOR_MANUAL_GUI_VALIDATION`.

## Corrective pass: Free camera and view management

2.5D and Brush now expose the same compact view set: Free, Perspective,
Top, Bottom, Front, Back, Left and Right. Free is the active navigation
mode; Perspective is framed inspection; the six axis views are orthographic
pan/zoom workspaces. Camera state is held separately per view for the current
application session and does not persist into `.dmd` project data.

DMD Standard uses a conflict-safe spatial fallback:

- Arrow Up/Down: forward/backward
- Arrow Left/Right: strafe left/right
- Page Up/Page Down: vertical movement
- MMB drag: mouse look in Free; pan in every other view
- RMB click: contextual quick actions
- mouse wheel: zoom/dolly
- Shift: faster movement; Ctrl: precision movement

Numpad 8/2/4/6/9/3 are optional aliases when Qt reports the Keypad modifier.
WASD is not required. Existing DMD Standard, CAD / Vector, Blender and Classic
Radiant profiles remain available; spatial bindings are declared through the
same preferences binding registry.

FREE is an unrestricted editor camera, not a player controller: collision is
off and the camera may cross walls, floors, ceilings, solids and generated
brushes. Forward/backward follow the current yaw on the horizontal plane;
left/right always strafe and never rotate. Held movement is integrated by the
shared camera service using `displacement = direction × speed × delta_time` at
a 16 ms update cadence. A tap uses a small 1/120-second inspection step. Speed
is centralized at 320 world units/second. The software preview performs no near
plane rejection; `CAMERA_NEAR_CLIP = 1.0` records the stable target for a future
depth-buffer renderer, allowing close technical inspection without early loss.

While FREE owns focus, movement keys are accepted by the viewport and cannot
move authored objects. Losing focus clears held input. MMB look exclusively
changes yaw/pitch until release, after which normal selection resumes.

**Reset Camera** restores only the active view. **Reset All Views** restores
all stored camera states. **Reset Editor Layout** remains a separate dock/panel
operation. Frame Selection and Frame All remain available from the View menu.

## Height and Z fidelity

ProtoBrush is regenerated from the current non-destructive `BrushProposal`.
Low (96), Standard (128), Tall (160) and Custom heights—including the 224-unit
reference—therefore reach the actual candidate planes. The same path reflects
object Z Offset and Deck Base Z. Front/Left/Right expose vertical dimensions;
Top exposes footprint fidelity. Hollow proposals use lightly filled individual
wall/floor/ceiling brushes, while Solid uses a visibly occupied volume style.

Manual fixture:
`[historical local artifact; not distributed]`.

### Current Proposal versus generated Physical World

The final corrective pass fixes a post-generation preview defect. Its root
cause was not rendering or a brush cache: physical commit sets
`authoring_locked`, and the extrusion workflow consequently omitted/rejected
vertical configuration changes. Manual Preview also regenerated without first
applying the values visible in its controls.

Authoring lock still protects source and XY geometry, but Height, Thickness,
Construction and Z Offset now form an editable *next physical proposal*.
Pressing Preview always applies the current Express or Manual controls and
rebuilds ProtoBrush. Existing generated brushes and their fingerprints remain
unchanged. Revision comparison exposes `PHYSICAL_STALE`, presented as “Changes
not generated”. Generate Deck becomes Regenerate Deck once physical output
exists; only that explicit action replaces Physical World.

The resulting workspace contract is:

- SVG: source geometry.
- 2.5D: what will be generated from current configuration.
- Brush: what has already been generated.

Changing Standard → Tall → Low after generation therefore updates only 2.5D
until Regenerate is invoked. Express Preview preserves the existing object Z
Offset instead of silently resetting it. Thickness and Deck Base Z participate
in the same proposal invalidation path.

The compact Tools state makes the mutation boundary visible:

- No Physical World: `Generate Deck` + `Not generated`.
- Proposal matches Physical: disabled `Generated / Current` + `Current`.
- Proposal differs: `Regenerate Deck` + `Changes not generated`.

Preview never invokes a physical command. Generate/Regenerate is the only
button in this workflow that commits `BrushProposal` into Physical World.
Pending proposal configuration is normal authoring data, so saving `.dmd`
persists it and its revision relationship; the visual ProtoBrush itself remains
derived and is rebuilt from that authoring state when the project is reopened.

## Brush selection and contextual actions

Brush supports normal click replacement, Shift+Click add/remove, empty-click
clear and Shift+empty preservation. Ctrl+A selects compatible visible brushes.
Selection is editor state and creates no undo entry. Contextual Tools invoke the
existing safe, undoable backends for Move +X, Rotate 15 degrees, Resize 10%,
Lock, Unlock, Hide Selected, Show All and Rebuild Affected. Merge remains a
disabled M14.12 reservation. Face, Edge and Vertex retain the component support
already provided by the M14.4 physical editing domain.

Manual hardware validation is still required against the authoritative Windows
artifact before M14.11 can be marked complete.

## Final corrective pass: Source selection and generated groups

The 2.5D viewport now defaults to **Source** selection. Click selects the
persistent semantic owner ID, Shift+Click toggles it, empty click clears, and
repeated double-click cycles overlapping visible candidates. This selection is
editor-only: it does not dirty the project or create Undo history. Height,
Thickness, Construction and Z Offset continue to support one compound,
undoable change across the selected semantic objects.

Each generated semantic owner is represented in Physical World as one group.
Its floor, ceiling, walls or solid remain internally locked by default, while
Move, Rotate and Scale operate on the complete group. Multi-group transforms
are atomic and use one shared world-space pivot for rotation and scaling.

Brush workspace defaults to **Group / Object** and additionally exposes Brush,
Face, Edge and Vertex modes. Direct child editing requires an explicit
**Unlock Selected Brush** action. Floor and ceiling components require the
separate **Advanced Unlock Floor/Ceiling** action. A child edit changes the
group state to `MANUALLY_MODIFIED`; a group transform changes it to
`GENERATED_TRANSFORMED`. Both states preserve the semantic source/proposal and
block silent regeneration through the existing conflict review path.

Automated regression: **1122 passed**. Dedicated final-pass contract:
`tests/test_m14_11_source_groups_contract.py` (**5 passed**).

Current gate: `READY_FOR_MANUAL_GUI_VALIDATION`; M14.11 is not complete and
M14.12 is not ready until the Windows artifact is manually validated.

## FREE camera hotfix

FREE is no longer implemented as a pan/orbit variant. Both 2.5D and Brush
delegate FREE input to the shared `FirstPersonNoclipController`, whose state is
position, yaw and pitch. It derives full look-forward, horizontal forward,
horizontal right and stable world-up vectors. Arrow/Page inputs only set held
state; a timer integrates one normalized direction using delta time. Qt key
auto-repeat causes no physical displacement.

FREE rendering now projects world points relative to the camera position and
orientation. MMB changes yaw/pitch, Up/Down move along camera-local horizontal
forward, Left/Right strafe, and Page Up/Down move along world Z. There is no
orbit target, collision query, project mutation or Undo command. Consequently
the camera can cross every generated wall, floor, ceiling and solid.

Top, Bottom, Front, Back, Left and Right retain their independent orthographic
pan/zoom/frame behavior. Dedicated hotfix coverage verifies perpendicular yaw
movement, perpendicular strafe without yaw mutation, 30/120 FPS distance
equivalence and crossing an intervening conceptual wall plane.

Viewport navigation is unified around pressed MMB: SVG and non-FREE spatial
views pan, while FREE uses the same gesture for yaw/pitch mouse-look. RMB is
reserved for contextual quick actions such as Duplicate and Delete. Wheel zoom
behavior is unchanged.

The MMB contract covers every viewport: SVG pans, every non-FREE 2.5D/Brush/3D
camera pans, and FREE interprets the drag as mouse-look.
The wheel zooms in every spatial mode, including FREE through a renderer-local
focal zoom that does not change camera position or authored geometry.

SVG Tools is functional rather than descriptive. Its draggable Create palette
contains Room, Corridor, Solid, Void and Reference combined with Rectangle,
L Shape, U Shape, Polygon and Rounded Rectangle previews. Dropping a palette
entry creates an undoable semantic vector at the snapped viewport coordinate;
double-click creates through the same command path. A dedicated SVG Editing
section exposes Object/Node modes, Duplicate, Mirror, Rotate, Scale, Snap
Connection and authoring lock controls.

After physical extrusion, SVG draws a persistent in-viewport frozen-authoring
banner in addition to interaction warnings. Generated physical groups can be
drag-moved in non-FREE Brush views and transformed through the Tools controls;
Group/Object transforms remain atomic, while individual Brush transforms obey
the granular and advanced unlock contract. Move, rotate and scale are undoable
in either selection scope.

The follow-up UX correction replaces transform-only Brush panning with explicit
scene-center navigation, backed by an expanded navigation extent after framing.
MMB panning is verified independently in Perspective, Top, Bottom, Front, Back,
Left and Right. Changing Group/Object to BRUSH clears the previous group
selection; repeated double-click then cycles overlapping generated floor,
ceiling and wall brush IDs.

Create drag now carries a visible cursor-following preview. Drop placement is
centered on the snapped pointer location and uses semantic defaults: Room
384×320, Corridor 320×128, Solid 160×160, and Void/Reference 256×192 world
units. This prevents newly dropped corridors from beginning below practical
player width while keeping initial shapes editable.

The right Tools dock uses internal navigation tabs: SVG has Create/Edit, while
Brush has Transform/Components/Visibility. Only one tool category is visible
at a time, and the Components tab provides explicit Group/Object and individual
BRUSH selection actions plus granular unlock controls.

Imported deck compatibility no longer assumes every deck implementation exposes
`base_z` directly; missing values resolve safely to zero. Preview and Generate
button slots catch and report failures in Output, and emit explicit started,
success or error records. AutoSnap prioritizes valid parallel edge-to-edge
matches before vertex fallbacks to keep the final release aligned with the edge
shown during preview. Delete/Backspace and RMB Delete are available in SVG,
2.5D, Brush and 3D; mutations remain undoable.

The two competing 2.5D presentation modes are consolidated into one permanent
**Brush Proposal** view. It is the exact non-destructive candidate consumed by
Generate, while SVG remains the authoritative semantic preview. The legacy
commit control remains internally compatible but is not duplicated in Tools.

SVG Tools adds a Semantic tab with Room, Corridor, Solid, Void and Reference
swatches using the viewport color language. Double-click assigns the semantic
type to the current selection; dragging a swatch onto a vector resolves the
object under the cursor and applies the same undoable semantic command. This is
not decorative recoloring: the assigned kind continues into AUTO construction
resolution and physical generation.

Delete in 3D resolves rendered generated objects through either their physical
ID or semantic owner ID. Complete physical groups are removed atomically by a
dedicated undoable command; individual BRUSH selection continues to delete only
the selected physical component.
