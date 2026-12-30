import pytest
from dmd.core.canonical_scale import WALL_THICKNESS_PRESETS,RoomAreaClass,area_units_to_m2,room_scale_classification,units_to_meters
from dmd.core.deck import Deck
from dmd.project import DMDProject,SemanticObject
from dmd.project.authoring import AuthoringReadinessService
from dmd.project.extrusion_workflow import HEIGHT_PRESETS

@pytest.mark.parametrize("units,meters",((64,1.6256),(128,3.2512),(256,6.5024),(512,13.0048)))
def test_canonical_engine_unit_conversion(units,meters):assert units_to_meters(units)==pytest.approx(meters)

def obj(object_id,kind,points,height=160):return SemanticObject(object_id,object_id,kind,"deck",footprint=tuple(points),height=height,thickness=16,properties={"geometry_closed":True,"semantic_resolved":True,"deck_resolved":True})

def test_height_and_wall_presets_are_canonical_engine_units():
    assert [item.value for item in HEIGHT_PRESETS]==[128,160,256,384,512,None]
    assert WALL_THICKNESS_PRESETS=={"THIN":8.0,"STANDARD":16.0,"THICK":32.0}

def test_room_classification_uses_polygon_area_not_bbox_area():
    # L footprint occupies 75% of its bbox. At canonical scale it remains SMALL;
    # a bbox-based classifier would cross the 25 m² boundary.
    points=((0,0),(224,0),(224,112),(112,112),(112,224),(0,224))
    result=room_scale_classification(points)
    assert result.area_units2==37632 and result.area_m2==pytest.approx(area_units_to_m2(37632)) and result.size_class is RoomAreaClass.SMALL

def test_narrow_room_tag_is_informational_only():
    result=room_scale_classification(((0,0),(384,0),(384,96),(0,96)))
    assert result.narrow and result.size_class in {RoomAreaClass.SMALL,RoomAreaClass.NORMAL}

def test_corridor_96_warns_while_128_does_not_and_both_remain_ready():
    project=DMDProject.new("scale");project.add_deck(Deck("deck","Deck",1,0))
    narrow=obj("n","CORRIDOR",((0,0),(256,0),(256,96),(0,96)));minimum=obj("m","CORRIDOR",((0,160),(256,160),(256,288),(0,288)));project.semantic_world.objects.extend((narrow,minimum));service=AuthoringReadinessService()
    a,b=service.evaluate(project,narrow),service.evaluate(project,minimum)
    assert a.ready and any(item.code=="CORRIDOR_GAMEPLAY_WIDTH_WARNING" for item in a.diagnostics)
    assert b.ready and not any(item.code=="CORRIDOR_GAMEPLAY_WIDTH_WARNING" for item in b.diagnostics)

def test_low_and_tall_preview_values_have_exact_two_to_one_z_extent():
    values={item.key:item.value for item in HEIGHT_PRESETS}
    assert values["LOW"]==128 and values["TALL"]==256 and values["TALL"]==2*values["LOW"]
