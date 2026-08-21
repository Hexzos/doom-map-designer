"""Generate deterministic M10 geometry, semantics, and import reports."""
from dataclasses import asdict
from enum import Enum
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"src"))
from dmd.importers.svg_production_importer import SvgProductionImporter

def default(value):
    if isinstance(value,Enum):return value.value
    if hasattr(value,"vertices"):return [{"x":v.x,"y":v.y} for v in value.vertices]
    raise TypeError(type(value).__name__)
def region(item):
    return {"stable_id":item.stable_id,"source_element_id":item.source_element_id,"element_type":item.element_type,
            "closed":item.closed,"bounds":None if item.bounds is None else asdict(item.bounds),"area":item.area,
            "group_path":list(item.group_path),"style":item.style,"metadata":item.metadata,
            "transform":list(item.transform),"diagnostics":[asdict(v) for v in item.diagnostics]}
def semantic(item):
    return {"stable_id":item.stable_id,"display_name":item.display_name,"semantic_type":item.semantic_type,
            "state":item.state,"semantic_source":item.source,"confidence":item.confidence,"deck_hint":item.deck_hint,
            "height":item.height,"thickness":item.thickness,"base_z":item.base_z,
            "diagnostics":[asdict(v) for v in item.diagnostics]}
def main():
    importer=SvgProductionImporter();out=ROOT/"examples"/"generated"
    sources=[ROOT/"examples"/"svg"/"dmd_svg_quickstart.svg",ROOT/"examples"/"svg"/"dmd_svg_reference.svg",ROOT/"tests"/"fixtures"/"m10_generic.svg"]
    plans=[importer.analyze(path) for path in sources]
    geometry={"milestone":"M10.1","unit_policy":"SVG user units and px map 1:1 to DMD units; physical units are document dimensions only","coordinate_policy":"canonical SVG Y-down to DMD Y-up","documents":[{"source":str(path.relative_to(ROOT)),"elements":[region(v) for v in plan.regions]} for path,plan in zip(sources,plans)]}
    semantics={"milestone":"M10.2","precedence":["METADATA","LAYER","COLOR","GEOMETRY","USER","AUTO_FALLBACK"],"palette":{"ROOM":"#4caf50","CORRIDOR":"#2196f3","IGNORE":"#9e9e9e"},"documents":[{"source":str(path.relative_to(ROOT)),"interpretations":[semantic(v) for v in plan.interpretations]} for path,plan in zip(sources,plans)]}
    imports={"milestone":"M10.3","analysis_mutates_project":False,"svg_overlap_directly_performs_csg":False,"documents":[{"source":str(path.relative_to(ROOT)),"elements":len(plan.regions),"rooms":[v.name for v in plan.rooms],"corridors":[v.name for v in plan.corridors],"ambiguous":[v.stable_id for v in plan.ambiguous],"unknown":[v.stable_id for v in plan.unknown],"deck_plans":[{"layout":v.incoming_layout_id,"deck":v.proposed_target_deck,"base_z":v.proposed_base_z,"status":v.resolution_status} for v in plan.deck_plans],"opening_candidates":[v.candidate_id for v in plan.opening_candidates],"blocking_errors":[asdict(v) for v in plan.blocking_issues],"requires_user_review":plan.requires_user_review,"safe_auto_accept":plan.safe_auto_accept} for path,plan in zip(sources,plans)]}
    for name,data in (("dmd_m10_svg_geometry.json",geometry),("dmd_m10_svg_semantics.json",semantics),("dmd_m10_svg_import.json",imports)):
        path=out/name;path.write_text(json.dumps(data,indent=2,default=default)+"\n",encoding="utf-8");print(path)
if __name__=="__main__":main()
