from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dmd.importers.svg_footprint_converter import SVGFootprintConverter
from dmd.importers.svg_importer import SVGDocumentParser
from dmd.importers.svg_object_materializer import (
    SVGMaterializationDefaults, SVGMaterializationOptions,
    SVGSemanticMaterializer, import_svg_runtime_objects,
)
from dmd.importers.svg_semantic_classifier import SVGSemanticClassifier
from dmd.importers.svg_suitability import SVGStructuralSuitabilityAnalyzer
from dmd.importers.svg_topology_converter import (
    SVGTopologyConversionOptions, SVGTopologyConverter,
)
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room
from dmd.objects.solid import Solid


FIXTURES = Path(__file__).parent / "fixtures" / "svg"


def materialize_source(
    source, *, allow_topology_review=False, allow_semantic_review=False,
    defaults=None, document=None,
):
    parsed = SVGDocumentParser().parse_string(source)
    assert parsed.ok, parsed.errors
    compatibility = SVGStructuralSuitabilityAnalyzer().analyze(parsed)
    topology = SVGTopologyConverter(SVGTopologyConversionOptions(
        allow_review_elements=allow_topology_review)).convert(compatibility)
    footprints = SVGFootprintConverter().convert(topology, compatibility)
    semantics = SVGSemanticClassifier().classify(footprints)
    return SVGSemanticMaterializer(
        defaults, SVGMaterializationOptions(allow_semantic_review),
    ).materialize(semantics, document)


def test_end_to_end_runtime_fixture_materializes_expected_collection():
    result = import_svg_runtime_objects(FIXTURES / "svg_m65_runtime_objects.svg")
    assert len(result.rooms) == 1
    assert len(result.corridors) == 1
    assert len(result.solids) == 1
    assert len(result.unresolved) == 1
    assert isinstance(result.rooms[0], Room)
    assert isinstance(result.corridors[0], Corridor)
    assert isinstance(result.solids[0], Solid)


def test_room_reuses_footprint_name_height_and_provenance():
    result = import_svg_runtime_objects(FIXTURES / "svg_m65_runtime_objects.svg")
    materialization = result.materialization_result
    room = result.rooms[0]
    candidate = next(item for item in result.semantic_pipeline.candidates
                     if item.semantic_type.value == "ROOM")
    assert room.footprint is candidate.footprint
    assert room.name == "Main Lab"
    assert room.height == 384
    provenance = materialization.provenance["room_main_lab"]
    assert provenance.runtime_object is room
    assert provenance.source_svg_element_id == "lab"
    assert provenance.semantic_candidate_id == candidate.id
    assert provenance.source_svg_document.endswith("svg_m65_runtime_objects.svg")


def test_corridor_uses_generic_footprint_without_room_fallback_or_connectors():
    source = (
        '<svg><polygon id="angled_hall" data-dmd-type="corridor" '
        'points="0,0 320,0 320,48 180,48 180,80 0,80"/></svg>'
    )
    result = materialize_source(source)
    assert not result.rooms and len(result.corridors) == 1
    corridor = result.corridors[0]
    assert corridor._footprint is not None
    assert corridor.footprint is corridor._footprint
    assert not hasattr(corridor, "start_connector")
    assert len(corridor.footprint.vertices) == 6


def test_solid_reuses_editable_production_footprint():
    result = import_svg_runtime_objects(FIXTURES / "svg_m65_runtime_objects.svg")
    solid = result.solids[0]
    candidate = next(item for item in result.semantic_pipeline.candidates
                     if item.semantic_type.value == "SOLID")
    assert solid.footprint is candidate.footprint
    vertex = solid.footprint.vertices[1]
    vertex.move_to(vertex.x + 8, vertex.y)
    assert solid.footprint.bounds.max_x == 712


def test_heuristic_room_and_corridor_materialize_as_runtime_types():
    room = import_svg_runtime_objects(FIXTURES / "svg_m64_room_heuristic.svg")
    corridor = import_svg_runtime_objects(FIXTURES / "svg_m64_corridor_heuristic.svg")
    assert len(room.rooms) == 1 and not room.corridors
    assert len(corridor.corridors) == 1 and not corridor.rooms


def test_unknown_remains_unresolved_without_fallback():
    result = import_svg_runtime_objects(FIXTURES / "svg_m64_unknown.svg")
    assert not result.rooms and not result.corridors and not result.solids
    assert len(result.unresolved) == 1


