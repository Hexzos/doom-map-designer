from pathlib import Path

import pytest

from dmd.core.deck import Deck
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.importers.svg_production_importer import SvgProductionImporter
from dmd.project import (AssemblyPreviewService,CommitScope,DMDProject,
                         PhysicalCommitService,SvgProjectImportService)


def write(tmp_path: Path, body: str, viewbox="-256 -128 1024 768") -> Path:
    path=tmp_path/"negative_xy.svg"
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{viewbox}">{body}</svg>',encoding="utf-8")
    return path


def imported(tmp_path, body, *, deck_z=0):
    project=DMDProject.new("H2");project.decks=[Deck("deck_1","Deck 1",1,deck_z)]
    session=SvgProjectImportService().import_svg(project,write(tmp_path,body))
    return project,session


@pytest.mark.parametrize("transform",[
    'translate(0,-128)',
    'matrix(1 0 0 1 -300 -200)',
    'translate(-50,-80) rotate(90 50 50)',
])
def test_svg_affine_xy_never_becomes_z(tmp_path,transform):
    body=f'<g transform="{transform}"><rect id="room" x="0" y="0" width="160" height="128" data-dmd-type="room" data-dmd-deck="1"/></g>'
    project,session=imported(tmp_path,body)
    obj=project.semantic_world.objects[0];decision=session.decisions["objects"][0]
    assert obj.base_z==0
    assert obj.properties["deck_base_z"]==0
    assert obj.properties["z_offset"]==0
    assert obj.properties["effective_base_z"]==0
    assert decision["effective_top_z"]==160


def test_nested_transform_and_reversed_winding_only_change_xy(tmp_path):
    body='<g transform="translate(20,-100)"><g transform="rotate(25)"><path id="room" d="M0 0 V128 H160 V0 Z" data-dmd-type="room" data-dmd-deck="1"/></g></g>'
    project,_=imported(tmp_path,body)
    obj=project.semantic_world.objects[0]
    assert obj.base_z==0 and obj.height==160
    assert any(y < 0 or y > 0 for _x,y in obj.footprint)


def test_all_semantics_share_authoritative_default_vertical_state(tmp_path):
    kinds=("room","corridor","solid","void","reference")
    body=''.join(f'<rect id="{kind}" x="{i*200}" y="-64" width="128" height="96" data-dmd-type="{kind}" data-dmd-deck="1"/>' for i,kind in enumerate(kinds))
    project,_=imported(tmp_path,body)
    assert {obj.kind for obj in project.semantic_world.objects}=={"ROOM","CORRIDOR","STRUCTURAL_SOLID","VOID","REFERENCE"}
    assert all(obj.base_z==0 and obj.properties["z_offset"]==0 for obj in project.semantic_world.objects)


def test_explicit_negative_deck_is_preserved_in_preview_and_generation(tmp_path):
    body='<rect id="room" x="0" y="0" width="192" height="160" data-dmd-type="room" data-dmd-deck="1"/>'
    project,_=imported(tmp_path,body,deck_z=-256)
    obj=project.semantic_world.objects[0]
    assert obj.base_z==-256 and obj.properties["z_offset"]==0
    scene=AssemblyPreviewService().build(project)
    assert scene.volumes[0].bounds[2:6:3]==(-256,-96)
    proposal=PhysicalCommitService().propose(project,(obj.id,),CommitScope.AFFECTED)
    assert proposal.can_commit
    physical=proposal.units[0].physical_object
    vertices=[v for brush in physical.brushes for v in PhysicalCommitService._brush_vertices(brush)] if hasattr(PhysicalCommitService,"_brush_vertices") else []
    PhysicalCommitService().commit(project,proposal)
    output=tmp_path/"underground.map";Doom3MapExporter().export_project(project.as_map_project(),output)
    assert "-" in output.read_text(encoding="utf-8")


def test_explicit_object_base_z_and_invalid_metadata(tmp_path):
    valid='<rect id="valid" width="128" height="128" data-dmd-type="solid" data-dmd-deck="1" data-dmd-base-z="-64"/>'
    project,_=imported(tmp_path,valid)
    obj=project.semantic_world.objects[0]
    assert obj.base_z==-64 and obj.properties["z_offset"]==-64
    invalid=write(tmp_path,'<rect id="bad" width="128" height="128" data-dmd-type="solid" data-dmd-deck="1" data-dmd-base-z="NaN"/>')
    plan=SvgProductionImporter().analyze(invalid)
    assert plan.solids[0].z==0
    assert any(d.code=="SVG_INVALID_DMD_BASE_Z" for d in plan.interpretations[0].diagnostics)


def test_hollow_physical_min_is_distinct_from_semantic_base(tmp_path):
    project,session=imported(tmp_path,'<rect id="room" width="192" height="160" data-dmd-type="room" data-dmd-deck="1"/>')
    obj=project.semantic_world.objects[0];decision=session.decisions["objects"][0]
    assert obj.base_z==0
    assert decision["physical_min_z"]==-16
    assert decision["physical_max_z"]==176
    assert AssemblyPreviewService().build(project).volumes[0].bounds[2:6:3]==(0,160)
