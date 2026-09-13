"""M10 production SVG interpretation and pre-extrusion import planning."""
from __future__ import annotations
from dataclasses import dataclass,field
from enum import Enum
from pathlib import Path
from math import isfinite
import copy,re

from dmd.core.deck_import import DeckAssignmentMode,DeckImportPlanner,IncomingLayout,VerticalPlacementMode
from dmd.core.level import Level
from dmd.core.curve_resolution import AdaptiveCurveResolver,CurveResolutionPolicy
from dmd.core.opening_planning import OpeningIntent,OpeningIntentMode,OpeningPlanner
from dmd.core.corridor_geometry import analyze_corridor_geometry
from dmd.core.footprint import Footprint2D,Point2D
from dmd.importers.svg_footprint_converter import import_svg_to_footprints
from dmd.importers.svg_topology_converter import SVGTopologyConversionOptions
from dmd.importers.svg_curve_adapter import SVGCurveAdapter
from dmd.importers.svg_spatial_semantics import normalize_svg_color
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room
from dmd.objects.solid import Solid

class SvgSemanticType(str,Enum):
    REFERENCE="REFERENCE"; ROOM="ROOM"; CORRIDOR="CORRIDOR"; STRUCTURAL_SOLID="STRUCTURAL_SOLID"; VOID="VOID"; AMBIGUOUS_SPACE="AMBIGUOUS_SPACE"; UNKNOWN="UNKNOWN"; IGNORE="IGNORE"
class SvgSemanticSource(str,Enum):
    METADATA="METADATA"; LAYER="LAYER"; COLOR="COLOR"; GEOMETRY_HIGH_CONFIDENCE="GEOMETRY_HIGH_CONFIDENCE"; GEOMETRY_LOW_CONFIDENCE="GEOMETRY_LOW_CONFIDENCE"; USER="USER"; AUTO_FALLBACK="AUTO_FALLBACK"
class SvgConfidence(str,Enum): HIGH="HIGH"; MEDIUM="MEDIUM"; LOW="LOW"
class SvgShapeState(str,Enum): RESOLVED="RESOLVED"; AMBIGUOUS="AMBIGUOUS"; UNKNOWN="UNKNOWN"; INVALID_FOR_EXTRUSION="INVALID_FOR_EXTRUSION"

@dataclass(frozen=True)
class SvgImportDiagnostic:
    code:str; message:str; severity:str="INFO"; source_id:str|None=None
@dataclass(frozen=True)
class NormalizedRegion2D:
    stable_id:str; source_element_id:str|None; element_type:str; closed:bool; footprint:object|None
    bounds:object|None; area:float; group_path:tuple[str,...]; style:dict[str,str]; metadata:dict[str,str]
    transform:tuple[float,...]; diagnostics:tuple[SvgImportDiagnostic,...]=()
@dataclass(frozen=True)
class SemanticShapeInterpretation:
    stable_id:str; display_name:str; semantic_type:SvgSemanticType; state:SvgShapeState
    source:SvgSemanticSource; confidence:SvgConfidence; deck_hint:str|None; height:float|None
    thickness:float|None; base_z:float|None; region:NormalizedRegion2D
    diagnostics:tuple[SvgImportDiagnostic,...]=()
@dataclass(frozen=True)
class SvgSemanticOverride:
    semantic_type:SvgSemanticType|None=None; display_name:str|None=None; deck_hint:str|None=None
    height:float|None=None; thickness:float|None=None; base_z:float|None=None
@dataclass(frozen=True)
class SvgImportPlan:
    source_file:str; source_identity:str; regions:tuple[NormalizedRegion2D,...]
    interpretations:tuple[SemanticShapeInterpretation,...]; incoming_layouts:tuple[IncomingLayout,...]
    deck_plans:tuple[object,...]; rooms:tuple[Room,...]; corridors:tuple[Corridor,...]; solids:tuple[Solid,...]
    ambiguous:tuple[SemanticShapeInterpretation,...]; unknown:tuple[SemanticShapeInterpretation,...]
    opening_candidates:tuple[object,...]; diagnostics:tuple[SvgImportDiagnostic,...]
    blocking_issues:tuple[SvgImportDiagnostic,...]; requires_user_review:bool; safe_auto_accept:bool