def test_default_height_and_base_z_are_centralized():
    result = materialize_source(
        '<svg><rect id="room" width="100" height="100" data-dmd-type="room"/></svg>',
        defaults=SVGMaterializationDefaults(room_height=288, base_z=24),
    )
    assert result.rooms[0].height == 288
    assert result.rooms[0].z == 24


def test_invalid_height_blocks_materialization_consistently():
    for raw in ("-64", "0", "NaN", "infinite", "abc"):
        result = materialize_source(
            f'<svg><rect id="room" width="100" height="100" data-dmd-type="room" '
            f'data-dmd-height="{raw}"/></svg>')
        assert not result.rooms
        assert len(result.unresolved_candidates) == 1
        assert result.errors[0].code == "SVG_INVALID_DMD_HEIGHT"


def test_runtime_ids_are_deterministic_and_collisions_are_reported():
    source = (
        '<svg><rect id="a" x="0" width="100" height="100" data-dmd-type="room" data-dmd-name="Lab"/>'
        '<rect id="b" x="200" width="100" height="100" data-dmd-type="room" data-dmd-name="Lab"/></svg>'
    )
    first = materialize_source(source)
    second = materialize_source(source)
    assert list(first.provenance) == list(second.provenance) == ["room_lab", "room_lab_002"]
    assert "SVG_RUNTIME_ID_COLLISION" in {item.code for item in first.warnings}
    assert [room.name for room in first.rooms] == ["Lab", "Lab"]


def test_review_candidates_are_deferred_by_default_and_explicitly_allowed():
    source = (
        '<svg><rect id="a" width="100" height="100" data-dmd-type="room"/>'
        '<rect id="b" x="50" y="50" width="100" height="100" data-dmd-type="room"/></svg>'
    )
    deferred = materialize_source(source, allow_topology_review=True)
    allowed = materialize_source(
        source, allow_topology_review=True, allow_semantic_review=True,
    )
    assert not deferred.rooms and len(deferred.unresolved_candidates) == 2
    assert len(allowed.rooms) == 2


def test_concave_star_circle_rhombus_and_hexagon_rooms_are_shape_agnostic():
    shapes = [
        '<polygon id="l" points="0,0 200,0 200,48 80,48 80,200 0,200" data-dmd-type="room"/>',
        '<polygon id="star" points="300,0 330,70 410,70 345,115 370,195 300,145 230,195 255,115 190,70 270,70" data-dmd-type="room"/>',
        '<circle id="circle" cx="550" cy="100" r="90" data-dmd-type="room"/>',
        '<polygon id="rhombus" points="750,0 850,100 750,200 650,100" data-dmd-type="room"/>',
        '<polygon id="hex" points="950,0 1030,0 1070,70 1030,140 950,140 910,70" data-dmd-type="room"/>',
    ]
    result = materialize_source('<svg>' + ''.join(shapes) + '</svg>')
    assert len(result.rooms) == 5
    assert len(result.rooms[0].footprint.vertices) == 6


def test_partial_import_materializes_valid_objects_and_filters_unsupported():
    source = (
        '<svg><rect id="room" width="120" height="100" data-dmd-type="room"/>'
        '<rect id="solid" x="200" width="80" height="80" data-dmd-type="solid"/>'
        '<polygon id="unknown" points="400,0 580,0 580,30 460,30 460,150 400,150"/>'
        '<polygon id="bad" points="700,0 800,100 700,100 800,0" data-dmd-type="room"/></svg>'
    )
    result = materialize_source(source)
    assert len(result.rooms) == 1
    assert len(result.solids) == 1
    assert len(result.unresolved_candidates) == 1
    assert "bad" not in result.source_object_map


def test_runtime_room_remains_bound_to_edited_footprint_and_source_text_is_unchanged():
    source = '<svg><rect id="room" width="100" height="100" data-dmd-type="room"/></svg>'
    result = materialize_source(source)
    room = result.rooms[0]
    vertex = room.footprint.vertices[1]
    room.footprint.move_vertex(vertex.id, 112, 8)
    assert room.footprint.bounds.max_x == 112
    assert source == '<svg><rect id="room" width="100" height="100" data-dmd-type="room"/></svg>'


def test_open_topologies_are_deferred_and_no_level_is_created():
    result = import_svg_runtime_objects(FIXTURES / "svg_m64_level_semantics.svg")
    assert len(result.open_topologies) == 1
    assert not hasattr(result, "level") and not hasattr(result, "project")
