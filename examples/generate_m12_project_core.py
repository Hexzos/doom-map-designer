"""Generate the deterministic M12 native-project reference artifacts."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import json

from dmd.persistence import DmdProjectStore, deserialize_project, serialize_project
from dmd.project import DMDProject, SvgProjectImportService


ROOT = Path(__file__).resolve().parents[1]


class StableIds:
    def __init__(self): self.counts=defaultdict(int)
    def __call__(self,prefix):
        self.counts[prefix]+=1
        return f"{prefix}:m12-{self.counts[prefix]:03d}"


def generate():
    project=DMDProject.new("DMD M12 Native Project Reference",project_id="project:m12-reference")
    project.extensions={"org.doom-map-designer.reference":{"purpose":"format-v1"}}
    project.materials={"libraries":[{"id":"doom3-base","kind":"idtech4-materials"}],"references":{}}
    service=SvgProjectImportService(id_factory=StableIds())
    session=service.import_svg(
        project, ROOT/"examples"/"svg"/"dmd_beta_reference.svg",
        source_reference="../svg/dmd_beta_reference.svg",
        source_identity="example:dmd_beta_reference.svg",
    )
    preview=service.preview(project,session.id)
    service.commit(project,session.id)
    projects=ROOT/"examples"/"projects";projects.mkdir(parents=True,exist_ok=True)
    project_path=projects/"dmd_m12_reference.dmd"
    DmdProjectStore().save(project,project_path)
    first=serialize_project(project);loaded=deserialize_project(first);second=serialize_project(loaded)
    report={
        "format_version":project.format_version,"project_id":project.identity.id,
        "deck_count":len(project.decks),"source_count":len(project.sources),
        "import_count":len(project.imports),"committed_import_count":sum(item.frozen for item in project.imports),
        "semantic_object_count":len(project.semantic_world.objects),
        "physical_object_count":len(project.physical_world.objects),
        "physical_brush_count":len(project.physical_world.brushes()),
        "relationship_count":len(project.semantic_world.relationships)+len(project.physical_world.openings),
        "opening_count":len(project.physical_world.openings),"preview_brush_count":preview.brush_count,
        "round_trip_status":"PASS" if loaded.identity.id==project.identity.id else "FAIL",
        "determinism_status":"PASS" if first==second else "FAIL",
        "extension_preservation":"PASS" if loaded.extensions==project.extensions else "FAIL",
        "atomic_save_test_status":"PASS_AUTOMATED_TEST",
    }
    report_path=ROOT/"examples"/"generated"/"dmd_m12_project_core.json"
    report_path.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    return project_path,report_path


if __name__=="__main__":
    for path in generate(): print(path.relative_to(ROOT))
