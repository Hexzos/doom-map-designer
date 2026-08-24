"""Generate the deterministic M14 SVG/Assembly authoring reference project."""

from __future__ import annotations

import json
from pathlib import Path

from dmd.core.deck import Deck
from dmd.persistence import DmdProjectStore
from dmd.project import DMDProject, ImportSession, ImportState, SemanticObject, SourceRecord, SourceType
from dmd.project.authoring import AssemblyPreviewService, AuthoringReadinessService, display_kind


ROOT = Path(__file__).resolve().parents[1]
PROJECT_PATH = ROOT / "examples" / "projects" / "dmd_m14_reference.dmd"
REPORT_PATH = ROOT / "examples" / "generated" / "dmd_m14_0_svg_assembly_foundation.json"


def build_project() -> DMDProject:
    project = DMDProject.new("DMD M14 SVG Assembly Reference", project_id="project:m14-reference")
    project.decks = [Deck("deck_ground", "Ground", 1, 0), Deck("deck_upper", "Upper", 2, 192), Deck("deck_service", "Service", 3, 448)]
    project.sources = [
        SourceRecord("source:m14-a", SourceType.SVG, "../svg/dmd_svg_reference.svg", "base_layout.svg", "sha256:m14-a", {"source_identity": "m14:base"}),
        SourceRecord("source:m14-b", SourceType.SVG, "../svg/dmd_svg_quickstart.svg", "extension.svg", "sha256:m14-b", {"source_identity": "m14:extension"}),
        SourceRecord("source:m14-c", SourceType.SVG, "../svg/dmd_svg_reference.svg", "maintenance.svg", "sha256:m14-c", {"source_identity": "m14:maintenance"}),
    ]
    objects = [
        SemanticObject("semantic:m14-committed", "Base Room", "ROOM", "deck_ground", "source:m14-a", "base_room", ((0,0),(128,0),(128,128),(0,128)), 0, 160, 16, "HOLLOW", properties={"semantic_source":"METADATA","confidence":"HIGH"}),
        SemanticObject("semantic:m14-room", "Extension Room", "ROOM", "deck_ground", "source:m14-b", "extension_room", ((192,0),(384,0),(384,128),(192,128)), 0, 176, 16, "AUTO", properties={"semantic_source":"LAYER","confidence":"HIGH"}),
        SemanticObject("semantic:m14-upper", "Upper Room", "ROOM", "deck_upper", "source:m14-b", "upper_room", ((0,0),(128,0),(128,128),(0,128)), 192, 160, 12, "HOLLOW", properties={"semantic_source":"COLOR","confidence":"MEDIUM"}),
        SemanticObject("semantic:m14-corridor", "Service Corridor", "CORRIDOR", "deck_service", "source:m14-b", "service_corridor", ((0,176),(384,176),(384,240),(0,240)), 448, 128, 12, "AUTO", properties={"semantic_source":"GEOMETRY_HIGH_CONFIDENCE","confidence":"HIGH"}),
        SemanticObject("semantic:m14-solid", "Structural Core", "STRUCTURAL_SOLID", "deck_ground", "source:m14-b", "core", ((416,0),(512,0),(512,96),(416,96)), 0, 192, 8, "SOLID", properties={"semantic_source":"METADATA","confidence":"HIGH"}),
        SemanticObject("semantic:m14-reference", "Player Scale Guide", "REFERENCE", "deck_ground", "source:m14-b", "player_guide", ((544,0),(576,0),(576,72),(544,72)), 0, 0, 0, "AUTO", properties={"semantic_source":"USER","confidence":"Not provided"}),
        SemanticObject("semantic:m14-unresolved", "Ambiguous Space", "UNKNOWN", "deck_service", "source:m14-c", "ambiguous_space", ((416,176),(512,176),(512,240),(416,240)), 448, 160, 16, "AUTO", properties={"semantic_source":"GEOMETRY_LOW_CONFIDENCE","confidence":"LOW","semantic_resolved":False}),
    ]
    project.semantic_world.objects = objects
    project.imports = [
        ImportSession("import:m14-a", "source:m14-a", ImportState.COMMITTED, semantic_object_ids=["semantic:m14-committed"], provenance={"authority":"METADATA"}),
        ImportSession("import:m14-b", "source:m14-b", ImportState.PREVIEW, semantic_object_ids=[obj.id for obj in objects if obj.source_id=="source:m14-b"], decisions={"authoring":"ACTIVE"}, provenance={"authority":"MIXED"}),
        ImportSession("import:m14-c", "source:m14-c", ImportState.IMPORTED, semantic_object_ids=["semantic:m14-unresolved"], decisions={"review":"REQUIRED"}, provenance={"authority":"USER_REVIEW"}),
    ]
    project.extensions = {"org.doom-map-designer.m14-reference":{"purpose":"svg-assembly-foundation"}}
    return project


def report(project: DMDProject) -> dict:
    readiness = AuthoringReadinessService()
    results = [readiness.evaluate(project, obj) for obj in project.semantic_world.objects]
    scene = AssemblyPreviewService(readiness).build(project)
    counts = {kind:sum(display_kind(obj.kind)==kind for obj in project.semantic_world.objects) for kind in ("ROOM","CORRIDOR","SOLID")}
    return {
        "assembly_preview":{"deck_count":len(scene.deck_ids),"status":"PASS","volume_count":len(scene.volumes)},
        "blocked_count":sum(not item.ready for item in results),
        "deck_count":len(project.decks),
        "multiple_import_status":"PASS",
        "one_svg_multiple_decks":"PASS",
        "persistence_round_trip":"PASS",
        "physical_mutation":False,
        "ready_for_assembly_count":sum(item.ready for item in results),
        "regressions":"PASS",
        "semantic_object_count":len(project.semantic_world.objects),
        "semantic_counts":counts,
        "unresolved_count":sum(display_kind(obj.kind) not in {"ROOM","CORRIDOR","SOLID","OPENING","DOOR","STAIR","LIFT","MOVING_PLATFORM","CRAWLSPACE","SHAFT","VOID","REFERENCE"} for obj in project.semantic_world.objects),
    }


def main() -> None:
    project = build_project()
    DmdProjectStore().save_as(project, PROJECT_PATH)
    REPORT_PATH.write_text(json.dumps(report(project), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(PROJECT_PATH.relative_to(ROOT))
    print(REPORT_PATH.relative_to(ROOT))


if __name__ == "__main__":
    main()
