from copy import deepcopy
from pathlib import Path
import runpy

import pytest

from dmd.core.geometry import create_box_brush
from dmd.project.generation_interior import fit_interior_preset
from dmd.project.generative_spatial import ProjectSpatialGeometry

helpers = runpy.run_path(str(Path(__file__).with_name('test_generation_interior.py')))


def connected(kind='ROOM', floor_hole=False):
    p = helpers['enclosure']()
    p.semantic_world.objects[0].kind = kind
    cuts = [(0, 192, 8, 16, 320, 96), (496, 192, 8, 512, 320, 96),
            (192, 0, 8, 320, 16, 96), (192, 496, 8, 320, 512, 96)]
    if floor_hole: cuts.append((192, 192, 0, 320, 320, 8))
    geometry = ProjectSpatialGeometry()
    obj = p.physical_world.objects[0]
    for index, bounds in enumerate(cuts):
        obj.brushes = tuple(part for brush in obj.brushes for part in geometry.subtract(brush, create_box_brush(*bounds)))
        p.physical_world.openings.append({'id': f'opening:{index}', 'source_semantic_id': 'room:r', 'bounds': list(bounds)})
    return p


@pytest.mark.parametrize('kind', ['ROOM', 'CORRIDOR'])
@pytest.mark.parametrize('floor_hole', [False, True])
def test_perforated_enclosure_still_supports_valid_generation(kind, floor_hole):
    p = connected(kind, floor_hole); before = deepcopy(p)
    result = fit_interior_preset(p, 'room:r', 16)
    assert result.parameters and p == before
    # The planner uses the existing generator, whose full checks must also pass.
    from dmd.project.box_array import BoxArray
    from dmd.project.generative_context import capture_context
    from dmd.core.generative.contracts import SemanticScope
    ctx = capture_context(p, scope=SemanticScope.SELECTED, deck_id='deck:d', grid_step=16, source_ids=('room:r',))
    generator = BoxArray()
    generated = generator.generate(generator.prepare_context(ctx), generator.validate_parameters(dict(result.parameters)).parameters, 0)
    assert generated.valid


def test_opening_with_no_physical_volume_is_not_assumed_safe():
    p = connected(); p.physical_world.openings[0].pop('bounds')
    with pytest.raises(ValueError): fit_interior_preset(p, 'room:r', 16)


@pytest.mark.parametrize('source', ['semantic:room-a', 'semantic:room-b', 'semantic:corridor-a'])
def test_real_connected_backend_fixture(source):
    from dmd.persistence import DmdProjectStore
    from dmd.project import PhysicalCommitService, CommitScope
    p = DmdProjectStore().open('tests/fixtures/legacy/projects/dmd_m14_3_reference.dmd')
    service = PhysicalCommitService()
    service.commit(p, service.propose(p, scope=CommitScope.READY_OBJECTS))
    assert len(p.physical_world.openings) == 2
    before = deepcopy(p)
    result = fit_interior_preset(p, source, 16)
    assert result.parameters and p == before


def test_passage_occupying_all_space_is_not_ignored():
    p = connected()
    p.physical_world.openings.append({'id': 'blocked', 'bounds': [0, 0, 0, 512, 512, 128]})
    with pytest.raises(ValueError): fit_interior_preset(p, 'room:r', 16)
