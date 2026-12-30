import copy
from math import cos,pi,sin
from pathlib import Path

import pytest

from dmd.core.corridor_geometry import analyze_corridor_geometry
from dmd.core.deck import Deck
from dmd.core.footprint import Footprint2D,Point2D
from dmd.importers.svg_production_importer import SvgProductionImporter,SvgSemanticType
from dmd.persistence import DmdProjectStore
from dmd.project import BoundaryConnectionService,BoundaryConnectionState,CommitScope,DMDProject,PhysicalCommitService,SvgProjectImportService
from dmd.project.boundary_connections import SvgUnitMapping,SvgUnitMode
from dmd.project.model import SemanticObject
from dmd.gui.commands import SvgAuthoringPropertyCommand


ROOT=Path(__file__).resolve().parents[1];SVG=ROOT/"tests"/"fixtures"/"legacy"/"svg"


def rotate(points,degrees):
    angle=degrees*pi/180;c,s=cos(angle),sin(angle);return tuple((x*c-y*s,x*s+y*c) for x,y in points)


@pytest.mark.parametrize("degrees",(0,45,90,135))
def test_straight_corridor_classification_is_rotation_invariant(degrees):
    footprint=Footprint2D(points=[Point2D(*point) for point in rotate(((0,0),(256,0),(256,40),(0,40)),degrees)])
    metrics=analyze_corridor_geometry(footprint);assert metrics.corridor_like and metrics.oriented_aspect_ratio==pytest.approx(6.4)


@pytest.mark.parametrize("degrees",(0,90,180,270))
def test_l_corridor_classification_is_rotation_invariant(degrees):
    footprint=Footprint2D(points=[Point2D(*point) for point in rotate(((0,0),(256,0),(256,40),(40,40),(40,256),(0,256)),degrees)])
    metrics=analyze_corridor_geometry(footprint);assert metrics.corridor_like and metrics.reflex_vertices==1


def test_diagonal_l_and_rounded_l_fixtures_classify_as_corridors():
    importer=SvgProductionImporter()
    for name in ("dmd_m14_7_diagonal_corridor.svg","dmd_m14_7_l_corridor.svg","dmd_m14_7_rounded_l_corridor.svg"):
        plan=importer.analyze(SVG/name);assert len(plan.interpretations)==1 and plan.interpretations[0].semantic_type is SvgSemanticType.REFERENCE and analyze_corridor_geometry(plan.interpretations[0].region.footprint).corridor_like


def test_square_and_wide_l_are_not_corridor_false_positives():
    square=Footprint2D(points=[Point2D(*point) for point in ((0,0),(200,0),(200,200),(0,200))]);wide=Footprint2D(points=[Point2D(*point) for point in ((0,0),(200,0),(200,100),(100,100),(100,200),(0,200))])
    assert not analyze_corridor_geometry(square).corridor_like and not analyze_corridor_geometry(wide).corridor_like


def test_rounded_l_curve_provenance_survives_project_round_trip_and_blocks_wrong_physical(tmp_path):
    project=DMDProject.new("Rounded L");session=SvgProjectImportService().import_svg(project,SVG/"dmd_m14_7_rounded_l_corridor.svg");obj=project.semantic_world.get(session.semantic_object_ids[0]);assert obj.kind=="REFERENCE" and obj.properties["curve_segments"]>0;SvgAuthoringPropertyCommand(project,obj.id,"kind","CORRIDOR").redo();SvgAuthoringPropertyCommand(project,obj.id,"height",128).redo();SvgAuthoringPropertyCommand(project,obj.id,"thickness",8).redo()
    path=tmp_path/"rounded-l.dmd";DmdProjectStore().save_as(project,path);restored=DmdProjectStore().open(path).semantic_world.get(obj.id);assert restored.properties["curve_source"]=="SVG_PARAMETRIC_PRESERVED"
    source_footprint=tuple(obj.footprint);proposal=PhysicalCommitService().propose(project,(obj.id,),CommitScope.AFFECTED);assert proposal.can_commit and obj.footprint==source_footprint
    approximation=proposal.units[0].physical_object.properties["curve_approximation"]
    assert approximation["method"]=="GRID_COMPATIBLE_BEVEL_CHAIN" and approximation["source_geometry_mutated"] is False


def test_diagonal_exact_segment_and_true_gap_distance():
    room=SemanticObject("r","Room","ROOM","deck_default",footprint=((0,0),(100,100),(80,120),(-20,20)),height=128,thickness=8);corridor=SemanticObject("c","Corridor","CORRIDOR","deck_default",footprint=((20,20),(80,80),(70,90),(10,30)),height=128,thickness=8);service=BoundaryConnectionService();exact=service.analyze_pair(room,corridor,SvgUnitMapping(SvgUnitMode.MILLIMETERS,1));assert exact.state is BoundaryConnectionState.EXACT and exact.opening_eligible and exact.shared_width==pytest.approx(60*2**.5)
    delta=4/2**.5;corridor.footprint=tuple((x+delta,y-delta) for x,y in corridor.footprint);near=service.analyze_pair(room,corridor,SvgUnitMapping(SvgUnitMode.MILLIMETERS,1));assert near.state is BoundaryConnectionState.NEAR and near.gap_mm==pytest.approx(4)


@pytest.mark.parametrize("points",(rotate(((0,0),(256,0),(256,48),(0,48)),45),((0,0),(256,0),(256,48),(48,48),(48,256),(0,256))))
def test_diagonal_and_l_corridor_hollow_preserve_footprint(points):
    project=DMDProject.new("Hollow Corridor");project.decks=[Deck("deck_default","Deck 1",0,0)];obj=SemanticObject("c","Corridor","CORRIDOR","deck_default",footprint=tuple(points),height=128,thickness=8,construction="HOLLOW",properties={"semantic_resolved":True,"deck_resolved":True,"authoring_revision":1});project.semantic_world.objects.append(obj);proposal=PhysicalCommitService().propose(project,(obj.id,),CommitScope.AFFECTED);assert proposal.can_commit and proposal.proposed_brush_count>=6
