# DMD — UI / UX / INTERACTION RULES / AND MORE

These rules are repository-wide and apply to all current and future DMD
workspaces unless a milestone explicitly documents a justified exception.

They are architectural rules, not suggestions.

DMD must not expose implementation complexity directly as UI complexity.

The application is an authoring tool first.
The viewport and user workflow take priority over forms, internal state,
debug output, and model implementation details.


## 1. CORE UI PRINCIPLE

Always prefer:

LESS UI, NOT LESS CAPABILITY.

CONTEXT BEFORE OPTIONS.

TASKS BEFORE PARAMETERS.

VIEWPORT FIRST.

VISUAL FEEDBACK BEFORE NUMERIC CONFIGURATION.

PROGRESSIVE DISCLOSURE BEFORE PERMANENT CONTROLS.

Do not expose every available model property merely because the property
exists in code.


## 2. REFERENCE EDITOR PHILOSOPHY

DMD has its own UI language, but its interaction architecture should learn
from mature editors.

Use the following references by role:

### TrenchBroom
Primary reference for:
- spatial editing simplicity
- brush-oriented workflows
- viewport-first interaction
- compact tool presentation
- drag/drop creation
- inspector separation
- low visual noise

### Blender
Primary reference for:
- task-oriented workspaces
- G / R / S modal transforms
- modal operation feedback
- contextual controls
- collapsible advanced settings
- viewport interaction
- status-bar hints

### Unreal Editor
Primary reference for:
- global application hierarchy
- viewport toolbar separation
- project/outliner structure
- Details/Inspector concept
- asset browsing
- bottom diagnostics/output areas

### Godot
Primary reference for:
- contextual Inspector
- property grouping
- progressive disclosure
- collapsible sections
- avoiding irrelevant controls
- dock organization

### DoomEdit / DarkRadiant
Primary reference for:
- idTech4-specific workflows
- material/texture browsing
- texture folder hierarchy
- thumbnail-based material browsing
- brush/entity authoring conventions

Do NOT blindly clone the visual style, colors, icons or complete layout of
another editor.

Extract interaction patterns and adapt them to DMD.


## 3. UI CONTROL CLASSIFICATION

Every visible UI control must belong to exactly one primary category.

### TOOL
Answers:

"What operation do I want to perform?"

Examples:
- Create
- Clip
- Split
- Extrude
- CSG Subtract
- Import SVG


### PROPERTY
Answers:

"What property does the current selected object or configuration have?"

Examples:
- Height
- Wall Thickness
- Material
- Position
- Rotation


### VIEW CONTROL
Answers:

"How do I want to see or interact with the viewport?"

Examples:
- Top / Front / Side / Free
- Grid
- Snap
- Object Mode
- Node Mode
- visualization mode


### PROJECT STRUCTURE
Answers:

"What exists in the project?"

Examples:
- Sources
- Decks
- Physical World
- Technical Entities


### ASSET
Answers:

"What reusable game content do I want to browse or apply?"

Examples:
- Materials
- textures
- future model assets


### DIAGNOSTIC
Answers:

"What happened or what is wrong?"

Examples:
- Problems
- Output
- validation results
- VFS diagnostics


### GLOBAL COMMAND
Answers:

"What application/project-level action do I want to perform?"

Examples:
- Save
- Build
- Validate Physical World
- Export MAP


Do not mix categories just because their implementation currently exists
inside the same Python module.


## 4. CANONICAL DMD INFORMATION ARCHITECTURE

The canonical application hierarchy is:

### GLOBAL MENU

File
Edit
View
Mode
Build
Help


### WORKSPACES

SVG
2.5D
BRUSH
3D


### PROJECT / HIERARCHY

Sources
Decks
Physical World
Technical Entities


### VIEWPORT

The viewport is the main authoring area.

Viewport-specific controls belong in the viewport toolbar rather than in
general Tools panels.


### TOOLS

Tools answers:

"What operation do I want to perform?"

Tools must not become a general storage location for properties,
diagnostics, view options and project state.


### INSPECTOR

Inspector answers:

"What properties does the current selection/context have?"

The Inspector must be contextual.

Do not show irrelevant properties for the selected object type.


### BOTTOM DOCK

Canonical bottom dock:

Inspector
Materials
Problems
Output
History
Import Review

Individual panels may support docking, undocking, resizing and restoring
their layout.

Undocking must not create duplicated authoritative models or state.


### STATUS BAR

Use the status bar for compact contextual state such as:

- active workspace
- interaction mode
- grid
- snap
- selection summary
- active modal operation
- keyboard/mouse hints


## 5. PROGRESSIVE DISCLOSURE

Do not show all possible controls at once.

Controls must be divided into:

### PRIMARY
Frequently required for the current workflow.

Visible immediately.


### SECONDARY
Useful but not required for the normal workflow.

Place in compact secondary areas where appropriate.


### ADVANCED
Rarely required or expert-level configuration.

Collapsed by default.


### CONTEXTUAL
Only meaningful in a specific state.

Do not display until that state exists.


Examples:

Manual Base Z:
only visible when Manual placement is selected.

Reference Deck:
only visible when relative Deck placement requires a reference.

Hollow component thickness:
only visible for enabled Hollow components.

Cutter controls:
only visible during operations that require Target/Cutter semantics.


## 6. DO NOT MIRROR DATA MODELS INTO UI

A data model containing fields such as:

- placement_mode
- reference_deck
- margin
- exact_margin
- object_z_offset
- manual_base_z

does NOT imply that all fields should be permanently visible.

First determine the user task.

Design the workflow around the task.

Only then expose the minimum controls required to accomplish it.


## 7. SCROLLING RULE

Any side panel, tool panel, Inspector or dock whose contents may exceed the
available vertical space must support natural vertical scrolling.

This applies to:

- SVG tools
- 2.5D tools
- Brush tools
- 3D tools
- Inspector
- Materials when needed
- other long contextual panels

Do not solve vertical overflow by:

- hiding controls outside the viewport
- reducing controls to unusable sizes
- relying on a specific monitor resolution

The UI must remain usable on reduced-height windows.

Whenever practical, keep the primary workflow action reachable without
requiring excessive scrolling.


## 8. COLLAPSIBLE SECTIONS

Use collapsible sections for secondary and advanced settings.

Advanced sections must:

- expand downward
- be collapsed by default unless context strongly requires otherwise
- preserve their state where appropriate
- not contain essential primary workflow actions

Avoid deep nested collapsibles.

One or two levels maximum in normal workflows.


## 9. VISUAL HIERARCHY

Do not create walls of equally weighted:

- QPushButton
- QComboBox
- QSpinBox
- QGroupBox
- QLabel

The visual hierarchy must communicate importance.

Primary action:
clear and easy to find.

Secondary action:
less visually dominant.

Property:
compact.

Advanced property:
collapsed/contextual.

Current state:
represented as state, not as a large action button.

Diagnostic:
displayed in diagnostic surfaces, not inside authoring tools.


## 10. MODAL OPERATIONS

Spatial editing operations should prefer viewport-driven modal interaction
where appropriate.

Examples:

G = Move
R = Rotate
S = Scale
E = Extrude
Delete = Delete
Enter = Confirm
Esc = Cancel

A modal operation should provide:

- viewport feedback
- preview/ghost geometry
- status-bar hints
- explicit confirm/cancel semantics

Do not replace intuitive viewport manipulation with large permanent numeric
forms unless numeric input provides useful precision as a secondary method.


