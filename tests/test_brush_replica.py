import pytest
from dmd.core.geometry import create_box_brush
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.project.brush_replica import generate_replica
from dmd.project.physical_editing import PlaneSolidService
from dmd.persistence import DmdProjectStore


def test_static_translation_and_filter(tmp_path):
    exporter = Doom3MapExporter()
    body = exporter._write_brush(create_box_brush(0,0,0,32,16,64), 0)
    src = tmp_path / "source.map"
    text = ('Version 2\n{\n"classname" "worldspawn"\n}\n'
            '{\n"classname" "func_static"\n"origin" "128 -32 8"\n'+body+'\n}\n'
            '{\n"classname" "func_door"\n'+body+'\n}\n')
    src.write_text(text)
    project, report = generate_replica(src)
    assert report["excluded"] == {"func_door": 1}
    brush, = project.physical_world.brushes()
    vertices = PlaneSolidService().analyze(brush).metrics.vertices
    assert min(vertices) == (128,-32,8)
    assert max(vertices) == (160,-16,72)
    store = DmdProjectStore()
    path = tmp_path / "copy.dmd"
    store.save_as(project, path)
    restored = store.open(path)
    result = exporter.export_project(restored.as_map_project(),tmp_path/"result.map").read_text()
    assert result.count("brushDef3") == 1 and result.count('"classname"') == 1
    assert src.read_text() == text


def test_no_architecture(tmp_path):
    src = tmp_path / "source.map"
    src.write_text('Version 2\n{\n"classname" "worldspawn"\n}\n')
    with pytest.raises(ValueError, match="No valid"):
        generate_replica(src)
