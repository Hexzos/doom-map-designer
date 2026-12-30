# Original SVG walkthroughs

Import each example into a new document with the default scale. Review the names in Object Type, choose Hollow for rooms and corridors, and assign caulk to missing shell materials if you intend to check structural closure.

| File | Exercise | Expected result |
|---|---|---|
| [Basic room](svg/basic-room.svg) | Assign Room and preview extrusion | One closed rectangular shell |
| [Connected rooms](svg/connected-rooms.svg) | Confirm two Rooms and one Corridor | Two registered passages after extrusion |
| [Polygonal room](svg/polygonal-room.svg) | Select Room_Hex and Corridor_A in Connections, preview Fill gap, then accept | A diagonal termination at the hexagon and an orthogonal end at the rectangle |

Save a local .dmd copy after extrusion. In the second example, select Room_B in Build and try Edit Connection → Move room. Check both ends before accepting. The SVG files are project-authored test drawings. They contain no external images or game data.
