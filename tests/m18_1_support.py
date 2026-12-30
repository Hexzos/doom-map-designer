"""In-memory M18 references; all geometry/commit paths are existing DMD code."""
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
import runpy
from unittest.mock import patch
from uuid import NAMESPACE_URL, uuid5

from dmd.core.deck import Deck
from dmd.core.geometry import Brush, create_box_brush
from dmd.core.generative.contracts import SemanticScope
from dmd.core.generative.registry import GeneratorRegistry
from dmd.project.box_array import BoxArray
from dmd.project.generative_context import capture_context
from dmd.project.generative_preview import GenerationPreviewSession
from dmd.project.model import PhysicalObject
from dmd.project.physical_commit import PhysicalCommitService, CommitScope
from dmd.project.physical_editing import PhysicalEditingService

_existing = runpy.run_path(str(Path(__file__).with_name('test_m17_5_box_array_regeneration.py')))
_legacy = Path(__file__).parent / 'fixtures/legacy/projects/dmd_m14_3_reference.dmd'


@contextmanager
def fixture_ids(name):
    """Scope deterministic entropy to fixture creation, never mock validation.

    Real PhysicalCommit and proposal services still execute. Their UUID sources
    are restored on exit; this helper is not a production identity policy.
    """
    count = 0
    def next_id():
        nonlocal count
        count += 1
        return uuid5(NAMESPACE_URL, f'dmd/m18-1/{name}/{count}')
    with patch('dmd.project.model.uuid4', next_id), patch('dmd.core.generative.proposals.uuid4', next_id):
        yield


def fingerprint(project):
    return sha256(json.dumps(asdict(project), sort_keys=True, allow_nan=False).encode()).hexdigest()


def registry():
    value = GeneratorRegistry(); value.register(BoxArray()); return value


def context(project, source_id='room:r'):
    source = project.semantic_world.get(source_id)
    return capture_context(project, scope=SemanticScope.SELECTED, deck_id=source.deck_id,
                           source_ids=(source_id,), grid_step=16)


def parameters(**overrides):
    return dict(offset_x=16., offset_y=16., offset_z=0., **overrides)


def proposal(project, *, source_id='room:r', values=None):
    session = GenerationPreviewSession(registry())
    source = project.semantic_world.get(source_id)
    generation = session.generate(project, 'dmd.box_array', '1.0.0', values or parameters(),
        scope=SemanticScope.SELECTED, deck_id=source.deck_id, source_ids=(source_id,), grid_step=16, seed=17)
    assert session.prepare_preview(generation.id, project, grid_step=16) is not None
    return session, generation


@dataclass
class Scenario:
    project: object
    source_id: str
    expectation: str
    generated_ids: tuple = ()


EXPECTATIONS = {
    'F01': 'Built rectangular Room; six convex shell brushes.',
    'F02': 'Built rectangular Corridor; floor/ceiling and wall roles.',
    'F03': 'Legacy two Rooms/Corridor with two materialized passage records.',
    'F04': 'Same reusable shell as F01; FLOOR/CEILING/WALL roles identifiable.',
    'F05': 'Two separate Decks with base Z 0 and 256; no transition generated.',
    'F06': 'F01 plus an independent manual obstacle in its free interior.',
    'F07': 'Reuse F03 to assert Opening preservation and occupancy rejection.',
    'F08': 'Box Array group explicitly marked manually divergent; regeneration rejected.',
    'F09': 'Accepted Box Array with complete membership and integrity receipt.',
    'F10': 'One empty-plane Brush; project geometry is deliberately invalid.',
}


def scenario(name):
    from copy import deepcopy
    from dmd.persistence import DmdProjectStore
    with fixture_ids(name):
        source_id = 'room:r'
        if name in {'F03', 'F07'}:
            p = DmdProjectStore().open(_legacy)
            source_id = 'semantic:room-a'
        else:
            p = _existing['project']()
            if name == 'F02':
                p.semantic_world.objects[0].kind = 'CORRIDOR'
                p.semantic_world.objects[0].footprint = ((0,0),(512,0),(512,128),(0,128))
            if name == 'F05':
                p.add_deck(Deck('deck:upper', 'Upper', 1, 256))
                upper = deepcopy(p.semantic_world.objects[0])
                upper.id = 'room:upper'; upper.deck_id = 'deck:upper'; upper.base_z = 256
                p.semantic_world.objects.append(upper)
        service = PhysicalCommitService()
        service.commit(p, service.propose(p, scope=CommitScope.READY_OBJECTS))
        generated_ids = ()
        if name in {'F08', 'F09'}:
            session, generation = proposal(p)
            physical = service.propose_generation(p, generation, session._current(p, 16, None))
            result = service.commit(p, physical); generated_ids = result.physical_ids
            if name == 'F08':
                obj = next(o for o in p.physical_world.objects if o.id in generated_ids)
                obj.properties = PhysicalEditingService().mark_modified(obj, 'M18_FIXTURE_EDIT')
        if name == 'F06':
            p.physical_world.objects.append(PhysicalObject('physical:obstacle', 'Manual obstacle', 'BRUSH_GROUP',
                (create_box_brush(128,128,0,160,160,64),), properties={'provenance':'MANUAL_PHYSICAL'}))
        if name == 'F10':
            obj = p.physical_world.objects[0]; obj.brushes = (Brush([]),) + obj.brushes[1:]
        return Scenario(p, source_id, EXPECTATIONS[name], generated_ids)