## 11. AUTHORITATIVE UI / VIEWPORT SYNCHRONIZATION

Whenever an operation can be performed through both:

- viewport interaction
- numeric UI

both must edit the same authoritative model state.

Changes must remain bidirectionally synchronized.

Examples:

G Move ↔ Position fields
R Rotate ↔ Rotation
S Scale ↔ Scale

Do not maintain parallel independent transform states.


## 12. WORKFLOW-FIRST DESIGN

Before implementing or redesigning a panel, write the user's primary task.

Examples:

2.5D:
Select Deck
→ configure extrusion
→ Preview
→ inspect
→ Generate

SVG Candidate:
Import
→ visual preview
→ drag into viewport
→ placement ghost
→ provisional placement
→ adjust
→ Accept / Cancel

Materials:
Browse/Search
→ visually identify material
→ select
→ apply

Do not design the UI around the order of internal API calls.


# WORKSPACE-SPECIFIC RULES


## 13. SVG WORKSPACE

SVG is the conceptual/vector authoring workspace.

Primary responsibilities:

- create vectors
- edit vectors
- transform vectors
- assign semantics
- organize Decks

Object Mode / Node Mode are interaction modes and belong with viewport
interaction controls.

Do not duplicate them across multiple UI locations.

SVG Tools should contain operations, not display configuration.


## 14. 2.5D WORKSPACE

2.5D is the vertical configuration and extrusion-preview workspace.

The normal workflow must remain visually simple.

Primary configuration:

- Deck
- Height
- Walls
- Floor / Ceiling

Primary actions:

- Preview Extrusion
- Generate Brushes

These actions must not disappear during UI refactors.

Generate must remain properly gated by valid preview/state.

Advanced configuration must be collapsed and contextual.

Do not expose all vertical placement implementation fields simultaneously.

Deck organization itself belongs primarily to SVG / Project structure.


## 15. BRUSH WORKSPACE

Brush Mode is the Physical World authoring workspace.

Primary tool families:

Create
Transform
Edit
CSG
Technical

Do not continually add top-level tabs for every subsystem.

Validation belongs primarily under Build and reports to Problems/Output.

Visibility is primarily a View concern.

Repair operations should appear contextually or through diagnostics where
possible rather than permanently dominating the tool UI.


## 16. BRUSH CREATE

Create must prioritize visual spatial workflows.

Primitive creation should be direct and viewport-oriented.

SVG import must not become a large configuration form.


### SVG Candidate workflow

Import SVG
→ visual candidate preview
→ drag preview into viewport
→ extruded ghost
→ provisional placement
→ transform if needed
→ Accept / Enter
or
→ Cancel / Esc

The candidate preview itself must be draggable.

A static thumbnail is insufficient.

No Physical World mutation occurs before Accept.

Accept creates one undoable commit.


## 17. SVG CANDIDATE SOLID / HOLLOW

Construction modes:

Solid
Hollow

They are construction recipes, not semantic Room/Corridor assignment.


### Solid

When Solid is active, hide Hollow-specific controls.


### Hollow

Expose only when Hollow is selected:

- Walls
- Floor
- Ceiling

Default all enabled.

At least one component must remain enabled.

Thickness controls are contextual.

Only show thickness for active components.

The imported SVG outline is the authoritative OUTER footprint.

Wall thickness develops inward where valid.

Do not silently alter the authored outer dimensions.


## 18. MATERIALS

Materials is an ASSET browser.

It is not a VFS console.

Canonical location:

bottom dock navigation.

Materials must support:

- dock
- undock
- redock
- resize
- layout restoration

while retaining one authoritative material/VFS model.


### Material Browser workflow

Find
→ visually recognize
→ select
→ apply


### Browser organization

Use a DoomEdit/DarkRadiant-inspired virtual texture hierarchy.

Example:

textures/
    base/
    common/
    decals/
    doors/
    hell/
    lights/
    metal/

Do not display the complete PK4 filesystem.

Only material/texture browsing belongs in this browser.


### Previews

Materials must provide visual previews where resolvable.

Do not eagerly load or generate every thumbnail at application startup.

Use lazy/on-demand preview generation:

VFS index
→ virtual folder
→ selected folder
→ visible entries
→ preview generation/loading
→ cache

A material declaration may reference one or more image stages.

Do not assume:

material_name == texture_filename

Use a useful representative visual stage where possible.

If no preview can be resolved, display a safe placeholder.


## 19. VFS / PK4 DIAGNOSTICS

Raw VFS/PK4 processing logs must not appear inside Materials.

Examples:

- scan timing
- file counts
- precedence messages
- overridden assets
- malformed declaration diagnostics

route to:

Output

Actionable errors may additionally create:

Problems

The asset browser must remain focused on assets.


## 20. PROJECT TREE

Project hierarchy represents project structure.

It must not become another generic property editor.

Canonical concepts include:

Sources
Decks
Physical World
Technical Entities

Selection in the Project Tree should update the viewport and contextual
Inspector.


## 21. VALIDATION / PROBLEMS / OUTPUT

Validation commands and validation results are separate concepts.

Commands belong under Build or an appropriate contextual action.

Results belong in Problems.

Detailed logs belong in Output.

Do not place large validation command sets permanently inside ordinary
editing panels.


## 22. STATE VS ACTION

Never present state as if it were an operation when a compact state control
is more appropriate.

Examples:

Lock state
interaction mode
construction type
selection mode

Prefer a clear state representation rather than multiple mutually exclusive
large action buttons.


## 23. DISABLED ACTIONS

Disabled actions must explain why they are unavailable.

Use contextual tooltip/status information.

Do not leave important disabled controls silently unexplained.


## 24. DRAG AND DROP

Where drag/drop improves spatial understanding, prefer it over form-driven
placement.

The drag source must provide clear visual affordance.

The viewport must show a ghost/provisional representation.

Preview must match commit geometry.


## 25. PREVIEW / COMMIT SEPARATION

Preview operations are non-destructive.

The authoritative project must not change until explicit commit.

For provisional workflows:

Preview
→ provisional state
→ Accept / Cancel

Accept:
one logical undo command.

Cancel:
no project mutation.


## 26. DO NOT ADD UI TO PROVE A FEATURE EXISTS

A feature does not require a permanent button merely to demonstrate that it
exists.

Before adding a new control, determine whether the feature belongs in:

- existing tool
- contextual Inspector
- viewport toolbar
- global menu
- Build
- View
- bottom dock
- modal operation
- Problems recommendation
- Output

Adding another button/tab is the last option, not the first.


## 27. NO DUPLICATE COMMAND SURFACES WITHOUT JUSTIFICATION

Avoid exposing the same operation in multiple permanent places.

A command may have:

- one canonical UI location
- keyboard shortcut
- context menu

when useful.

Do not create multiple equal-authority buttons that can drift apart in state
or behavior.


## 28. UI CHANGES REQUIRE REAL RUNTIME VALIDATION

Passing unit tests is not sufficient for UI acceptance.

Any meaningful UI/UX modification must be validated through the actual
runtime widget path.

Where relevant test:

Qt event
→ command routing
→ selection/context
→ operation/service
→ authoritative project model
→ Undo
→ viewport refresh
→ Inspector/tree refresh
→ persistence


Manual packaged application validation is mandatory for milestone acceptance.

Specifically verify:

