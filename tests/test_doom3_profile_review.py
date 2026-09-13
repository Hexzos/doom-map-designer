import sys
from pathlib import Path

import pytest

PROJECT_ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PROJECT_ROOT/"src"))

from dmd.tools.doom3_profile_review import change, door_preset, validate_door_preset


def test_standard_door_is_authoring_only_and_distinct_from_leaf():
    item=door_preset("STANDARD",96,128,"general authoring baseline","MEDIUM","AUTHORING_BASELINE")
    assert item["clear_width"]==96 and item["clear_height"]==128
    assert item["dimension_class"]=="AUTHORING_RECOMMENDATION" and item["gameplay_minimum"] is False
    assert item["id"]!="DoorLeaf"


def test_large_door_uses_positive_range_semantics():
    item=door_preset("LARGE",{"minimum":128,"recommended_start":128},{"minimum":160,"recommended_start":160},"industrial","LOW","EXPERIMENTAL_RANGE")
    validate_door_preset(item);assert item["clear_width"]["minimum"]==128
    with pytest.raises(ValueError):door_preset("BAD",{"minimum":0,"recommended_start":128},160,"bad","LOW")


def test_door_preset_cannot_be_gameplay_minimum():
    item=door_preset("COMPACT",64,96,"compact","MEDIUM");item["gameplay_minimum"]=True
    with pytest.raises(ValueError):validate_door_preset(item)


def test_profile_change_schema_rejects_unknown_change_type():
    item=change("GRID",8,8,"CONFIRMED","supported","HIGH","HIGH","D4","D4.1")
    assert item["change_type"]=="CONFIRMED" and item["D5_value"]==item["D5_1_value"]
    with pytest.raises(ValueError):change("GRID",8,16,"MUTATED","bad","HIGH","HIGH","D4","D4.1")