@dataclass(frozen=True)
class CommittedSvgImport:
    source_identity:str; room_names:tuple[str,...]; corridor_names:tuple[str,...]; deck_ids:tuple[str,...]

PALETTE={"#4caf50":SvgSemanticType.ROOM,"#2196f3":SvgSemanticType.CORRIDOR,"#9e9e9e":SvgSemanticType.IGNORE}
TYPE_VALUES={"reference":SvgSemanticType.REFERENCE,"room":SvgSemanticType.ROOM,"corridor":SvgSemanticType.CORRIDOR,"solid":SvgSemanticType.STRUCTURAL_SOLID,"structural_solid":SvgSemanticType.STRUCTURAL_SOLID,"void":SvgSemanticType.VOID,"ignore":SvgSemanticType.IGNORE}

def _walk(document):
    values=list(document.elements)
    def groups(items):
        for group in items:
            values.extend(group.elements); groups(group.groups)
    groups(document.groups); return values
def _effective_styles(document):
    result={id(element):dict(element.attributes) for element in document.elements}
    def visit(groups,parent):
        for group in groups:
            inherited=dict(parent);inherited.update(group.attributes)
            for element in group.elements:
                style=dict(inherited);style.update(element.attributes);result[id(element)]=style
            visit(group.groups,inherited)
    visit(document.groups,{})
    return result
def _area(fp):
    pts=[(v.x,v.y) for v in fp.vertices]
    return abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(pts,pts[1:]+pts[:1]))/2)
def _number(raw,code,source,diagnostics,positive=False):
    if raw is None:return None
    try:value=float(raw)
    except (TypeError,ValueError):value=float("nan")
    if not isfinite(value) or (positive and value<=0):
        diagnostics.append(SvgImportDiagnostic(code,f"Invalid value {raw!r}; profile fallback retained","WARNING",source)); return None
    return value
def _deck(path,metadata):
    raw=metadata.get("data-dmd-deck")
    if raw:return raw if raw.startswith("deck_") else f"deck_{raw.strip()}"
    for name in reversed(path):
        match=re.search(r"(?:dmd[_ -]*)?deck[:_ -]*(\d+)",name,re.I)
        if match:return f"deck_{match.group(1)}"
    return None