- controls are visible when required
- contextual controls appear/disappear correctly
- scrolling works
- reduced-height layouts remain usable
- docks can dock/undock/redock
- previews are interactive where specified
- disabled actions explain their state
- no essential workflow disappeared during simplification


## 29. RESPONSIVE DESKTOP LAYOUT

Do not assume one monitor resolution.

Panels must tolerate:

- reduced window height
- reduced window width
- high-resolution displays
- multi-monitor dock/undock workflows

The viewport should retain priority when resizing.


## 30. BEFORE ADDING A NEW UI FEATURE

Before implementation, answer:

1. What user task does this support?
2. Is it a Tool, Property, View, Structure, Asset, Diagnostic or Global command?
3. What is its canonical UI location?
4. Is it always relevant?
5. Can it be contextual?
6. Can it be modal?
7. Does an existing surface already provide this operation?
8. Does it need permanent visibility?
9. What visual feedback does the viewport provide?
10. How is it validated in the real runtime?

If these questions are not answered, do not add the permanent control.


# SNAP / GEOMETRY INTERACTION PROTECTION

## 31. DO NOT MODIFY SNAP SEMANTICS DURING GENERAL UI WORK

Grid / Snap / Smart Guides / authored geometry behavior is a geometry and
interaction concern.

Do not modify its semantics as part of unrelated UI cleanup.

Any root-cause changes to SVG Move/Snap/Smart Guides must be handled under
the dedicated milestone responsible for that behavior.

UI refactors must preserve current geometry behavior unless the task
explicitly targets Snap.


# MILESTONE DISCIPLINE

## 32. DO NOT EXPAND SCOPE SILENTLY

Do not start a later milestone or implement future roadmap features simply
because they appear adjacent to the current work.

If a useful improvement is outside scope:

document it
and defer it.

Do not silently implement it.


## 33. REPORT UI DECISIONS

When completing a substantial UI task, report:

- controls added
- controls removed
- controls relocated
- controls made contextual
- controls moved to Advanced
- duplicated controls eliminated
- scrolling changes
- modal interaction changes
- authoritative state used
- runtime tests performed
- packaged manual validation performed

This allows UI complexity to be reviewed over time.


# FINAL DESIGN PRINCIPLE

DMD should feel like an editor, not a configuration utility.

The user should manipulate the map and receive immediate visual feedback.

Internal architecture may be complex.

The interaction model should not be.

## DRAG AND DROP ARCHITECTURE

DMD uses Qt/PySide6 native drag-and-drop as the authoritative desktop
drag-and-drop implementation.

Do not introduce independent drag/drop frameworks unless Qt is proven
insufficient for a documented requirement.

Drag/drop must be implemented as shared editor infrastructure, not as
isolated widget-specific behavior.

Canonical flow:

Drag Source
→ QDrag
→ typed QMimeData payload
→ Viewport dragEnterEvent
→ Viewport dragMoveEvent
→ DMD Drop Router
→ typed Drop Handler
→ placement ghost / preview
→ provisional operation
→ Accept / Cancel
→ authoritative DMD Command
→ Undo Stack
→ Project
→ Viewport refresh

Widgets must not directly mutate the Project from dropEvent.


### Supported Drag Sources

Only UI elements that explicitly advertise drag/drop may initiate an
authoring drag.

Examples include:

- Brush SVG Candidate preview
- Material/Texture Browser items
- future model/OBJ asset previews
- other explicitly designed asset/tool previews

Ordinary labels, property fields, tree rows and buttons must not become
draggable accidentally.


### Typed Payloads

Do not communicate authoring drops using plain display text.

Use explicit DMD MIME payload types.

Examples:

application/x-dmd-svg-candidate
application/x-dmd-material

Future payloads may include:

application/x-dmd-model
application/x-dmd-prefab

Payloads must contain stable identifiers/data required to resolve the
authoritative source object.

Do not serialize unnecessary heavyweight geometry/assets into every mouse
move.


### Viewport Drop Router

The viewport must use one shared drop-routing layer.

The router determines:

- active workspace
- payload type
- whether the current viewport accepts that payload
- target world position
- required placement operation
- preview/ghost behavior
- rejection reason

Do not duplicate dragEnter/drop logic independently for every feature.


### Drag Acceptance

A viewport accepts a drag only when:

1. MIME type is supported.
2. Active workspace permits the operation.
3. Payload resolves to a valid authoritative source.
4. A valid world-space target can be computed.

Rejected drops must not mutate project state.


### Preview During Drag

When an authoring asset enters a compatible viewport:

dragEnter
→ validate payload
→ create transient preview

dragMove
→ update preview from cursor/world hit

dragLeave
→ destroy transient preview

drop
→ convert transient preview into provisional operation where required

The transient preview must not belong to Physical World or the persistent
Project model.


### SVG CANDIDATE

Brush SVG Candidate uses the shared drag/drop infrastructure.

Candidate Preview
→ QDrag
→ application/x-dmd-svg-candidate
→ Brush Viewport
→ extruded ghost follows world cursor
→ Drop
→ provisional placement

Drop does NOT immediately commit.

After Drop:

G / R / S may adjust the candidate.

Enter / Accept commits.

Esc / Cancel removes it.

Accept produces one undoable DMD command.


### MATERIAL DRAG

Materials uses the same infrastructure with a different payload.

Material thumbnail
→ QDrag
→ application/x-dmd-material
→ compatible viewport surface

During hover, highlight the candidate receiving surface where practical.

Drop applies the material through the authoritative material/surface command
and Undo Stack.

Do not implement Material drag/drop as a separate unrelated input system.


### COORDINATE SYSTEM

Drag/drop UI coordinates must never be treated directly as DMD world
coordinates.

The receiving viewport owns:

screen/widget position
→ viewport projection
→ world-space target

Do not let source widgets calculate world placement.


### CLICK VS DRAG

A draggable preview/item must distinguish normal click from drag.

Do not begin QDrag immediately on mouse press.

Use Qt's platform drag threshold, e.g. QApplication.startDragDistance(),
or the appropriate Qt style hint.

This preserves:

Click
→ select/open

Drag beyond threshold
→ begin drag operation


### CURSOR / FEEDBACK

Compatible viewport:
show accepted drag feedback and placement preview.

Incompatible viewport:
show rejected/no-drop feedback.

The user must be able to understand whether releasing the mouse will perform
an operation.


### SCROLLABLE SOURCE PANELS

Drag sources may exist inside QScrollArea/QAbstractItemView-based panels.

Scrolling infrastructure must not break drag initiation.

Dragging a thumbnail/candidate and scrolling a source browser are separate
interactions.


### ONE INPUT ARCHITECTURE

Do not implement parallel systems such as:

custom mouse-drag code
+
Qt QDrag
+
widget-specific drag state

for the same cross-widget operation.

Cross-widget drag/drop uses the shared Qt/DMD drag infrastructure.

Viewport-local transforms continue to use DMD modal input architecture.


### RUNTIME TESTING

Drag/drop acceptance cannot be declared PASS using service-level tests only.

Tests must exercise real Qt widgets/events.

At minimum verify:

Source Widget
→ drag initiation
→ MIME payload
→ drag enter
→ drag move
→ viewport acceptance
→ world placement
→ preview
→ drop
→ provisional state or command
→ Undo

Also test:

- rejected MIME type
- incompatible workspace
- drag leave
- cancel
- source inside scrollable panel
- repeated placements
- reduced-size layouts
- docked source
- undocked source

