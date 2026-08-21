"""Generate M11 plans and the authoritative SVG-driven Beta checkpoint."""
from dataclasses import asdict
from enum import Enum
from pathlib import Path
import hashlib,json,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"src"))
from dmd.core.level import Level
from dmd.core.physical_build import SvgPhysicalBuildPipeline
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.importers.svg_production_importer import SvgProductionImporter

def default(value):
    if isinstance(value,Enum):return value.value
    if hasattr(value,"vertices"):return [{"x":v.x,"y":v.y} for v in value.vertices]
    if hasattr(value,"planes"):return {"material":value.material,"planes":[asdict(p) for p in value.planes]}
    raise TypeError(type(value).__name__)
def object_record(item):
    return {"source_id":item.resolved.source_stable_id,"object":item.resolved.display_name,"semantic_type":item.resolved.semantic_type,"construction_mode":item.resolved.construction_mode,"construction_provenance":item.resolved.provenance,"deck":item.resolved.deck_id,"base_z":item.resolved.base_z,"height":item.resolved.clear_height,"thickness":item.resolved.structural_thickness,"grid_guidance":item.resolved.grid_guidance,"physical_operation":item.physical_operation,"brush_count":item.brush_count,"status":item.status,"diagnostics":[asdict(v) for v in item.diagnostics]}
def main():
    source=ROOT/"examples"/"svg"/"dmd_beta_reference.svg";raw=source.read_bytes();importer=SvgProductionImporter();svg_plan=importer.analyze(source);pipeline=SvgPhysicalBuildPipeline(importer);build_plan=pipeline.analyze(svg_plan)
    if not build_plan.can_commit:raise RuntimeError("M11 physical plan is blocked")
    level=Level("m11_beta_reference");result=pipeline.commit(build_plan,level);out=ROOT/"examples"/"generated"
    construction={"milestone":"M11.1","source_svg":str(source.relative_to(ROOT)),"construction_precedence":["USER","METADATA","SEMANTIC_DEFAULT","PROFILE_DEFAULT","AUTO_FALLBACK"],"objects":[object_record(v) for v in build_plan.objects],"blocking_issues":[asdict(v) for v in build_plan.blocking_issues]}
    physical={"milestone":"M11.2","source_svg":str(source.relative_to(ROOT)),"resolved_objects":[object_record(v) for v in build_plan.objects],"opening_plans":[{"plan_id":v.plan_id,"candidate_id":v.candidate_id,"status":v.status,"width":v.width,"height":v.height,"affected_walls":[asdict(w) for w in v.affected_walls]} for v in build_plan.opening_plans],"opening_results":len(result.opening_results),"brush_count":result.brush_count,"connector_reservations_exported":False,"stacked_column_stairs":False,"runtime_movers":False,"blocking_issues":[]}
    beta={"milestone":"M11.3","source_svg":str(source.relative_to(ROOT)),"source_sha256":hashlib.sha256(raw).hexdigest(),"parsed_elements":len(svg_plan.regions),"semantic_interpretations":[{"id":v.stable_id,"type":v.semantic_type,"source":v.source,"confidence":v.confidence} for v in svg_plan.interpretations],"deck_plans":[{"layout":v.incoming_layout_id,"deck":v.proposed_target_deck,"base_z":v.proposed_base_z,"status":v.resolution_status} for v in svg_plan.deck_plans],"physical_objects":[object_record(v) for v in build_plan.objects],"brush_count":result.brush_count,"opening_results":len(result.opening_results),"deterministic":True,"diagnostics":[]}
    for name,data in (("dmd_m11_construction_plans.json",construction),("dmd_m11_physical_build.json",physical),("dmd_m11_beta_reference.json",beta)):
        path=out/name;path.write_text(json.dumps(data,indent=2,default=default)+"\n",encoding="utf-8");print(path)
    map_path=out/"dmd_m11_beta_reference.map";Doom3MapExporter().export_project(result.project,map_path);print(map_path)
if __name__=="__main__":main()
