"""Persistence conflict policies, using the approved M17.5 project fixture."""
from dataclasses import replace
from copy import deepcopy
from pathlib import Path
import runpy
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication

from dmd.persistence import DmdProjectStore, serialize_project
from dmd.project.generation_regeneration import regeneration_set
from dmd.gui.documents.controller import DocumentController
from dmd.gui.generative_controller import GenerationController
from dmd.gui.snapping.service import GridService
from dmd.core.generative.registry import GeneratorRegistry
from dmd.project.box_array import BoxArray

fixture = runpy.run_path(str(Path(__file__).with_name('test_m17_5_box_array_regeneration.py')))


@pytest.mark.parametrize('damage', ['legacy', 'incomplete', 'manual', 'missing_source', 'reassigned_source', 'version'])
def test_reloaded_conflicts_never_silently_become_valid(tmp_path, damage):
    app = QApplication.instance() or QApplication([])
    document = DocumentController(SimpleNamespace(autosave_interval=lambda: 3600))
    document.autosave_timer.stop()
    document.replace_project(fixture['project']())
    controller = GenerationController(document, fixture['registry'](), GridService(16))
    installed = fixture['install'](controller)
    p = document.project
    props = p.physical_world.objects[0].properties
    if damage == 'legacy': props['generation'].pop('installed_fingerprint')
    elif damage == 'incomplete': props['generation']['set_physical_ids'].append('physical:missing')
    elif damage == 'manual': props['physical_manual_divergence'] = True
    store = DmdProjectStore()
    saved = store.save(p, tmp_path / 'conflict.dmd')
    restored = store.open(saved)
    assert serialize_project(restored) == serialize_project(p)
    document.replace_project(restored)
    if damage == 'missing_source': restored.semantic_world.objects.clear()
    elif damage == 'reassigned_source': restored.semantic_world.objects[0].source_object_id = 'different-source'
    elif damage == 'version':
        other = BoxArray()
        other.definition = replace(other.definition, version='1.0.1')
        registry = GeneratorRegistry(); registry.register(other)
        controller.session.registry = registry
        controller.session.lifecycle.registry = registry
    before = deepcopy(restored)
    with pytest.raises(ValueError): controller.regenerate_selected(installed.physical_ids)
    assert restored == before and document.undo_stack.count() == 0
    document.deleteLater(); app.processEvents()