Docking/undocking a source panel must not change drag/drop semantics.

# ADDITIONAL REPOSITORY-WIDE ENGINEERING RULES


## 34. UI SIMPLIFICATION MUST NOT REMOVE CAPABILITY

A UI simplification or redesign must not silently remove an existing
functional workflow.

Before removing, hiding, relocating or replacing a control:

1. Identify the capability it exposes.
2. Determine its new canonical location or interaction.
3. Verify the replacement is functional.
4. Test the workflow through the real UI.
5. Only then remove the old control.

Example:

Moving Preview Extrusion during a 2.5D redesign must not accidentally remove
the Preview Extrusion capability.

"Less UI" means fewer unnecessary visible controls.

It does NOT mean fewer working capabilities.


## 35. REUSE BEFORE CREATING

Before creating a new:

- service
- manager
- router
- model
- widget system
- geometry implementation
- selection system
- undo mechanism
- viewport interaction system
- material system
- drag/drop system

search the repository for an existing authoritative implementation.

Prefer:

extend
reuse
generalize

before:

duplicate
replace
parallel implementation

If a new subsystem is genuinely required, document why the existing
architecture cannot support the requirement.


## 36. ONE AUTHORITATIVE STATE

Do not create multiple competing representations of the same editor state.

Examples:

one authoritative selection state
one authoritative project model
one authoritative material/VFS model
one authoritative undo stack
one authoritative transform state
one authoritative workspace/mode state

UI widgets reflect authoritative state.

They must not become independent sources of truth unless explicitly designed
as transient/provisional state.


## 37. TRANSIENT STATE MUST BE EXPLICIT

Temporary editor state must be clearly separated from persistent project
state.

Examples:

- drag ghost
- extrusion preview
- SVG Candidate
- CSG preview
- placement preview
- hover highlight
- selection highlight

Transient state must not:

- appear in project serialization
- appear as committed Physical World
- create permanent Undo entries
- affect export
- survive Cancel

unless explicitly committed.


## 38. DEPENDENCY POLICY

Do not add a third-party Python dependency merely because it provides a
convenient implementation of a feature already supported reliably by Qt,
Python standard library, or existing DMD infrastructure.

Before adding a dependency:

1. Identify the missing capability.
2. Check Qt/PySide6.
3. Check Python standard library.
4. Check existing DMD services.
5. Evaluate maintenance and packaging impact.
6. Evaluate license compatibility.
7. Document why the dependency is justified.

New dependencies must not be introduced silently.

For desktop interaction such as cross-widget drag/drop, prefer native
Qt/PySide6 infrastructure unless a documented technical limitation requires
otherwise.


## 39. UI PERFORMANCE IS PART OF UX

Do not implement UI features that scale by eagerly constructing or processing
every available asset/object when only a subset is visible or required.

Prefer:

- lazy loading
- incremental loading
- caching
- virtualization where appropriate
- background-safe discovery where architecture permits
- invalidation rather than full rebuild

Examples:

Material Browser must not eagerly generate thousands of thumbnails.

Large Project Trees must not unnecessarily rebuild every row after a local
change.

Viewport interaction must not trigger expensive full-project recomputation
for every mouse-move event unless unavoidable.


## 40. INTERACTIVE OPERATIONS MUST REMAIN RESPONSIVE

Mouse-driven operations should provide immediate feedback.

Examples:

Move
Rotate
Scale
drag/drop
node editing
camera movement
placement ghost
material hover
extrusion preview interaction

Avoid expensive authoritative commits during every mouse move.

Where appropriate:

interaction
→ transient preview
→ final validation
→ commit

Do not sacrifice geometry correctness for responsiveness.


## 41. PRESENTATION GEOMETRY IS NOT AUTHORING GEOMETRY

Keep these concepts separate:

AUTHORED GEOMETRY
The mathematical geometry owned by the project.

DISPLAY GEOMETRY
Stroke, tint, selection outlines and visual representation.

INTERACTION GEOMETRY
Hit areas, handles and selection tolerance.

TRANSIENT GEOMETRY
Ghosts and previews.

Do not derive authoritative geometry operations from visual decoration or
hit-test expansion.

This rule applies beyond Snap and must be preserved by general UI work.


## 42. HIT TESTING DOES NOT DEFINE GEOMETRY

A larger/easier clickable region may be used to improve selection.

That interaction region must not redefine:

- vertices
- edges
- dimensions
- bounds used for authoring
- topology
- exported geometry

Selection convenience and authored geometry are separate concerns.


## 43. COORDINATE CONVERSION MUST HAVE A CLEAR OWNER

Do not perform ad-hoc coordinate conversion independently in source widgets.

Coordinate domains may include:

widget
viewport
scene
world
SVG/local
brush/local

The receiving/editor subsystem responsible for a coordinate domain owns the
conversion into that domain.

Avoid repeated conversion chains that can introduce offsets, rounding or
coordinate drift.


## 44. NO SILENT FALLBACKS THAT CHANGE USER INTENT

If an operation cannot safely perform the requested result, do not silently
replace it with a different interpretation.

Prefer:

- explain
- diagnose
- disable
- request explicit user action

over silently:

- resizing geometry
- changing semantics
- changing construction mode
- selecting another target
- modifying source vectors
- applying an unrelated fallback


## 45. PRESERVE SOURCE / PROPOSAL / PHYSICAL SEPARATION

DMD authoring layers must remain conceptually distinct.

SOURCE
SVG vectors, semantic authoring, Deck organization.

PROPOSAL / PREVIEW
Non-destructive generated or provisional result.

PHYSICAL WORLD
Committed brushes and technical entities.

A UI redesign must not collapse these layers merely to simplify
implementation.


## 46. DO NOT USE DEBUG UI AS PRODUCT UI

Temporary implementation/debug information must not become permanent user UI
without an explicit UX reason.

Examples:

- raw object IDs
- Python class names
- internal enum values
- VFS diagnostics
- resolver traces
- implementation flags
- internal coordinates not useful to the mapper

Debug information belongs in developer diagnostics/logging or Output where
appropriate.


## 47. USER-FACING TERMINOLOGY

Prefer mapper-facing language over implementation-facing language.

Labels must describe concepts users manipulate, not internal class/service
names.

Before introducing a new visible term, verify that:

- it is understandable in the current workflow
- it is consistent across workspaces
- it does not expose unnecessary implementation terminology

Do not create multiple names for the same concept.


## 48. CONSISTENT INTERACTION LANGUAGE

Equivalent operations should behave equivalently across SVG, Brush and future
3D workflows whenever their semantics allow it.

Examples:

G = Move
R = Rotate
S = Scale
Enter = Confirm
Esc = Cancel
Delete = Delete

Selection, modal feedback and transform behavior should not be reinvented per
workspace without a documented reason.


## 49. UI LEGIBILITY

Do not optimize space by making the interface difficult to read or target.

Maintain reasonable:

- control height
- spacing
- label clarity
- clickable area
- hierarchy
- contrast

Use scrolling and progressive disclosure before excessive compression.

Avoid unnecessary text paragraphs inside normal authoring panels.

Use tooltips/status hints for secondary explanations.


## 50. EMPTY / LOADING / ERROR STATES

Visual browsers and contextual panels must explicitly handle:

EMPTY
Nothing exists.

LOADING
Content is being resolved/generated.

READY
Content is available.

PARTIAL
Some content could not be resolved.

ERROR
The operation failed.

