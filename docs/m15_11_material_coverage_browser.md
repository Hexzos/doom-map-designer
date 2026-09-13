# Material coverage categories

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

Materials / Textures now groups its virtual folders under Opaque, Perforated,
Translucent and Other / Unclassified. Material IDs, VFS precedence, assignment,
cached thumbnails and the separate Texture Mapping tab remain unchanged.

Classification is cached on the effective registry declaration, not inferred
from filenames, image alpha or preview appearance. Rescanning replaces entries
and refreshes classification. Category and card tooltips explain sealing risk.
No PK4 extraction, automatic material replacement or geometry modification occurs.

The browser implements common coverage rules from
[Doom 3 Material.cpp](https://github.com/id-Software/DOOM-3/blob/master/neo/renderer/Material.cpp):
explicit coverage in declaration order, interaction stages and ambient blending.
Missing stages, unsupported blends and custom/render-dependent programs remain
unclassified. This is a browsing aid, not a full shader parser or a seal validator.
Opaque coverage alone does not prove that the physical enclosure is closed.
Engine dmap remains the acceptance authority.

## Regression evidence

- `test_material_coverage_browser.py`: declaration order, alphaTest, blend factors,
  comments/descriptions, unknown cases, effective PK4 override, native Qt category
  selection and assignment preserving the authoritative material ID.
- Existing Materials mapping/dock/VFS tests retained; folder-root assertion updated
  to include the category parent.
- Installed game scan: 3715 opaque, 556 perforated, 1667 translucent, 124 other
  texture-browser entries. Counts depend on installed game/mod content.
- `textures/base_wall/a_lflift_d` is classified Perforated from its alphaTest stage.
- User-provided test0909 log after changing material confirms .proc/.cm generation
  without leak warning. This is user engine evidence, not a new dmap run by DMD.

No new automatic sealing/repair feature is introduced in this change.

## Final verification

- Full suite: 1571 passed in 381.92 seconds, zero failed.
- Persistent result: `[historical local artifact; not distributed]`.
- Windows GUI build: `dist/windows/DMD.dist/DMD.exe`; packaged smoke PASS.
- Manual visual acceptance of the new browser categories remains for the user;
  automated Qt interaction tests are not labeled manual packaged acceptance.
