from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dmd.diagnostics.bsp_isolation import _is_degenerate
from dmd.importers.svg_level_export import (
    SVGExportStage, SVGExportStatus, SVGLevelAssembler, SVGMapExportPipeline,
    export_svg_to_map,
)
from dmd.importers.svg_object_materializer import import_svg_runtime_objects


REFERENCE_SVG = PROJECT_ROOT / "examples" / "svg" / "dmd_m6_6_end_to_end.svg"
PARTIAL_SVG = Path(__file__).parent / "fixtures" / "svg" / "svg_m66_partial_export.svg"


def test_reference_svg_exports_complete_version_2_map(tmp_path):
    result = export_svg_to_map(REFERENCE_SVG, tmp_path / "reference.map")
    content = result.export_path.read_text(encoding="utf-8")
    assert result.export_status == SVGExportStatus.COMPLETE
    assert content.startswith("Version 2\n")
    assert content.count('"classname" "worldspawn"') == 1
    assert content.count("brushDef3") == 23
    assert result.statistics.objects_exported == 4
    assert result.statistics.brush_count == 23


def test_reference_level_has_one_default_deck_and_no_connections():
    result = export_svg_to_map(REFERENCE_SVG, Path.cwd() / "examples" / "generated" / "dmd_m6_6_svg_end_to_end.map")
    level = result.level
    assert len(level.decks) == 1
    assert level.decks[0].id == "deck_0"
    assert level.decks[0].base_z == 16
    assert all(obj.deck_id == "deck_0" for obj in result.exported_objects)
    assert all(obj.effective_z(level) == 16 for obj in result.exported_objects)
    assert level.connections == []
    assert not hasattr(level.corridors[0], "start_connector")


def test_reference_heights_are_applied_from_materialized_runtime_objects(tmp_path):
    result = export_svg_to_map(REFERENCE_SVG, tmp_path / "heights.map")
    assert {room.name: room.height for room in result.level.rooms} == {
        "Room A": 256, "Room B": 320,
    }
    assert result.level.corridors[0].height == 192
    assert result.level.solids[0].height == 224


def test_concave_room_reuses_optimized_shell_decomposition(tmp_path):
    result = export_svg_to_map(REFERENCE_SVG, tmp_path / "concave.map")
    room = next(room for room in result.level.rooms if room.name == "Room B")
    shell = room.generate_shell(result.level)
    assert len(shell.floor_brushes) == 2
    assert len(shell.ceiling_brushes) == 2
    assert len(shell.wall_brushes) == 6
    assert len(room.footprint.vertices) == 6


def test_rect_room_corridor_and_solid_generate_valid_non_degenerate_brushes(tmp_path):
    result = export_svg_to_map(REFERENCE_SVG, tmp_path / "brushes.map")
    brushes = result.project.generate_brushes()
    assert len(brushes) == 23
    assert all(not _is_degenerate(brush) for brush in brushes)
    assert all(len(brush.planes) >= 6 for brush in brushes)


def test_minimum_player_and_light_are_generated_at_reference_room(tmp_path):
    content = export_svg_to_map(REFERENCE_SVG, tmp_path / "entities.map").export_path.read_text()
    assert content.count('"classname" "info_player_start"') == 1
    assert content.count('"classname" "light"') == 1
    # The 700-unit SVG viewBox is normalized once into DMD's +Y-up workspace.
    assert '"origin" "256 444 17"' in content


def test_partial_export_excludes_unknown_and_unsupported_content(tmp_path):
    result = export_svg_to_map(PARTIAL_SVG, tmp_path / "partial.map")
    assert result.export_status == SVGExportStatus.PARTIAL
    assert len(result.level.rooms) == 1
    assert len(result.level.solids) == 1
    assert len(result.assembly.import_result.unresolved) == 1
    assert result.statistics.objects_exported == 2
    assert "unsupported" not in result.assembly.import_result.materialization_result.source_object_map