Do not present an empty white panel when the application actually means
"loading", "no selection", "no material preview", or "scan failed".


## 51. UI STATE MUST SURVIVE EXPECTED LAYOUT CHANGES

Where appropriate, preserve user workspace state such as:

- dock placement
- dock size
- collapsed/expanded sections
- last useful Free camera
- selected browser folder
- reasonable browser view preferences

Do not persist transient authoring operations or invalid temporary state.


## 52. REFACTOR ACCEPTANCE REQUIRES BEFORE/AFTER CHECK

For substantial UI refactors, explicitly verify:

BEFORE:
which workflows currently exist?

AFTER:
where and how is each workflow performed?

No capability may disappear merely because its original widget disappeared.

This check is mandatory before declaring the refactor complete.


## 53. SCREENSHOT / RUNTIME REVIEW IS A VALID FAILURE SIGNAL

Automated tests passing does not override an obvious runtime UX regression.

If packaged runtime inspection shows:

- inaccessible controls
- excessive permanent controls
- missing primary actions
- broken drag/drop
- incorrect docking
- unusable overflow
- blank asset previews
- duplicated controls
- misleading states

the task is not complete even if the automated suite is green.


## 54. AGENTS.md IS POLICY, NOT FEATURE SCOPE

AGENTS.md defines how DMD is engineered and how its interaction architecture
must behave.

It must not become a substitute for:

- roadmap
- milestone specifications
- feature design documents
- test plans

Do not implement a future feature merely because AGENTS.md describes how such
a feature should behave if/when it exists.


## 55. WHEN RULES CONFLICT

Priority:

1. correctness and source/project safety
2. explicit current task requirements
3. AGENTS.md repository architecture
4. active milestone specification
5. existing local implementation patterns

However, if an explicit task appears to contradict a repository safety or
architectural invariant, report the conflict instead of silently choosing an
interpretation.

Never silently bypass project safety to satisfy a UI request.

# SEMANTIC IDENTITY AND PROJECT TREE RULES


## 56. USER-FACING PHYSICAL WORLD TERMINOLOGY

The internal architecture may continue to use concepts such as:

PhysicalWorld
physical_world
physical ownership
physical provenance

where technically appropriate.

However, the canonical user-facing Project Tree label for committed brush
geometry is:

Brushes

Prefer mapper-facing terminology over engine/internal architecture terms.

Canonical high-level Project Tree:

Sources
Decks
Brushes
Technical

Do not rename internal architecture merely to satisfy a presentation-label
change unless technically justified.


## 57. SEMANTIC IDENTITY MUST SURVIVE THE AUTHORING PIPELINE

Semantic assignment must remain visible and understandable after geometry
generation.

Canonical conceptual flow:

SVG Source
→ Semantic Assignment
→ Deck
→ 2.5D Preview
→ Generate
→ Brushes

Generation must not erase the semantic identity of the source object.

Example:

Room
→ generated Room brush group

Corridor
→ generated Corridor brush group

Solid
→ generated Solid brush group

Negative
→ generated Negative brush group

Vertical Connector
→ generated Vertical Connector brush group where supported

Do not reduce generated semantic objects to generic names such as:

DMD Reference Physical
DMD Reference Copy Physical
Generated Object
Physical Object

when semantic identity is available.


## 58. DISPLAY NAME, SEMANTIC, PROVENANCE AND CONSTRUCTION ARE DISTINCT

Do not conflate:

DISPLAY NAME
Human-readable identity of the authored object.

SEMANTIC
Reference
Room
Corridor
Solid
Void
Negative
Vertical Connector
etc.

PROVENANCE
Generated Semantic
Manual
CSG Derived
Extruded Face
Technical
etc.

CONSTRUCTION
Solid
Hollow
etc.

PHYSICAL STRUCTURE
Number and role of resulting brushes.

These are independent properties.

Example:

Display Name:
Security Room

Semantic:
ROOM

Provenance:
GENERATED_SEMANTIC

Construction:
HOLLOW

Physical Structure:
6 brushes

Do not generate the primary object name from provenance strings such as
"Physical".


## 59. SEMANTIC ASSIGNMENT UPDATES DEFAULT DISPLAY IDENTITY

When an unnamed/default-named SVG object changes semantic class, its default
display identity should reflect the assigned semantic.

Example:

Reference 1
→ assign ROOM
→ Room 1

Reference 2
→ assign CORRIDOR
→ Corridor 1

Reference 3
→ assign SOLID
→ Solid 1

Do not leave generic "DMD Reference" naming after the user has explicitly
assigned another semantic class.

This applies whether semantic assignment originates from:

- semantic palette
- authoritative semantic color
- Inspector
- another supported semantic assignment workflow

All routes must converge on the same authoritative semantic state.


## 60. EXPLICIT USER NAMES HAVE PRIORITY

Semantic changes must not destroy intentional user naming.

Example:

Display Name:
Security

Semantic changes:

REFERENCE → ROOM

Result:

Security

not:

Room 1

Where displaying semantic type is useful, present it separately or as
secondary metadata:

Security · Room

Do not overwrite explicit user-authored names merely because semantic class
changes.


## 61. DEFAULT NAMES MUST BE CLEAN AND STABLE

Avoid persistent generated names such as:

DMD Reference Copy
DMD Reference Copy Copy
DMD Reference Physical
Object_00037

for normal user-facing authoring.

Unnamed objects should receive concise semantic-aware identities.

Examples:

Reference 1
Reference 2

Room 1
Room 2

Corridor 1
Corridor 2

Solid 1
Solid 2

Void 1
Negative 1
Vertical Connector 1

Duplication must produce a clean unique identity.

Example:

Room 1
→ Duplicate
→ Room 2

Do not create:

Room 1 Copy Copy


## 62. PROJECT TREE MUST COMMUNICATE SEMANTICS WITHOUT REQUIRING INFERENCE

A user should be able to inspect the Project Tree and understand what the
authored/generated objects represent without relying only on:

- colors
- parent folder
- internal IDs
- provenance strings

Semantic identity must be directly visible where useful.

Example:

Deck 1
└── Architecture
    ├── Rooms
    │   ├── Security · Room
    │   └── Storage · Room
    ├── Corridors
    │   └── Main Hall · Corridor
    └── Solids
        └── Pillar · Solid

Generated Brush representation:

Brushes
├── Security · Room (6 Brushes)
├── Storage · Room (6 Brushes)
├── Main Hall · Corridor (8 Brushes)
└── Pillar · Solid (1 Brush)


## 63. GENERATED BRUSH GROUPS RETAIN SEMANTIC OWNERSHIP

Brushes generated from one semantic source remain grouped under that
semantic owner's identity.

Example:

Security · Room
├── Floor
├── Ceiling
├── Wall 1
├── Wall 2
├── Wall 3
└── Wall 4

Do not flatten generated semantic construction into unrelated generic
brushes unless the user explicitly performs an operation that breaks that
ownership relationship.

Individual component editing remains possible through the appropriate Brush
component-editing workflow.


## 64. MANUAL BRUSHES MUST NOT BE FALSELY SEMANTICIZED

Manual Physical / manually authored Brush geometry must not automatically
become:

Room
Corridor
Solid
etc.

unless the user explicitly assigns or establishes such semantic ownership
through a supported workflow.

Manual brush provenance remains independent.

Example:

Brushes
└── Manual
    ├── Brush 1
    └── Brush 2

