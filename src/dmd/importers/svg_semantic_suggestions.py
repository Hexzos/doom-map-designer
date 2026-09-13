"""Non-authoritative M14.13 semantic suggestions for complex SVG review."""
from dataclasses import dataclass
from enum import Enum

class SuggestedSemantic(str,Enum):
    ROOM="ROOM";SOLID="SOLID";REFERENCE="REFERENCE"

@dataclass(frozen=True)
class SemanticSuggestion:
    source_id:str;suggested_type:SuggestedSemantic;confidence:str;reason:str
    closed:bool;vertex_count:int;area:float;bounds:tuple[float,float,float,float]

def _fill(region):
    value=region.style.get("fill")
    if value is None:
        style=str(region.style.get("style") or "")
        for field in style.split(";"):
            if field.strip().lower().startswith("fill:"):value=field.split(":",1)[1].strip();break
    return str(value or "").strip().lower()
def _canvas_background(region,all_regions):
    if region.element_type!="rect" or len(region.footprint.vertices)!=4:return False
    b=region.bounds;max_x=max(r.bounds.max_x for r in all_regions if r.bounds);max_y=max(r.bounds.max_y for r in all_regions if r.bounds)
    return abs(b.min_x)<=1e-7 and abs(b.min_y)<=1e-7 and abs(b.max_x-max_x)<=1e-7 and abs(b.max_y-max_y)<=1e-7 and _fill(region) in {"white","#fff","#ffffff","rgb(255,255,255)"}

class SvgSemanticSuggestionService:
    """Suggest review labels without changing authoritative semantic state."""
    def analyze(self,regions):
        valid=[r for r in regions if r.footprint is not None]
        backgrounds={r.stable_id for r in valid if _canvas_background(r,valid)}
        filled=[r for r in valid if r.stable_id not in backgrounds and r.closed and r.area>0 and _fill(r) not in {"","none","transparent"}]
        largest=max((r.area for r in filled),default=0);output=[]
        for region in valid:
            bounds=(region.bounds.min_x,region.bounds.min_y,region.bounds.max_x,region.bounds.max_y);fill=_fill(region);vertices=len(region.footprint.vertices)
            if region.stable_id in backgrounds:
                kind,confidence,reason=SuggestedSemantic.REFERENCE,"HIGH","Full-view white canvas/background; non-constructive presentation geometry."
            elif region.closed and largest and region.area>=largest*.5 and fill not in {"","none","transparent"}:
                kind,confidence,reason=SuggestedSemantic.ROOM,"HIGH","Largest filled closed architectural envelope; review as the containing Room."
            elif fill in {"none","transparent"}:
                kind,confidence,reason=SuggestedSemantic.SOLID,"MEDIUM","Stroke-only division/path; review as Solid wall geometry, not as a separate Room."
            elif region.closed and region.area>0:
                kind,confidence,reason=SuggestedSemantic.SOLID,"LOW","Closed filled detail inside the envelope; review as occupied Solid or leave Reference."
            else:
                kind,confidence,reason=SuggestedSemantic.REFERENCE,"LOW","No safe construction intent can be suggested."
            output.append(SemanticSuggestion(region.stable_id,kind,confidence,reason,region.closed,vertices,region.area,bounds))
        return tuple(sorted(output,key=lambda item:item.source_id))
