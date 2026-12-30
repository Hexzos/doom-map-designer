"""M8.5 source-independent pre-extrusion Deck import planning."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite

from dmd.core.deck_region import DeckRegion
from dmd.core.deck_spatial import XYRelation
from dmd.core.footprint import Footprint2D


class DeckAssignmentMode(str, Enum):
    EXPLICIT = "EXPLICIT"
    AUTO = "AUTO"


class VerticalPlacementMode(str, Enum):
    KEEP_EXISTING = "KEEP_EXISTING"
    AUTO_ABOVE = "AUTO_ABOVE"
    AUTO_BELOW = "AUTO_BELOW"
    CUSTOM_Z = "CUSTOM_Z"


class ImportResolutionStatus(str, Enum):
    RESOLVED = "RESOLVED"
    AMBIGUOUS = "AMBIGUOUS"
    BLOCKED = "BLOCKED"


class DecisionProvenance(str, Enum):
    EXPLICIT = "EXPLICIT"
    METADATA = "METADATA"
    LAYER = "LAYER"
    COLOR = "COLOR"
    USER = "USER"
    AUTO_HIGH_CONFIDENCE = "AUTO_HIGH_CONFIDENCE"
    AUTO_FALLBACK = "AUTO_FALLBACK"


@dataclass(frozen=True)
class LayoutBounds2D:
    min_x: float
    max_x: float
    min_y: float
    max_y: float

    @property
    def width(self): return self.max_x-self.min_x
    @property
    def depth(self): return self.max_y-self.min_y


@dataclass(frozen=True)
class StructuralBounds:
    min_x: float
    max_x: float
    min_y: float
    max_y: float
    min_z: float
    max_z: float


@dataclass(frozen=True)
class IncomingLayout:
    id: str
    regions: tuple[Footprint2D, ...]
    deck_hint: str | None = None
    vertical_placement_hint: VerticalPlacementMode | None = None
    clear_height: float | None = None
    structural_thickness: float | None = None
    base_z: float | None = None
    provenance: DecisionProvenance | None = None
    source: str | None = None
    region_properties: tuple["IncomingRegionProperties | None", ...] = ()

    def __post_init__(self):
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError("IncomingLayout ID must not be empty")
        if not self.regions:
            raise ValueError("IncomingLayout requires at least one 2D region")
        if any(not isinstance(region, Footprint2D) or not region.closed or len(region.vertices) < 3
               for region in self.regions):
            raise ValueError("IncomingLayout regions must be closed Footprint2D values")
        if self.region_properties and len(self.region_properties) != len(self.regions):
            raise ValueError("IncomingLayout region_properties must match regions")
        for name in ("clear_height", "structural_thickness"):
            value = getattr(self, name)
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))
                                      or not isfinite(value) or value <= 0):
                raise ValueError(f"IncomingLayout {name} must be positive and finite")
        if self.base_z is not None and (isinstance(self.base_z, bool) or
                not isinstance(self.base_z, (int, float)) or not isfinite(self.base_z)):
            raise ValueError("IncomingLayout base_z must be finite")

    @property
    def bounds(self) -> LayoutBounds2D:
        values = [region.bounds for region in self.regions]
        return LayoutBounds2D(min(b.min_x for b in values), max(b.max_x for b in values),
                              min(b.min_y for b in values), max(b.max_y for b in values))


@dataclass(frozen=True)
class DeckImportDiagnostic:
    code: str
    message: str
    severity: str = "INFO"


@dataclass(frozen=True)
class IncomingRegionProperties:
    clear_height: float | None = None
    structural_thickness: float | None = None


@dataclass(frozen=True)
class ResolvedRegionProperties:
    region_index: int
    clear_height: float
    clear_height_source: str
    structural_thickness: float
    thickness_source: str


@dataclass(frozen=True)
class LayoutXYRelationship:
    existing_layout_id: str
    deck_id: str
    relation: XYRelation
    broad_phase_overlap: bool
    narrow_phase_overlap: bool = False
    conflict_interpretation: str = "NO_CONFLICT"


@dataclass(frozen=True)
class CommittedIncomingLayout:
    layout: IncomingLayout
    deck_id: str
    base_z: float
    clear_height: float
    structural_thickness: float
    structural_bounds: StructuralBounds
    region_properties: tuple[ResolvedRegionProperties, ...] = ()


@dataclass(frozen=True)
class DeckImportPlan:
    incoming_layout_id: str
    assignment_mode: DeckAssignmentMode
    requested_deck: str | None
    proposed_target_deck: str | None
    target_deck_exists: bool
    proposed_new_deck: DeckRegion | None
    xy_relationships: tuple[LayoutXYRelationship, ...]
    relevant_conflicting_regions: tuple[str, ...]
    vertical_placement_required: bool
    vertical_placement_mode: VerticalPlacementMode
    proposed_base_z: float | None
    resolved_clear_height: float | None
    resolved_thickness: float | None
    structural_bounds: StructuralBounds | None
    decision_provenance: DecisionProvenance
    resolution_reason: str
    diagnostics: tuple[DeckImportDiagnostic, ...]
    resolution_status: ImportResolutionStatus
    requires_user_review: bool
    property_resolution: tuple[ResolvedRegionProperties, ...] = ()

    @property
    def can_commit(self): return self.resolution_status is ImportResolutionStatus.RESOLVED


def normal_deck_id(number: int) -> str:
    if isinstance(number, bool) or not isinstance(number, int) or number <= 0:
        raise ValueError("Deck number must be a positive integer")
    return f"deck_{number}"


def _valid_deck_id(value) -> bool:
    return isinstance(value, str) and bool(value.strip()) and not any(ch.isspace() for ch in value)


def _xy_relation(a: LayoutBounds2D, b: LayoutBounds2D) -> XYRelation:
    tolerance = 1e-6
    dx=min(a.max_x,b.max_x)-max(a.min_x,b.min_x); dy=min(a.max_y,b.max_y)-max(a.min_y,b.min_y)
    if dx < -tolerance or dy < -tolerance: return XYRelation.NONE
    if dx <= tolerance or dy <= tolerance: return XYRelation.TOUCHING
    same=all(abs(x-y)<=tolerance for x,y in ((a.min_x,b.min_x),(a.max_x,b.max_x),(a.min_y,b.min_y),(a.max_y,b.max_y)))
    contains=((a.min_x<=b.min_x+tolerance and a.max_x>=b.max_x-tolerance and a.min_y<=b.min_y+tolerance and a.max_y>=b.max_y-tolerance) or
              (b.min_x<=a.min_x+tolerance and b.max_x>=a.max_x-tolerance and b.min_y<=a.min_y+tolerance and b.max_y>=a.max_y-tolerance))
    return XYRelation.IDENTICAL_OR_NEAR_IDENTICAL if same else XYRelation.CONTAINED if contains else XYRelation.PARTIAL


def _point_in_polygon(point, region: Footprint2D, *, strict=True) -> bool:
    x,y=point; vertices=[(v.x,v.y) for v in region.vertices]; inside=False
    for (x1,y1),(x2,y2) in zip(vertices,vertices[1:]+vertices[:1]):
        cross=(x-x1)*(y2-y1)-(y-y1)*(x2-x1)
        if abs(cross)<=1e-9 and min(x1,x2)-1e-9<=x<=max(x1,x2)+1e-9 and min(y1,y2)-1e-9<=y<=max(y1,y2)+1e-9:
            return not strict
        if (y1>y)!=(y2>y):
            at_x=(x2-x1)*(y-y1)/(y2-y1)+x1
            if x<at_x: inside=not inside
    return inside


def _proper_segment_cross(a,b,c,d) -> bool:
    def orient(p,q,r): return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
    o1,o2,o3,o4=orient(a,b,c),orient(a,b,d),orient(c,d,a),orient(c,d,b)
    return ((o1>1e-9 and o2<-1e-9) or (o1<-1e-9 and o2>1e-9)) and ((o3>1e-9 and o4<-1e-9) or (o3<-1e-9 and o4>1e-9))


def regions_overlap(a: Footprint2D, b: Footprint2D) -> bool:
    """Positive-area polygon overlap; boundary-only contact is not conflict."""
    av=[(v.x,v.y) for v in a.vertices]; bv=[(v.x,v.y) for v in b.vertices]
    if any(_proper_segment_cross(p,q,r,s) for p,q in zip(av,av[1:]+av[:1])
           for r,s in zip(bv,bv[1:]+bv[:1])): return True
    samples_a=[*av,(sum(x for x,_ in av)/len(av),sum(y for _,y in av)/len(av))]
    samples_b=[*bv,(sum(x for x,_ in bv)/len(bv),sum(y for _,y in bv)/len(bv))]
    return any(_point_in_polygon(point,b,strict=True) for point in samples_a) or any(
        _point_in_polygon(point,a,strict=True) for point in samples_b)


def layouts_overlap(a: IncomingLayout, b: IncomingLayout) -> bool:
    return any(regions_overlap(left,right) for left in a.regions for right in b.regions)


class DeckImportPlanner:
    def __init__(self, level, *, default_clear_height: float = 160, default_thickness: float = 16,
                 deck_properties: dict[str, IncomingRegionProperties] | None = None):
        self.level = level
        self.default_clear_height = float(default_clear_height)
        self.default_thickness = float(default_thickness)
        self.deck_properties = dict(deck_properties or {})

    def resolve_properties(self, layout: IncomingLayout, deck_id: str | None) -> tuple[ResolvedRegionProperties, ...]:
        deck_values=self.deck_properties.get(deck_id or "",IncomingRegionProperties())
        output=[]
        for index in range(len(layout.regions)):
            local=layout.region_properties[index] if layout.region_properties else None
            if local and local.clear_height is not None: clear,clear_source=local.clear_height,"OBJECT"
            elif layout.clear_height is not None: clear,clear_source=layout.clear_height,"LAYOUT"
            elif deck_values.clear_height is not None: clear,clear_source=deck_values.clear_height,"DECK"
            else: clear,clear_source=self.default_clear_height,"AUTHORING_PROFILE"
            if local and local.structural_thickness is not None: thickness,thickness_source=local.structural_thickness,"OBJECT"
            elif layout.structural_thickness is not None: thickness,thickness_source=layout.structural_thickness,"LAYOUT"
            elif deck_values.structural_thickness is not None: thickness,thickness_source=deck_values.structural_thickness,"DECK"
            else: thickness,thickness_source=self.default_thickness,"AUTHORING_PROFILE"
            for value,name in ((clear,"clear_height"),(thickness,"structural_thickness")):
                if isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value) or value<=0:
                    raise ValueError(f"Resolved {name} must be positive and finite")
            output.append(ResolvedRegionProperties(index,float(clear),clear_source,float(thickness),thickness_source))
        return tuple(output)

    def _next_deck(self):
        used = {deck.id for deck in self.level.decks}
        number = 1
        while normal_deck_id(number) in used: number += 1
        return DeckRegion(normal_deck_id(number), f"Deck {number}")

    def analyze(self, layout: IncomingLayout, mode: DeckAssignmentMode,
                requested_deck: str | None = None,
                placement_mode: VerticalPlacementMode | None = None,
                custom_z: float | None = None) -> DeckImportPlan:
        decks = tuple(self.level.decks); existing_ids = {deck.id for deck in decks}
        diagnostics=[]; relationships=[]
        for committed in sorted(self.level.incoming_layouts, key=lambda item: item.layout.id):
            relation=_xy_relation(layout.bounds, committed.layout.bounds)
            broad=relation is not XYRelation.NONE
            narrow=broad and layouts_overlap(layout,committed.layout)
            relationships.append(LayoutXYRelationship(committed.layout.id,committed.deck_id,relation,broad,narrow,
                                                        "POTENTIAL_CONFLICT" if broad and not narrow else
                                                        "VERTICAL_CONFLICT" if narrow else "NO_CONFLICT"))
        conflicts=tuple(item.existing_layout_id for item in relationships
                        if item.narrow_phase_overlap)
        status=ImportResolutionStatus.RESOLVED; review=False
        if not isinstance(mode,DeckAssignmentMode):
            raise ValueError("Unknown Deck assignment mode")
        if mode is DeckAssignmentMode.EXPLICIT:
            target=requested_deck or layout.deck_hint
            if not _valid_deck_id(target):
                target=None; status=ImportResolutionStatus.BLOCKED; reason="INVALID_DECK_REFERENCE"
                diagnostics.append(DeckImportDiagnostic("DECK_IMPORT_BLOCKED","Explicit Deck reference is invalid","ERROR"))
                new=None; exists=False
            else:
                exists=target in existing_ids; new=None if exists else DeckRegion(target,target.replace("_"," ").title())
                reason="EXPLICIT_EXISTING_DECK" if exists else "EXPLICIT_NEW_DECK"
                diagnostics.append(DeckImportDiagnostic("DECK_EXPLICIT_ASSIGNED",f"Explicitly assigned to {target}"))
            provenance=layout.provenance or DecisionProvenance.EXPLICIT
        elif not decks:
            new=self._next_deck(); target=new.id; exists=False; reason="EMPTY_PROJECT_DEFAULT"
            provenance=DecisionProvenance.AUTO_HIGH_CONFIDENCE
            diagnostics.append(DeckImportDiagnostic("DECK_AUTO_ASSIGNED","Empty project defaults to Deck 1"))
        elif layout.deck_hint and _valid_deck_id(layout.deck_hint):
            target=layout.deck_hint; exists=target in existing_ids
            new=None if exists else DeckRegion(target,target.replace("_"," ").title())
            reason="VALID_LAYOUT_DECK_HINT"; provenance=layout.provenance or DecisionProvenance.METADATA
            diagnostics.append(DeckImportDiagnostic("DECK_AUTO_ASSIGNED",f"Layout hint selected {target}"))
        elif not conflicts:
            target=decks[0].id; exists=True; new=None; reason="NON_CONFLICTING_SAME_DECK_EXTENSION"
            provenance=DecisionProvenance.AUTO_HIGH_CONFIDENCE
            diagnostics.append(DeckImportDiagnostic("DECK_EXISTING_EXTENDED",f"Extending {target} with a local group"))
        else:
            new=self._next_deck(); target=new.id; exists=False; reason="XY_CONFLICT_NEW_DECK"
            provenance=DecisionProvenance.AUTO_FALLBACK; review=True
            diagnostics.extend((DeckImportDiagnostic("DECK_XY_CONFLICT","Incoming bounds overlap committed architecture"),
                                DeckImportDiagnostic("DECK_NEW_REQUIRED",f"Proposed {target} for vertical placement")))
        property_resolution=self.resolve_properties(layout,target)
        clear=max(item.clear_height for item in property_resolution)
        thickness=max(item.structural_thickness for item in property_resolution)
        vertical_required=bool(conflicts)
        placement=placement_mode or layout.vertical_placement_hint or (VerticalPlacementMode.AUTO_ABOVE if conflicts else VerticalPlacementMode.KEEP_EXISTING)
        explicit_z=custom_z if custom_z is not None else layout.base_z
        if explicit_z is not None:
            if isinstance(explicit_z,bool) or not isinstance(explicit_z,(int,float)) or not isfinite(explicit_z):
                status=ImportResolutionStatus.BLOCKED; base=None
                diagnostics.append(DeckImportDiagnostic("DECK_IMPORT_BLOCKED","Custom Z must be finite","ERROR"))
            else: base=float(explicit_z)
            placement=VerticalPlacementMode.CUSTOM_Z
        elif conflicts:
            relevant=[item for item in self.level.incoming_layouts if item.layout.id in conflicts]
            if placement is VerticalPlacementMode.AUTO_ABOVE:
                base=max(item.structural_bounds.max_z for item in relevant)+thickness
                reason="DIRECT_STACK_ABOVE"; diagnostics.append(DeckImportDiagnostic("DECK_AUTO_ABOVE","Placed above local conflicts"))
            elif placement is VerticalPlacementMode.AUTO_BELOW:
                base=min(item.structural_bounds.min_z for item in relevant)-clear-thickness
                reason="DIRECT_STACK_BELOW"; diagnostics.append(DeckImportDiagnostic("DECK_AUTO_BELOW","Placed below local conflicts"))
            else:
                base=None; status=ImportResolutionStatus.BLOCKED
                diagnostics.append(DeckImportDiagnostic("DECK_IMPORT_BLOCKED","XY conflict requires vertical placement","ERROR"))
        elif exists:
            deck=next(deck for deck in decks if deck.id==target)
            # Native projects use Deck.base_z while legacy planning levels may
            # still carry DeckRegion.reference_z. Both are authoritative deck
            # state; neither SVG XY nor its normalization participates here.
            base=float(getattr(deck,"base_z",getattr(deck,"reference_z",0)) or 0)
        else: base=0.0
        bounds=None if status is ImportResolutionStatus.BLOCKED or base is None else StructuralBounds(
            layout.bounds.min_x,layout.bounds.max_x,layout.bounds.min_y,layout.bounds.max_y,
            base-thickness,base+clear+thickness)
        if bounds is not None and conflicts and placement is VerticalPlacementMode.CUSTOM_Z:
            relevant=[item for item in self.level.incoming_layouts if item.layout.id in conflicts]
            if any(min(bounds.max_z,item.structural_bounds.max_z)-max(bounds.min_z,item.structural_bounds.min_z)>1e-6
                   for item in relevant):
                status=ImportResolutionStatus.BLOCKED; bounds=None
                diagnostics.append(DeckImportDiagnostic("DECK_IMPORT_BLOCKED","Custom Z leaves an unresolved structural collision","ERROR"))
            else:
                reason="CUSTOM_Z"; diagnostics.append(DeckImportDiagnostic("DECK_CUSTOM_Z","Using explicit custom Base Z"))
        return DeckImportPlan(layout.id,mode,requested_deck,target,exists,new,tuple(relationships),conflicts,
                              vertical_required,placement,None if bounds is None else base,clear,thickness,bounds,
                              provenance,reason,tuple(diagnostics),status,review,property_resolution)

    def commit(self, layout: IncomingLayout, plan: DeckImportPlan) -> CommittedIncomingLayout:
        if plan.incoming_layout_id != layout.id:
            raise ValueError("DeckImportPlan belongs to a different IncomingLayout")
        if not plan.can_commit or plan.structural_bounds is None or plan.proposed_target_deck is None:
            raise ValueError("DECK_IMPORT_BLOCKED: plan cannot be committed")
        if any(item.layout.id == layout.id for item in self.level.incoming_layouts):
            raise ValueError(f"IncomingLayout already committed: {layout.id}")
        if plan.proposed_new_deck is not None: self.level.add_deck(plan.proposed_new_deck)
        committed=CommittedIncomingLayout(layout,plan.proposed_target_deck,plan.proposed_base_z,
                                          plan.resolved_clear_height,plan.resolved_thickness,plan.structural_bounds,
                                          plan.property_resolution)
        self.level.incoming_layouts.append(committed)
        return committed

    def accept_safe(self, layout: IncomingLayout, plan: DeckImportPlan):
        return self.commit(layout,plan)

    def materialize(self, committed: CommittedIncomingLayout, *, material: str = "_emptyname"):
        """Explicitly hand an approved layout to the existing Solid extrusion path."""
        from dmd.objects.solid import Solid
        solids=[]
        for index,region in enumerate(committed.layout.regions):
            values=committed.region_properties[index]
            bottom=committed.base_z-values.structural_thickness
            solids.append(Solid(f"{committed.layout.id}_{index}",region,bottom,
                                values.clear_height+2*values.structural_thickness,
                                material,deck_id=committed.deck_id))
        return solids