Do not infer ROOM merely because a manual brush happens to exist inside a
Room-shaped region.


## 65. VOID SEMANTICS MUST REMAIN REPRESENTABLE WITHOUT FAKE BRUSH OWNERSHIP

VOID is subtractive semantic source geometry and does not normally create
its own positive physical brushes.

The Project Tree must not invent a positive Void brush merely to make the
tree symmetrical.

Preserve the semantic source identity under Sources/Decks and represent its
effect/provenance appropriately where needed.

UI structure must reflect actual geometry semantics, not force every
semantic class into identical physical representation.


## 66. TREE LABELS ARE PRESENTATION, NOT STORAGE KEYS

Human-readable Project Tree labels must not become authoritative persistence
identifiers.

Renaming:

Room 1
→ Security Room

must not break:

- semantic ownership
- source linkage
- generated brush linkage
- Undo
- regeneration
- persistence
- export

Use stable internal IDs for authoritative relationships.

Display names are presentation/user-authored metadata.


## 67. SOURCE ↔ BRUSH TRACEABILITY

Where geometry was generated from semantic source geometry, DMD must retain
traceability between:

Source Object
↔
Semantic Owner
↔
Generated Brush Group

Selecting or inspecting generated geometry should allow DMD to identify its
semantic/source ownership where that relationship still exists.

Do not rely on parsing display strings to recover this relationship.


## 68. PROJECT TREE REFACTOR MUST NOT CHANGE GEOMETRY

Changing:

Physical World
→ Brushes

or improving semantic display names is primarily a UI/presentation change.

Do not silently alter:

- geometry
- extrusion
- semantic resolver behavior
- Brush Safety
- MAP export
- source coordinates

unless a separate verified bug requires such a change.

# MATERIAL ASSIGNMENT / SURFACE MAPPING / GENERIC DRAG-DROP PROPERTY RULES


## 69. DRAG AND DROP MAY ASSIGN PROPERTIES, NOT ONLY CREATE OBJECTS

DMD drag/drop infrastructure is not limited to asset placement.

A supported drag source may represent a property assignment.

Canonical pattern:

Property / Asset Source
→ typed DMD MIME payload
→ compatible viewport target
→ target hit-test
→ transient hover preview
→ Drop
→ authoritative assignment command
→ Undo
→ Project / Viewport refresh

Examples:

Semantic color
→ SVG vector

Material
→ Brush or Brush Face

Future supported property assets may reuse the same architecture.

Do not implement each property drag/drop system independently.


## 70. DROP TARGET SEMANTICS ARE TYPE-SPECIFIC

The shared Drop Router must resolve both:

PAYLOAD TYPE
and
TARGET TYPE.

Examples:

semantic payload
+ SVG vector
→ semantic assignment

material payload
+ Brush Face
→ assign material to face

material payload
+ Brush
→ assign material according to current brush-target policy

SVG Candidate payload
+ Brush viewport
→ placement workflow

Unsupported combinations must reject the drop clearly.

Do not silently reinterpret an incompatible drop.


## 71. PROPERTY DRAG/DROP MUST PROVIDE HOVER FEEDBACK

Before Drop, the viewport should visually indicate the exact target that will
receive the property.

For material assignment:

single-face target
→ highlight that face

whole-brush target
→ highlight the brush or all affected faces as appropriate

The preview must make the assignment scope obvious before commit.

Hover feedback is transient and must not mutate the project.


## 72. MATERIAL ASSIGNMENT IS FACE-AWARE

In idTech4/Doom-style brush editing, material ownership is fundamentally
surface-oriented.

DMD must support applying a material to:

- one selected Brush Face
- multiple selected compatible Brush Faces
- a whole Brush
- multiple selected Brushes where supported

Whole-brush assignment means applying the material to the brush faces
according to the explicit current selection scope.

Do not reduce material assignment to a single brush-level string if
individual faces require distinct materials.


## 73. MATERIAL DRAG/DROP DEFAULT SCOPE

Material drag/drop into the viewport should use the most specific meaningful
target.

Preferred interaction:

hover a visible face
→ target that face

If the user explicitly has a whole Brush / multiple Brushes selected and uses
a whole-selection assignment workflow, apply to the explicit selection.

Do not unexpectedly replace materials on every face of a Brush when the user
clearly dropped onto a single face.

The target scope must be visually indicated before Drop.


## 74. MATERIAL APPLICATION MUST BE UNDOABLE

Every material assignment must use the authoritative DMD command / Undo
architecture.

Drop material
→ one logical assignment command

Undo
→ exact previous material and mapping attributes restored

Redo
→ exact new material and mapping restored

Do not modify face material state directly from a Material Browser widget.


## 75. MATERIAL AND SURFACE MAPPING ARE DISTINCT

MATERIAL
answers:

"What material/shader is used?"

SURFACE MAPPING
answers:

"How is that material projected/aligned on this face?"

Do not conflate both concepts.

Changing the material should not unnecessarily destroy valid surface mapping
unless the selected operation explicitly resets mapping.

Surface mapping controls belong to the selected face/surface context, not to
the Material Browser itself.


## 76. BRUSH MATERIAL WORKFLOW

Canonical material workflow:

Browse/Search Material
→ visually identify
→ select or drag material
→ target Brush Face / Brush
→ apply
→ inspect result in viewport
→ adjust Surface Mapping if needed

The viewport result is primary feedback.

The user should not need to understand raw Doom 3 texture matrix syntax for
normal editing.


## 77. SURFACE MAPPING UI LOCATION

Surface mapping is a Brush Face property workflow.

It belongs in Brush context, preferably through:

Inspector / Surface
or
a contextual Brush subpanel

rather than permanently occupying the default Brush tool UI.

If the mapping controls become complex, use a dedicated collapsible
subsection or contextual subpanel such as:

Surface
Material
Mapping

or equivalent DMD terminology.

Do not add another top-level workspace tab merely because surface mapping has
many controls.


## 78. SURFACE MAPPING MINIMUM CAPABILITIES

DMD surface mapping should provide high-fidelity controls comparable in
practical capability to mature brush editors.

At minimum support, where valid for Doom 3/idTech4 brush faces:

- horizontal / U offset
- vertical / V offset
- horizontal / U scale
- vertical / V scale
- rotation
- reset/default mapping
- fit
- horizontal/vertical alignment or justification
- horizontal flip
- vertical flip

Where technically appropriate also support:

- natural/default face mapping
- preserve aspect ratio during fit
- texture/material lock during geometry transforms
- copy/paste or transfer of surface mapping attributes

Do not expose features that the current Doom 3 MAP/material representation
cannot faithfully serialize.


## 79. DOOM 3 / IDTECH4 FIDELITY IS AUTHORITATIVE

Surface mapping must be implemented according to the actual Doom 3/idTech4
MAP face/material representation.

Do not imitate another editor's UI while storing an incompatible or lossy
approximation.

Reference editors such as DoomEdit/DarkRadiant and TrenchBroom are interaction
references.

Doom 3 MAP semantics and DMD's official exporter are authoritative for data
representation.


## 80. MATERIAL MAPPING MUST ROUND-TRIP

A face material assignment and mapping configuration must survive:

edit
→ save project
→ reopen project
→ export MAP
→ re-import/read where supported

without silent loss of:

- material path
- offset / translation
- scale
- rotation
- projection/mapping state supported by DMD

Do not claim Surface Mapping complete if the UI works but persistence/export
drops the attributes.


