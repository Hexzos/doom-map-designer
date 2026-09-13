from pathlib import Path
from dmd.importers.svg_production_importer import SvgProductionImporter,SvgSemanticType
from dmd.importers.svg_semantic_suggestions import SuggestedSemantic,SvgSemanticSuggestionService

def write(tmp_path,text):
    path=tmp_path/"atlas.svg";path.write_text(text,encoding="utf-8");return path

def test_canvas_is_reference_filled_envelope_room_and_stroke_divisions_solid(tmp_path):
    path=write(tmp_path,'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 800"><rect width="1000" height="800" fill="#fff"/><path d="M100 100H900V700H100Z" fill="#d0d0d0" stroke="#000"/><path d="M500 100V700 M100 400H900" fill="none" stroke="#000"/></svg>')
    importer=SvgProductionImporter();regions,_=importer.normalize(path);plan=importer.analyze(path);suggestions=SvgSemanticSuggestionService().analyze(regions)
    assert len(regions)==len({r.stable_id for r in regions})==4
    assert all(item.semantic_type is SvgSemanticType.REFERENCE for item in plan.interpretations)
    assert [item.suggested_type for item in suggestions].count(SuggestedSemantic.ROOM)==1
    assert [item.suggested_type for item in suggestions].count(SuggestedSemantic.SOLID)==2
    assert [item.suggested_type for item in suggestions].count(SuggestedSemantic.REFERENCE)==1

def test_anonymous_compound_subpaths_receive_globally_unique_stable_ids(tmp_path):
    path=write(tmp_path,'<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0H64V64H0Z"/><path d="M80 0H144V64H80Z M160 0H224V64H160Z"/></svg>')
    regions,_=SvgProductionImporter().normalize(path)
    assert len(regions)==3 and len({item.stable_id for item in regions})==3

def test_viewbox_coordinates_remain_one_to_one_without_dpi_scaling(tmp_path):
    path=write(tmp_path,'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 3360 6160" width="3360" height="6160"><path d="M104 104H3256V6056H104Z" fill="#d0d0d0"/></svg>')
    region=SvgProductionImporter().normalize(path)[0][0]
    assert region.bounds.width==3152 and region.bounds.depth==5952