class SvgProductionImporter:
    def normalize(self,path):
        # Production import accepts REVIEW_REQUIRED elements into the validated
        # topology converter. Review is not rejection: affine transforms,
        # overlaps, tiny source edges and curves still pass through their normal
        # topology/curve safety paths and retain diagnostics.
        pipeline=import_svg_to_footprints(path,SVGTopologyConversionOptions(allow_review_elements=True)); diagnostics=[]
        if not pipeline.parse_result.ok:
            return (),tuple(SvgImportDiagnostic("INVALID_SVG",v,"ERROR") for v in pipeline.parse_result.errors)
        elements=_walk(pipeline.parse_result.document);styles=_effective_styles(pipeline.parse_result.document);curve_adapter=SVGCurveAdapter.for_document(pipeline.parse_result.document);usage={};capacities={}
        for element in elements:
            try:capacities[id(element)]=max(1,len(curve_adapter.convert_element(element).paths)) if element.tag in {"path","circle","ellipse","rect"} else 1
            except (ValueError,ZeroDivisionError):capacities[id(element)]=1
        regions=[]
        for index,item in enumerate(pipeline.footprints,1):
            element=next((e for e in elements if usage.get(id(e),0)<capacities[id(e)] and ((item.source_svg_element_id and e.id==item.source_svg_element_id) or (not item.source_svg_element_id and e.tag==item.source_svg_element_type and e.group_path==item.source_group_path))),None)
            if element:usage[id(element)]=usage.get(id(element),0)+1
            stable=item.source_svg_element_id or f"svg:{'/'.join(item.source_group_path) or 'root'}:{item.source_svg_element_type}{index:03d}"
            style=dict(styles.get(id(element),element.attributes)) if element else {}
            transform=element.world_transform if element else None
            regions.append(NormalizedRegion2D(stable,item.source_svg_element_id,item.source_svg_element_type,True,item.footprint,item.footprint.bounds,_area(item.footprint),item.source_group_path,style,dict(item.metadata),() if not transform else (transform.a,transform.b,transform.c,transform.d,transform.e,transform.f)))
        for element_index,element in enumerate(elements,1):
            if usage.get(id(element),0)>=capacities[id(element)] or element.tag not in {"path","circle","ellipse","rect"}:continue
            try:parametric=curve_adapter.convert_element(element)
            except (ValueError,ZeroDivisionError):continue
            for subpath,path_value in enumerate(parametric.paths):
                if not path_value.closed:continue
                try:footprint=path_value.evaluate(AdaptiveCurveResolver(CurveResolutionPolicy()))
                except ValueError:continue
                stable=element.id or f"svg:{'/'.join(element.group_path) or 'root'}:{element.tag}:element{element_index:03d}"
                if len(parametric.paths)>1:stable=f"{stable}:subpath{subpath:03d}"
                transform=element.world_transform
                regions.append(NormalizedRegion2D(stable,element.id,element.tag,True,footprint,footprint.bounds,_area(footprint),element.group_path,dict(styles.get(id(element),element.attributes)),dict(element.metadata),(transform.a,transform.b,transform.c,transform.d,transform.e,transform.f)))
            usage[id(element)]=capacities[id(element)]
        open_sources=[]
        for element in elements:
            if element.tag not in {"path","circle","ellipse","rect"}:continue
            try:open_sources.extend(element for path_value in curve_adapter.convert_element(element).paths if not path_value.closed)
            except (ValueError,ZeroDivisionError):pass
        for index,topology in enumerate(pipeline.open_topologies,1):
            source_id=getattr(topology,"source_element_id",None);source_type=getattr(topology,"source_element_type","path");stable=source_id or f"svg:open:{index:03d}"
            points=[Point2D(vertex.x,vertex.y) for vertex in topology.vertices]
            if len(points)<2:continue
            geometry=Footprint2D(points=points,closed=False);element=next((value for value in open_sources if source_id and value.id==source_id),None) or (open_sources[index-1] if index<=len(open_sources) else None);transform=element.world_transform if element else None
            regions.append(NormalizedRegion2D(stable,source_id,source_type,False,geometry,geometry.bounds,0,getattr(topology,"source_group_path",()),dict(styles.get(id(element),element.attributes)) if element else {},dict(getattr(topology,"metadata",{})),() if not transform else (transform.a,transform.b,transform.c,transform.d,transform.e,transform.f)))
        invalid_topologies=[] if not pipeline.footprint_result else pipeline.footprint_result.rejected
        for index,topology in enumerate(invalid_topologies,1):
            source_id=getattr(topology,"source_element_id",None);source_type=getattr(topology,"source_element_type","path")
            stable=source_id or f"svg:invalid:{index:03d}"
            diag=SvgImportDiagnostic("SVG_OPEN_CONTOUR" if not topology.closed else "SVG_INVALID_GEOMETRY","Architectural contour cannot be safely extruded","ERROR",stable)
            regions.append(NormalizedRegion2D(stable,source_id,source_type,False,None,None,0,getattr(topology,"source_group_path",()),{},dict(getattr(topology,"metadata",{})),(),(diag,)))
        represented={region.source_element_id for region in regions if region.source_element_id}
        for element in elements:
            if not element.id or element.id in represented or element.tag not in {"path","polygon","polyline","rect","circle","ellipse"}:continue
            diag=SvgImportDiagnostic("SVG_INVALID_GEOMETRY","SVG geometry was rejected by topology validation and cannot be safely extruded.","ERROR",element.id)
            regions.append(NormalizedRegion2D(element.id,element.id,element.tag,False,None,None,0,element.group_path,dict(styles.get(id(element),element.attributes)),dict(element.metadata),(),(diag,)))
        for warning in pipeline.parse_result.warnings: diagnostics.append(SvgImportDiagnostic("SVG_PARSE_WARNING",warning,"WARNING"))
        if pipeline.topology_result:
            diagnostics.extend(SvgImportDiagnostic(item.code,item.message,"WARNING",item.source_element_id) for item in pipeline.topology_result.warnings)
        return tuple(sorted(regions,key=lambda r:r.stable_id)),tuple(diagnostics)

    def interpret(self,regions,overrides=None):
        overrides=overrides or {}; output=[]
        for index,region in enumerate(regions,1):
            diagnostics=list(region.diagnostics); metadata=region.metadata; semantic=None; source=None; confidence=SvgConfidence.HIGH
            raw=metadata.get("data-dmd-type")
            if raw:
                semantic=TYPE_VALUES.get(raw.strip().lower()); source=SvgSemanticSource.METADATA
                if semantic is None: diagnostics.append(SvgImportDiagnostic("SVG_UNKNOWN_DMD_TYPE",f"Unknown type {raw!r}","WARNING",region.stable_id))
            if region.footprint is None or (region.closed and region.area<=1e-8):
                semantic=SvgSemanticType.REFERENCE;state=SvgShapeState.INVALID_FOR_EXTRUSION;source=source or SvgSemanticSource.AUTO_FALLBACK;confidence=SvgConfidence.LOW
            else:
                # M14.13: only valid DMD metadata or an explicit user override
                # restores intent. Layer names, colors and shape heuristics are visual.
                semantic=semantic or SvgSemanticType.REFERENCE;source=source or SvgSemanticSource.AUTO_FALLBACK;confidence=SvgConfidence.HIGH if source is SvgSemanticSource.METADATA else SvgConfidence.LOW;state=SvgShapeState.RESOLVED
                if not region.closed and semantic in {SvgSemanticType.ROOM,SvgSemanticType.CORRIDOR,SvgSemanticType.VOID}:
                    diagnostics.append(SvgImportDiagnostic(f"SVG_OPEN_{semantic.value}_BLOCKED",f"Open geometry cannot be assigned {semantic.value}.","ERROR",region.stable_id));state=SvgShapeState.INVALID_FOR_EXTRUSION
            height=_number(metadata.get("data-dmd-height"),"SVG_INVALID_DMD_HEIGHT",region.stable_id,diagnostics,True)
            thickness=_number(metadata.get("data-dmd-thickness"),"SVG_INVALID_DMD_THICKNESS",region.stable_id,diagnostics,True)
            base_z=_number(metadata.get("data-dmd-base-z"),"SVG_INVALID_DMD_BASE_Z",region.stable_id,diagnostics)
            name=metadata.get("data-dmd-name") or region.source_element_id or f"{semantic.value.title()} {index:03d}"
            override=overrides.get(region.stable_id)
            if override:
                semantic=override.semantic_type or semantic;name=override.display_name or name;source=SvgSemanticSource.USER
                height=override.height if override.height is not None else height;thickness=override.thickness if override.thickness is not None else thickness;base_z=override.base_z if override.base_z is not None else base_z
            deck_hint=(override.deck_hint if override and override.deck_hint else _deck(region.group_path,metadata))
            output.append(SemanticShapeInterpretation(region.stable_id,name,semantic,state,source,confidence,deck_hint,height,thickness,base_z,region,tuple(diagnostics)))
        return tuple(sorted(output,key=lambda v:v.stable_id))

    @staticmethod
    def _style_fill(style):
        if not style:return None
        match=re.search(r"(?:^|;)\s*fill\s*:\s*([^;]+)",style,re.I);return match.group(1).strip() if match else None

    def analyze(self,path,level=None,overrides=None):
        regions,diagnostics=self.normalize(path); interpretations=self.interpret(regions,overrides)
        scratch=copy.deepcopy(level) if level is not None else Level("svg_import")
        planner=DeckImportPlanner(scratch); layouts=[];plans=[];rooms=[];corridors=[];solids=[];blocking=[]
        for item in interpretations:
            if item.state is SvgShapeState.INVALID_FOR_EXTRUSION: blocking.extend(d for d in item.diagnostics if d.severity=="ERROR");continue
            if not item.region.closed:continue
            layout=IncomingLayout(item.stable_id,(item.region.footprint,),deck_hint=item.deck_hint,clear_height=item.height,structural_thickness=item.thickness,base_z=item.base_z,source=str(path))
            mode=DeckAssignmentMode.EXPLICIT if item.deck_hint else DeckAssignmentMode.AUTO
            plan=planner.analyze(layout,mode,item.deck_hint); committed=planner.commit(layout,plan)
            layouts.append(layout);plans.append(plan); props=committed.region_properties[0]
            common=dict(name=item.display_name,footprint=item.region.footprint,z=committed.base_z,height=props.clear_height,wall_thickness=props.structural_thickness,floor_thickness=props.structural_thickness,ceiling_thickness=props.structural_thickness,deck_id=committed.deck_id)
            if item.semantic_type is SvgSemanticType.ROOM:
                b=item.region.footprint.bounds;points=[(v.x,v.y) for v in item.region.footprint.vertices]
                rectangular=len(points)==4 and all(abs(a[0]-b0[0])<1e-6 or abs(a[1]-b0[1])<1e-6 for a,b0 in zip(points,points[1:]+points[:1]))
                obj=Room(item.display_name,b.min_x,b.min_y,committed.base_z,b.width,b.depth,props.clear_height,wall_thickness=props.structural_thickness,floor_thickness=props.structural_thickness,ceiling_thickness=props.structural_thickness,deck_id=committed.deck_id) if rectangular else Room.from_footprint(**common)
                rooms.append(obj)
            elif item.semantic_type is SvgSemanticType.CORRIDOR:
                b=item.region.footprint.bounds;points=[(v.x,v.y) for v in item.region.footprint.vertices]
                rectangular=len(points)==4 and all(abs(a[0]-b0[0])<1e-6 or abs(a[1]-b0[1])<1e-6 for a,b0 in zip(points,points[1:]+points[:1]))
                if rectangular:
                    orientation="x" if b.width>=b.depth else "y";obj=Corridor(item.display_name,b.min_x,b.min_y,committed.base_z,b.depth if orientation=="x" else b.width,b.width if orientation=="x" else b.depth,props.clear_height,wall_thickness=props.structural_thickness,floor_thickness=props.structural_thickness,ceiling_thickness=props.structural_thickness,orientation=orientation,deck_id=committed.deck_id)
                else:obj=Corridor.from_footprint(**common)
                corridors.append(obj)
            else:
                obj=Solid(item.display_name,item.region.footprint,committed.base_z,props.clear_height,"_emptyname",deck_id=committed.deck_id);solids.append(obj)
        preview=copy.deepcopy(scratch);preview.rooms=list(rooms);preview.corridors=list(corridors);preview.solids=list(solids)
        openings=OpeningPlanner(preview).discover(OpeningIntent("svg_auto",OpeningIntentMode.AUTO)) if rooms or corridors else ()
        ambiguous=tuple(i for i in interpretations if i.semantic_type is SvgSemanticType.AMBIGUOUS_SPACE)
        unknown=tuple(i for i in interpretations if i.semantic_type is SvgSemanticType.UNKNOWN)
        review=bool(ambiguous or unknown or blocking)
        source_identity=str(Path(path).resolve()).lower()
        return SvgImportPlan(str(path),source_identity,regions,interpretations,tuple(layouts),tuple(plans),tuple(rooms),tuple(corridors),tuple(solids),ambiguous,unknown,openings,diagnostics,tuple(blocking),review,not review)

    def commit(self,plan,level):
        if plan.blocking_issues:raise ValueError("SVG_IMPORT_BLOCKED: invalid-for-extrusion geometry")
        if plan.source_identity in level.svg_import_sources:raise ValueError("SVG_DUPLICATE_IMPORT")
        snapshot=copy.deepcopy(level)
        try:
            for deck_plan in plan.deck_plans:
                if deck_plan.proposed_new_deck and not any(d.id==deck_plan.proposed_new_deck.id for d in level.decks):level.add_deck(copy.deepcopy(deck_plan.proposed_new_deck))
            level.rooms.extend(copy.deepcopy(plan.rooms));level.corridors.extend(copy.deepcopy(plan.corridors));level.solids.extend(copy.deepcopy(plan.solids));level.svg_import_sources.append(plan.source_identity)
        except Exception:
            level.__dict__.clear();level.__dict__.update(snapshot.__dict__);raise
        return CommittedSvgImport(plan.source_identity,tuple(r.name for r in plan.rooms),tuple(c.name for c in plan.corridors),tuple(d.id for d in level.decks))