## 81. MATERIAL PREVIEW AND APPLIED MATERIAL MUST MATCH

The Material Browser preview, selected material identity and material written
to the Brush Face must resolve to the same authoritative VFS material.

Do not allow:

thumbnail A
→ label B
→ exported material C

VFS precedence and material declaration resolution remain authoritative.


## 82. MATERIAL BROWSER DOES NOT OWN SURFACE TRANSFORMS

The Material Browser is for:

- browse
- search
- preview
- choose
- initiate drag/drop

Surface mapping controls belong to the selected Brush Face / Surface context.

Do not fill Materials with:

Shift U
Shift V
Scale U
Scale V
Rotation
Fit
etc.

This preserves the distinction:

Assets
vs
Properties.


## 83. CONTEXTUAL SURFACE PANEL

When one or more Brush Faces are selected, DMD may expose a contextual
Surface section.

Example:

Surface
  Material       textures/base/metal/...
  Mapping
      Offset U
      Offset V
      Scale U
      Scale V
      Rotation

  [Align ▼]
  [Fit ▼]
  [Flip ▼]

  ▶ Advanced

The exact visual design may evolve, but the default interface must remain
compact.

Avoid presenting every surface operation as an equally weighted permanent
button.


## 84. COMPLEX SURFACE OPERATIONS USE SUBMENUS / POPOVERS / COLLAPSIBLES

If Surface Mapping contains too many operations, group them logically.

Recommended groups:

Transform
- Offset U/V
- Scale U/V
- Rotation

Align
- Left
- Right
- Top
- Bottom
- Center where valid
- Align to face edge

Fit
- Fit U
- Fit V
- Fit Both
- Preserve Aspect where valid

Orientation
- Flip U
- Flip V
- Rotate 90°
- Reset

Advanced
- projection-specific controls
- texture lock
- mapping transfer/copy where supported

Do not create a vertical wall of permanent buttons.


## 85. DIRECT SURFACE MANIPULATION IS PREFERRED WHERE PRACTICAL

Numeric mapping controls are required for precision, but should not be the
only interaction model.

Where practical, DMD should support direct visual adjustment of surface
mapping with immediate viewport feedback.

Potential interaction:

selected face
→ Surface Mapping mode
→ manipulate material alignment/scale/rotation visually
→ live preview
→ confirm
→ one Undo command

Do not implement direct manipulation until the underlying mapping model is
authoritative and round-trip safe.


## 86. MULTI-FACE MATERIAL EDITING

When multiple faces are selected:

- shared values may display normally
- differing values should display a mixed/indeterminate state
- relative adjustment operations may apply consistently to all selected faces
- entering an explicit absolute value may set that attribute consistently,
  where appropriate

Do not display a misleading single value when selected faces differ.


## 87. TEXTURE / MATERIAL LOCK

If DMD supports texture/material lock during Brush transforms, the behavior
must be explicit.

When enabled:
surface alignment remains visually attached to the intended face during
supported Brush transforms.

When disabled:
mapping follows the normal world/face projection behavior.

Do not silently switch lock policy during transforms.


## 88. MATERIAL TRANSFER / EYEDROPPER WORKFLOW

DMD should allow future or current workflows to transfer a material from an
existing surface to another surface without returning to the Material Browser.

A transfer operation may support:

- material only
- material + mapping attributes

These must be explicit distinct operations.

Do not overwrite mapping attributes when the user requested material-only
transfer.


## 89. PROPERTY-ASSET DRAG/DROP MUST BE GENERALIZABLE

The semantic-color and material assignment workflows should use the same
general architecture where their interaction pattern is equivalent:

Source Property
→ typed payload
→ target resolver
→ hover preview
→ assignment command
→ Undo

Feature-specific logic belongs in typed handlers.

Do not create:

SemanticDragManager
MaterialDragManager
FuturePropertyDragManager

as unrelated competing systems when a shared property-drop infrastructure can
serve them safely.


## 90. PROPERTY DROP MUST NEVER DEPEND ON DISPLAY COLOR OR LABEL ALONE

Visual representations such as:

semantic palette color
material thumbnail
display label

are UI affordances.

The payload must carry or resolve a stable authoritative identifier.

Examples:

semantic enum/id
material VFS path/declaration id

Do not infer the committed value by sampling screen color, parsing displayed
text, or reading thumbnail filenames.


## 91. MATERIAL ASSIGNMENT RUNTIME ACCEPTANCE

Material assignment is not PASS until real runtime validation verifies:

- Material Browser item can be clicked/selected
- draggable material produces the correct MIME payload
- Brush viewport accepts compatible material payload
- hovered Brush Face is correctly identified
- target scope is visually highlighted
- Drop applies the intended material
- unrelated faces remain unchanged for face-only assignment
- whole-brush assignment affects the intended faces
- Undo restores previous material and mapping
- Redo restores the new assignment
- Surface Mapping controls modify the authoritative selected face(s)
- viewport updates immediately
- project save/reload preserves mapping
- MAP export contains the expected material/mapping representation
- docked and undocked Materials behave identically
- invalid drops are rejected without mutation

## 92. ASSIGNMENT AND DRAG/DROP ARE EQUIVALENT INPUT METHODS

When a property or asset can reasonably be applied to an existing target,
DMD should support two equivalent interaction paths where useful:

1. Explicit Assignment
2. Drag and Drop

Both interaction methods must converge on the same authoritative operation.

Canonical architecture:

Property / Asset Source
        ↓
   ┌───────────────┐
   │               │
Assign          Drag/Drop
   │               │
   └──────┬────────┘
          ↓
    Target Resolver
          ↓
 Assignment Command
          ↓
      Undo Stack
          ↓
        Project
          ↓
 Viewport / Inspector / Tree refresh

Do not implement Assignment and Drag/Drop as separate mutation systems.


## 93. ASSIGNMENT OPERATES ON EXPLICIT SELECTION

Assignment is the non-spatial counterpart to drag/drop.

Typical workflow:

select target object(s)
→ choose property/asset
→ Assign

Examples:

select SVG vector
→ choose ROOM
→ Assign

select Brush Face
→ choose Material
→ Assign

select multiple compatible faces
→ choose Material
→ Assign

The Assignment action must clearly communicate the current target scope.


## 94. DRAG/DROP OPERATES ON SPATIAL TARGETING

Drag/drop is the spatial counterpart to Assignment.

Typical workflow:

drag property/asset
→ hover compatible target
→ target highlight
→ drop
→ assign

Drag/drop is preferred when spatial targeting improves clarity.

Assignment is preferred when selection already defines the intended target.


## 95. SAME COMMAND, SAME RESULT

Given the same:

- source property/asset
- target
- assignment scope

Assignment and Drag/Drop must produce the same authoritative result.

Example:

ROOM + Vector A

Assign:
Vector A → ROOM

Drag/drop:
ROOM → Vector A

Result must be equivalent.

The same applies to:

Material + Brush Face
Semantic + SVG Object
and future supported property assignments.


## 96. ASSIGNMENT SCOPE MUST BE EXPLICIT

An Assignment action must never guess an unexpectedly broad scope.

Possible scopes may include:

- current object
- current face
- selected faces
- selected objects
- current group

The UI must make the active assignment scope clear.

Do not silently apply a property to an entire group when only a component is
selected.


## 97. PROPERTY SOURCES MAY SUPPORT BOTH CLICK AND DRAG

A property/asset UI element may support:

Click
→ select property as current choice