def test_nondefault_deck_is_deferred_instead_of_flattened(tmp_path):
    source = tmp_path / "deck.svg"
    source.write_text(
        '<svg><rect id="base" width="120" height="100" data-dmd-type="room"/>'
        '<rect id="upper" x="200" width="120" height="100" data-dmd-type="room" data-dmd-deck="1"/></svg>',
        encoding="utf-8",
    )
    result = export_svg_to_map(source, tmp_path / "deck.map")
    assert result.export_status == SVGExportStatus.PARTIAL
    assert len(result.level.rooms) == 1
    assert len(result.skipped_objects) == 1
    assert "SVG_DECK_DEFERRED" in {item.code for item in result.diagnostics}


def test_z_and_material_metadata_are_preserved_but_reported_deferred(tmp_path):
    source = tmp_path / "deferred.svg"
    source.write_text(
        '<svg><rect id="room" width="120" height="100" data-dmd-type="room" '
        'data-dmd-z="64" data-dmd-material="textures/test"/></svg>', encoding="utf-8")
    result = export_svg_to_map(source, tmp_path / "deferred.map")
    assert result.export_status == SVGExportStatus.PARTIAL
    codes = {item.code for item in result.diagnostics}
    assert {"SVG_Z_DEFERRED", "SVG_MATERIAL_DEFERRED"}.issubset(codes)
    provenance = next(iter(result.provenance.values()))
    assert provenance.metadata["data-dmd-z"] == "64"
    assert provenance.metadata["data-dmd-material"] == "textures/test"


def test_edit_before_export_changes_map_without_rereading_svg(tmp_path):
    imported = import_svg_runtime_objects(REFERENCE_SVG)
    assembly = SVGLevelAssembler().assemble(imported)
    baseline = SVGMapExportPipeline().export(assembly, tmp_path / "before.map")
    room = next(room for room in assembly.level.rooms if room.name == "Room A")
    vertex = room.footprint.vertices[1]
    room.footprint.move_vertex(vertex.id, 640, 32)
    edited = SVGMapExportPipeline().export(assembly, tmp_path / "after.map")
    before_text = baseline.export_path.read_text()
    after_text = edited.export_path.read_text()
    assert before_text != after_text
    assert '"origin" "320 366 17"' in after_text
    assert '"origin" "256 444 17"' in before_text
    assert room.footprint.bounds.max_x == 640


def test_runtime_edit_that_becomes_invalid_is_skipped_before_export(tmp_path):
    imported = import_svg_runtime_objects(REFERENCE_SVG)
    room = imported.rooms[1]
    # Bypass the guarded Footprint editor to simulate corrupted external state.
    room.footprint.vertices[2].move_to(768, 512)
    assembly = SVGLevelAssembler().assemble(imported)
    assert assembly.export_status == SVGExportStatus.PARTIAL
    assert room in assembly.skipped_objects
    assert "SVG_RUNTIME_GEOMETRY_INVALID" in {item.code for item in assembly.diagnostics}


def test_export_is_deterministic_for_identical_input(tmp_path):
    first = export_svg_to_map(REFERENCE_SVG, tmp_path / "first.map")
    second = export_svg_to_map(REFERENCE_SVG, tmp_path / "second.map")
    assert first.export_path.read_bytes() == second.export_path.read_bytes()


def test_stage_statistics_cover_every_pipeline_layer(tmp_path):
    stats = export_svg_to_map(REFERENCE_SVG, tmp_path / "stats.map").statistics
    assert stats.svg_elements_parsed == 4
    assert stats.structural_candidates == 4
    assert stats.approved_elements == 4
    assert stats.topology_objects == 4
    assert stats.footprints == 4
    assert stats.semantic_candidates == 4
    assert stats.rooms_materialized == 2
    assert stats.corridors_materialized == 1
    assert stats.solids_materialized == 1


def test_parse_failure_reports_failed_stage_without_map(tmp_path):
    source = tmp_path / "invalid.svg"
    source.write_text("<svg>", encoding="utf-8")
    result = export_svg_to_map(source, tmp_path / "invalid.map")
    assert result.export_status == SVGExportStatus.FAILED
    assert result.export_path is None
    assert not (tmp_path / "invalid.map").exists()
    assert result.diagnostics[0].stage == SVGExportStage.PARSE
    assert result.diagnostics[0].code == "SVG_PARSE_FAILED"
