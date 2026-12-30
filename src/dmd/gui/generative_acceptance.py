"""Bounded M17 acceptance diagnostic, usable from source and the frozen EXE."""
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
import json
import re
import sys
import traceback

from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest

from dmd.gui.runtime import is_frozen


def run_m17_smoke(window, args):
    from dmd.core.deck import Deck
    from dmd.project.model import DMDProject, SemanticObject
    from dmd.project.generation_regeneration import regeneration_set
    from dmd.project.physical_editing import PlaneSolidService
    from dmd.exporters.doom3_map_exporter import Doom3MapExporter
    from dmd.persistence import serialize_project

    output = Path(args.smoke_output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    artifacts = output.parent / output.stem
    artifacts.mkdir(exist_ok=True)
    result = {"frozen": is_frozen(), "executable": sys.executable, "phase": "reload" if args.project else "initial", "checks": {}}
    def check(name, condition):
        result["checks"][name] = "PASS" if condition else "FAIL"
        if not condition:
            raise AssertionError(name)
    def snapshot():
        value = json.loads(json.dumps(asdict(window.document.project.physical_world)))
        # Persistence canonicalizes object order by stable ID. Compare content,
        # membership and identities, not incidental insertion order.
        value["objects"].sort(key=lambda item: item["id"])
        return value
    def paint(name):
        QApplication.processEvents(); QTest.qWait(100)
        view = window.workspace.views["3D"]
        check("opengl", view.isValid() and not view.grabFramebuffer().isNull())
        window.grab().save(str(artifacts / (name + ".png")))
    def dialog(regenerate=False):
        # Trigger the real Build menu action, not a separate generator path.
        menu = next(a.menu() for a in window.menuBar().actions() if a.text() == "Build")
        prefix = "Regenerate Selected Box Array" if regenerate else "Box Array"
        next(a for a in menu.actions() if a.text().startswith(prefix)).trigger()
        return window.box_array_dialog
    try:
        window.resize(1280, 900); window.show()
        if args.project:
            p = window.open_project(args.project)
            expected = json.loads(Path(args.project).with_suffix('.expected.json').read_text())
            check("cross_process_persistence", snapshot() == expected)
        else:
            p = DMDProject.new("M17 acceptance", project_id="project:m17-acceptance")
            p.add_deck(Deck("deck:d", "Deck", 0, 0))
            p.semantic_world.objects.append(SemanticObject("room:r", "Room", "ROOM", "deck:d",
                footprint=((0, 0), (512, 0), (512, 512), (0, 512)), height=128,
                thickness=8, construction="HOLLOW", properties={"geometry_closed": True}))
            window.document.replace_project(p)
            window.selection.select("room:r")
            d = dialog(); before = snapshot(); d.preview_button.click()
            check("preset_preview_transient", d.accept_button.isEnabled() and snapshot() == before)
            paint("preset-preview"); d.grab().save(str(artifacts / "preset.png"))
            preview_saved = artifacts / 'preview.dmd'
            window.save_as(str(preview_saved))
            from dmd.persistence import DmdProjectStore
            check("preview_not_saved", not DmdProjectStore().open(preview_saved).physical_world.objects)
            d.accept_button.click(); installed = snapshot()
            check("preset_accept", len(p.physical_world.objects) == 1 and len(p.physical_world.objects[0].brushes) == 4)
            window.document.undo_stack.undo(); check("generate_undo", snapshot() == before)
            window.document.undo_stack.redo(); check("generate_redo_exact", snapshot() == installed)
            # A second set of the same owner is kept throughout regeneration.
            window.selection.select("room:r"); d = dialog(); d.mode.setCurrentText("Advanced")
            for key, value in {"offset_x": 256, "width": 32, "depth": 16, "height": 32,
                               "spacing_x": 32, "spacing_y": 32, "rows": 1, "columns": 2, "orientation": 90}.items():
                field = d.fields[key]
                if key == 'orientation': field.setCurrentIndex(field.findData(value))
                else: field.setValue(value)
            d.seed.setText("91"); d.preview_button.click()
            first = window.generation.session.lifecycle.active.result
            d.preview_button.click()
            check("advanced_determinism", first == window.generation.session.lifecycle.active.result and d.accept_button.isEnabled())
            d.grab().save(str(artifacts / "advanced.png"))
            d.fields['width'].setValue(17); d.preview_button.click()
            check("invalid_grid_blocks_accept", not d.accept_button.isEnabled())
            d.fields['width'].setValue(32); d.preview_button.click(); d.accept_button.click()
            check("second_set", len(p.physical_world.objects) == 2)

        original = deepcopy(p.physical_world.objects[0]); other = deepcopy(p.physical_world.objects[1])
        window.selection.select(original.id); d = dialog(True)
        check("recover_parameters", d.parameters() == original.properties['generation']['parameters'])
        d.fields['rows'].setValue(1); d.fields['columns'].setValue(3)
        before = snapshot(); d.preview_button.click()
        check("regeneration_preview_keeps_original", d.accept_button.isEnabled() and snapshot() == before)
        paint("regenerate-preview")
        d.accept_button.click(); after = snapshot()
        check("exact_replacement", len(p.physical_world.objects) == 2 and original.id not in {o.id for o in p.physical_world.objects} and other in p.physical_world.objects)
        window.document.undo_stack.undo(); check("regenerate_undo", snapshot() == before)
        window.document.undo_stack.redo(); check("regenerate_redo", snapshot() == after)

        # One automated export, checked against all accepted native plane equations.
        accepted = [o for o in p.physical_world.objects if o.id != other.id][0]
        from dmd.project.physical_editing import PhysicalEditingService
        window.workspace_actions['BRUSH'].trigger()
        window.selection.select(PhysicalEditingService().brush_ids(accepted)[0])
        d = dialog(); d.mode.setCurrentText('Advanced')
        check('physical_selection_source', d.preview_button.isEnabled() and 'Source:' in d.target.text())
        check('generator_opens_3d', window.ready_status.text().startswith('3D |'))
        d.fields['offset_y'].setValue(256); d.preview_button.click()
        check('export_preview_active', d.accept_button.isEnabled())
        path = Doom3MapExporter().export_project(p.as_map_project(), artifacts / 'accepted.map', include_player_start=False, include_light=False)
        text = path.read_text()
        actual = [tuple(float(v) for v in match) for match in re.findall(r'\(\s*([-+\d.eE]+)\s+([-+\d.eE]+)\s+([-+\d.eE]+)\s+([-+\d.eE]+)\s*\)\s*\(', text)]
        expected_planes = [(plane.a, plane.b, plane.c, plane.d) for o in p.physical_world.objects for brush in o.brushes for plane in brush.planes]
        check('map_exact_accepted_geometry', sorted(actual) == sorted(expected_planes) and text.count('brushDef3') == sum(len(o.brushes) for o in p.physical_world.objects))
        check('map_material', text.count('"textures/common/caulk"') == len(expected_planes))
        check('convex_geometry', all(PlaneSolidService().analyze(b).status.value == 'SAFE' for o in p.physical_world.objects for b in o.brushes))
        d.cancel_button.click(); check('cancel_no_mutation', snapshot() == after and window.generation.session.preview_frame is None)
        # A rejected operation must preserve a genuine redo branch.
        window.document.undo_stack.undo(); redo_before = snapshot()
        window.selection.select('room:r'); d = dialog(); d.fields['columns'].setValue(16); d.preview_button.click()
        check('rejected_preserves_redo', not d.accept_button.isEnabled() and window.document.undo_stack.canRedo() and snapshot() == redo_before)
        d.reject(); window.document.undo_stack.redo()
        saved = artifacts / 'accepted.dmd'; window.save_as(str(saved))
        saved.with_suffix('.expected.json').write_text(json.dumps(snapshot(), sort_keys=True))
        check('receipt_integrity', bool(regeneration_set(p, (accepted.id,))))
        result['saved_project'] = str(saved)
        window.workspace.views["3D"].frame_project()
        paint('accepted')
        check('accepted_rendered', bool(window.workspace.views["3D"]._geometry_hits))
        if not args.project:
            base = deepcopy(window.document.project)
            for event in ('parameters', 'grid', 'document'):
                window.document.replace_project(deepcopy(base))
                window.selection.select('room:r'); d = dialog(); d.mode.setCurrentText('Advanced')
                d.fields['offset_y'].setValue(256); d.preview_button.click()
                check('preview_before_' + event, d.accept_button.isEnabled())
                before = snapshot()
                if event == 'parameters': d.fields['width'].setValue(32)
                elif event == 'grid': window.grid.set_value(8)
                else:
                    window.document.project.semantic_world.objects[0].height += 16
                    window.document.notify_content_changed()
                check('invalidate_' + event, window.generation.session.preview_frame is None and
                      not d.accept_button.isEnabled() and snapshot() == before)
                d.reject(); window.grid.set_value(16)
            for conflict in ('incomplete', 'manual', 'missing_source', 'reassigned_source', 'version', 'legacy'):
                window.document.replace_project(deepcopy(base))
                obj = window.document.project.physical_world.objects[0]
                if conflict == 'incomplete': obj.properties['generation']['set_physical_ids'].append('physical:missing')
                elif conflict == 'manual': obj.properties['physical_manual_divergence'] = True
                elif conflict == 'missing_source':
                    # Missing generative reference in an otherwise loadable project;
                    # do not deliberately break the viewport's physical ownership graph.
                    from dmd.project.generation_regeneration import installed_fingerprint
                    obj.properties['generation']['sources'][0]['semantic_id'] = 'source:missing'
                    obj.properties['generation']['installed_fingerprint'] = installed_fingerprint(obj)
                elif conflict == 'reassigned_source': window.document.project.semantic_world.objects[0].source_object_id = 'other-source'
                elif conflict == 'legacy': obj.properties['generation'].pop('installed_fingerprint')
                else:
                    from dmd.project.generation_regeneration import installed_fingerprint
                    obj.properties['generation']['generator_version'] = '99.0.0'
                    obj.properties['generation']['installed_fingerprint'] = installed_fingerprint(obj)
                window.selection.select(obj.id); before = snapshot(); d = dialog(True)
                if d.preview_button.isEnabled(): d.preview_button.click()
                check('reject_' + conflict, not d.accept_button.isEnabled() and snapshot() == before
                      and window.document.undo_stack.count() == 0)
                d.reject()
            window.document.replace_project(base)
            # Real generated enclosure, not an isolated semantic source.
            interior_project = DMDProject.new('Interior acceptance')
            interior_project.add_deck(Deck('deck:interior', 'Interior', 0, 0))
            interior_project.semantic_world.objects.append(SemanticObject('room:interior', 'Interior Room', 'ROOM', 'deck:interior',
                footprint=((0, 0), (512, 0), (512, 512), (0, 512)), height=128,
                thickness=8, construction='HOLLOW', properties={'geometry_closed': True}))
            from dmd.project import PhysicalCommitService, CommitScope
            service = PhysicalCommitService()
            service.commit(interior_project, service.propose(interior_project, ('room:interior',), CommitScope.SELECTED))
            window.document.replace_project(interior_project)
            window.selection.select(interior_project.physical_world.objects[0].id)
            d = dialog(); before = snapshot(); d.preview_button.click()
            check('built_interior_fitted', d.accept_button.isEnabled() and 'usable interior' in d.target.text())
            check('built_interior_transient', snapshot() == before)
            paint('built-interior'); d.grab().save(str(artifacts / 'interior-dialog.png'))
            d.accept_button.click(); check('built_interior_commit', window.document.undo_stack.count() == 1)
            window.document.undo_stack.undo(); check('built_interior_undo', snapshot() == before)
            connected = DMDProject.new('Connected interior acceptance')
            connected.add_deck(Deck('deck:connected', 'Connected', 0, 0))
            for sid, kind, points in (
                ('room:left', 'ROOM', ((0,0),(512,0),(512,512),(0,512))),
                ('corridor:middle', 'CORRIDOR', ((512,192),(768,192),(768,320),(512,320))),
                ('room:right', 'ROOM', ((768,0),(1280,0),(1280,512),(768,512)))):
                connected.semantic_world.objects.append(SemanticObject(sid, sid, kind, 'deck:connected',
                    footprint=points, height=128, thickness=8, construction='HOLLOW', properties={'geometry_closed':True}))
            service.commit(connected, service.propose(connected, scope=CommitScope.READY_OBJECTS))
            check('connected_real_openings', len(connected.physical_world.openings) == 2)
            window.document.replace_project(connected)
            for sid in ('room:left', 'corridor:middle', 'room:right'):
                owner = next(o for o in connected.physical_world.objects if o.semantic_object_id == sid)
                window.selection.select(owner.id); d = dialog(); before = snapshot(); d.preview_button.click()
                check('connected_preview_' + sid, d.accept_button.isEnabled() and snapshot() == before)
                if sid == 'corridor:middle':
                    paint('connected-corridor'); d.grab().save(str(artifacts / 'connected-dialog.png'))
                d.accept_button.click()
                check('connected_accept_' + sid, window.document.undo_stack.index() == 1)
                window.document.undo_stack.undo()
                check('connected_undo_' + sid, snapshot() == before)
        window.document.undo_stack.setClean(); window.close()
        check('normal_close', not window.isVisible())
    except Exception:
        result['exception'] = traceback.format_exc()
        window.document.undo_stack.setClean(); window.hide()
    result['status'] = 'FAIL' if 'exception' in result else 'PASS'
    output.write_text(json.dumps(result, indent=2), encoding='utf-8')
    return 0 if result['status'] == 'PASS' else 1