Double-click or Assign action
→ apply to current compatible selection where appropriate

Drag
→ spatially assign to compatible target

The exact interaction may vary by asset type, but all routes must use the
same authoritative assignment service/command.


## 98. ASSIGNMENT MUST BE CONTEXTUAL

Do not show an enabled Assign action when there is no compatible target.

Examples:

Material selected
+ no Brush Face/Brush selection
→ Assign disabled with explanation

ROOM semantic selected
+ Brush selected
→ reject unless that workflow explicitly supports semantic assignment

Context determines compatibility.


## 99. GENERIC PROPERTY ASSIGNMENT ARCHITECTURE

Where safe, DMD should generalize property assignment through shared
infrastructure.

Conceptually:

AssignmentSource
TargetResolver
CompatibilityValidator
AssignmentCommand

Feature-specific rules remain typed.

Examples:

SemanticAssignmentHandler
MaterialAssignmentHandler

These may share infrastructure without sharing semantic behavior.

Do not create completely unrelated assignment architectures for every
property type.


## 100. ASSIGNMENT UI MUST NOT BECOME BUTTON SPAM

Supporting Assignment does not mean adding a permanent "Assign" button next
to every property.

Prefer contextual interaction.

Examples:

Semantic Palette:
select semantic
→ Assign to current selection

Materials:
select material
→ Assign to selected surface(s)

Inspector:
property picker may directly update compatible selected objects

Context menu:
Assign selected property where useful

Drag/drop remains an alternative spatial workflow.

Use one clear canonical assignment action per context where possible.


## 101. ASSIGNMENT AND DRAG/DROP MUST SHARE UNDO SEMANTICS

For equivalent operations:

Assign
and
Drag/Drop

must produce equivalent Undo/Redo behavior.

One logical assignment:
→ one Undo command

Undo must restore the exact previous property state.


## 102. PROPERTY PREVIEW BEFORE COMMIT

Where assignment has visible spatial consequences, DMD may show a transient
preview before commit.

Examples:

hover material over Brush Face
→ temporary material preview

hover semantic color over SVG vector
→ temporary semantic tint/outline preview where useful

Preview must not mutate persistent state.

Assignment through explicit selection may commit immediately when the target
and effect are already unambiguous.


## 103. PROPERTY ASSIGNMENT MUST UPDATE ALL RELEVANT UI

After successful assignment, update:

- viewport
- Inspector
- Project Tree where identity changes
- relevant property browser state
- diagnostics if required

Example:

Reference 1
→ assign ROOM
→ semantic becomes ROOM
→ viewport semantic color updates
→ Project Tree becomes Room 1 if default-named
→ Inspector shows ROOM
→ generated ownership later remains Room

Do not update only the visual color while leaving authoritative semantics or
tree identity stale.

======================================================================
INTERACTION TRANSACTIONS ARE NOT UNDO MERGE KEYS
======================================================================

Do not treat every repeated editor operation as one continuous Undo action.

Undo/Redo records committed user actions.

It must NOT define the lifetime or identity of an interaction gesture.


USER GESTURE = ONE TRANSACTION

Each independent user gesture must receive a unique transaction/gesture
identity.

Examples:

mouse press
→ drag
→ mouse release

is ONE transaction.

A later:

mouse press
→ drag
→ mouse release

is a DIFFERENT transaction, even if:

- the same object is selected;
- the same tool is active;
- the same operation type is used;
- the same viewport is used.


INVALID

Using a constant identifier such as:

gesture_id = "viewport-object-drag"

for every drag operation.

This allows Qt command merging or application-level coalescing to incorrectly
combine unrelated gestures.


VALID

Each gesture creates a fresh identity, conceptually:

viewport-object-drag:<unique-id>

or an equivalent per-interaction transaction token.

The identity is created at interaction BEGIN and remains stable only until
that interaction is committed or cancelled.


GESTURE LIFECYCLE

Preferred model:

IDLE
→ BEGIN
→ ACTIVE
→ COMMIT / CANCEL
→ IDLE

At BEGIN:

- capture authoritative starting geometry/state;
- allocate unique gesture/transaction identity.

During ACTIVE:

- update preview from that captured start state;
- do not mutate the Undo history as separate committed actions.

At COMMIT:

- create one undoable command for that gesture;
- final committed state must equal final preview.

At CANCEL:

- discard provisional changes;
- do not create Undo history.


UNDO COMMAND MERGING

Command merging is allowed only when the product behavior explicitly requires
multiple updates to represent ONE user action.

Examples that may legitimately merge:

- continuous updates produced during one active drag;
- continuous numeric edits before an explicit commit;
- internal preview updates belonging to the same gesture.

Command merging must NOT cross a gesture boundary.


NEVER MERGE ACROSS RELEASE

Mouse release / explicit Accept terminates the interaction transaction.

The next mouse press / operation starts a new transaction.

Therefore:

Drag 1
→ one Undo entry

Drag 2
→ second Undo entry

Undo once
→ revert Drag 2 only

Undo twice
→ revert Drag 1


START STATE OWNERSHIP

Every gesture must capture its own authoritative start state.

Do not reuse:

- geometry from the previous gesture;
- previous command's before-state;
- stale modal state;
- stale drag origin;
- previous gesture id.

Preview must always derive from:

current_gesture.start_state
+
current_gesture.applied_transform


PREVIEW MUST NOT DEPEND ON UNDO HISTORY

The viewport preview is transient interaction state.

It must not be reconstructed from QUndoStack state during the active gesture.

Undo history consumes the final result after the gesture commits.

Correct ownership:

gesture start state
→ transient preview
→ commit command
→ Undo stack

Not:

Undo stack
→ derive current drag preview


APPLIES EDITOR-WIDE

This rule applies to all interactive editing operations, including:

- SVG Move;
- Brush Move;
- Node Move;
- Resize;
- Rotate;
- Scale;
- Draw Shape;
- Draw Brush;
- Draw Polyline node placement;
- Extrude;
- Face Move;
- Clip/Split handles;
- technical entity placement;
- future 3D gizmo transforms.


COMMAND TYPE != COMMAND IDENTITY

Two commands may share the same operation type:

MoveCommand
MoveCommand

while still representing different transactions.

Do not use operation name alone as a merge identity.


QT QUNDOCOMMAND SAFETY

When implementing QUndoCommand.mergeWith(), id(), or equivalent command
coalescing:

- verify transaction identity explicitly;
- merge only commands from the SAME active gesture;
- reject merge when transaction ids differ.

Conceptually:

merge allowed if:

same command type
AND
same target identity
AND
same transaction id
AND
same active gesture

Otherwise:

return false / do not merge.


RUNTIME ACCEPTANCE

Move the same object three times:

Drag A
Drag B
Drag C

Expected Undo history:

Move A
Move B
Move C

Undo:
→ revert C only.

Undo:
→ revert B only.

Undo:
→ revert A only.

Redo three times:
→ reproduce A, then B, then C exactly.


REGRESSION TEST FOR PREVIEW/COMMIT

For consecutive drags:

1. capture geometry before drag;
2. drag;
3. capture final preview;
4. release;
5. compare committed geometry;
6. repeat immediately.

For every gesture:

preview_at_release == committed_geometry

and:

gesture N must never recompute from gesture N-1 start geometry.


HARD RULE

Undo/Redo is history.

Gesture/transaction state is interaction.

Do not use Undo infrastructure as a substitute for interaction state.