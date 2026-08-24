"""M10/M11 adapter for persistent SVG Import Sessions."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import copy
import re

from dmd.core.deck_import import (
    CommittedIncomingLayout, IncomingLayout, ResolvedRegionProperties,
    StructuralBounds,
)
from dmd.core.deck_region import DeckRegion
from dmd.core.footprint import Footprint2D, Point2D
from dmd.core.level import Level
from dmd.core.physical_build import ConstructionMode, SvgPhysicalBuildPipeline
from dmd.importers.svg_production_importer import SvgProductionImporter
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room
from dmd.objects.solid import Solid
from dmd.project.model import (
    AssemblyPreview, DMDProject, ImportSession, ImportState, PhysicalObject,
    SemanticObject, SourceRecord, SourceType, new_id,
)


class SvgProjectImportService:
    """Keeps native persistence distinct from SVG interchange import."""

    def __init__(self, importer: SvgProductionImporter | None = None, *, id_factory=new_id):
        self.importer = importer or SvgProductionImporter()
        self.pipeline = SvgPhysicalBuildPipeline(self.importer)
        self._plans: dict[str, object] = {}
        self._id_factory = id_factory

    def import_svg(self, project: DMDProject, path: str | Path, *,
                   explicit_instance: bool = False, overrides=None,
                   source_reference: str | None = None,
                   source_identity: str | None = None) -> ImportSession:
        source_path = Path(path)
        source_identity = source_identity or str(source_path.resolve()).lower()
        content_hash = sha256(source_path.read_bytes()).hexdigest()
        matching = next((item for item in project.sources
                         if item.metadata.get("source_identity") == source_identity), None)
        committed_for_source = [item for item in project.imports
                                if matching and item.source_id == matching.id and item.frozen]
        if committed_for_source and not explicit_instance:
            raise ValueError("SVG_DUPLICATE_IMPORT_SESSION")
        source = matching or SourceRecord(
            self._id_factory("source"), SourceType.SVG,
            source_reference or str(source_path), source_path.name,
            f"sha256:{content_hash}", {"source_identity": source_identity})
        if matching is None: project.add_source(source)
        session = ImportSession(self._id_factory("import"), source.id,
            explicit_instance=explicit_instance, provenance={"source_identity": source_identity})
        project.imports.append(session)
        level = self._analysis_level(project)
        plan = self.importer.analyze(source_path, level, overrides)
        self._resolve(project, session, plan)
        self._plans[session.id] = plan
        return session

    def preview(self, project: DMDProject, import_id: str) -> AssemblyPreview:
        plan = self._plan(project, import_id)
        physical_plan = self.pipeline.analyze(plan)
        def build(_project, session):
            conflicts = tuple(sorted({relationship.existing_layout_id
                for deck_plan in plan.deck_plans for relationship in deck_plan.xy_relationships
                if relationship.narrow_phase_overlap}))
            diagnostics = tuple(item.code for item in physical_plan.diagnostics)
            return AssemblyPreview(session.id, len(physical_plan.objects),
                                   physical_plan.brush_count, conflicts, diagnostics)
        return project.preview(import_id, build)

    def commit(self, project: DMDProject, import_id: str) -> tuple[PhysicalObject, ...]:
        plan = self._plan(project, import_id)
        physical_plan = self.pipeline.analyze(plan)
        if not physical_plan.can_commit: raise ValueError("PHYSICAL_BUILD_BLOCKED")
        def build(staged: DMDProject, session: ImportSession):
            level = self._physical_level(staged, exclude_import=session.id)
            self.pipeline.commit(physical_plan, level)
            by_source = {item.source_object_id:item for item in staged.semantic_world.objects
                         if item.id in session.semantic_object_ids}
            generated=[]
            for planned in physical_plan.objects:
                resolved=planned.resolved;semantic=by_source[resolved.source_stable_id]
                obj=next(item for item in level.iter_architectural_objects()
                         if item.name == resolved.display_name)
                safe=re.sub(r"[^A-Za-z0-9_.:-]","_",semantic.id)
                generated.append(PhysicalObject(
                    f"physical:{session.id.split(':',1)[-1]}:{safe}",
                    resolved.display_name, "BRUSH_GROUP",
                    tuple(copy.deepcopy(obj.generate_brushes(level))), semantic.id,
                    session.id, {"construction":resolved.construction_mode.value,
                                 "material":getattr(obj,"material","_emptyname")}))
            staged.physical_world.openings.extend(self._opening_records(level, session.id))
            return generated
        return project.transactional_commit(import_id, build)

    def _plan(self, project, import_id):
        if import_id in self._plans: return self._plans[import_id]
        session=project.get_import(import_id);source=next(item for item in project.sources if item.id==session.source_id)
        if not source.is_available(project.document_path): raise ValueError("SVG_SOURCE_UNAVAILABLE_FOR_PREVIEW")
        plan=self.importer.analyze(self._source_path(source,project),self._analysis_level(project, import_id))
        self._plans[import_id]=plan;return plan

    @staticmethod
    def _source_path(source,project):
        path=Path(source.path)
        return path if path.is_absolute() or not project.document_path else Path(project.document_path).parent/path

    def _resolve(self, project, session, plan):
        deck_by_id={item.id:item for item in project.decks}
        for deck_plan in plan.deck_plans:
            deck=deck_plan.proposed_new_deck
            if deck and deck.id not in deck_by_id:
                project.add_deck(copy.deepcopy(deck));deck_by_id[deck.id]=deck
        interpretations={item.stable_id:item for item in plan.interpretations}
        planned={item.resolved.source_stable_id:item for item in self.pipeline.analyze(plan).objects}
        for layout,deck_plan in zip(plan.incoming_layouts,plan.deck_plans):
            item=interpretations[layout.id];physical=planned[layout.id].resolved
            semantic=SemanticObject(self._id_factory("semantic"),item.display_name,item.semantic_type.value,
                deck_plan.proposed_target_deck,session.source_id,item.stable_id,
                tuple((vertex.x,vertex.y) for vertex in item.region.footprint.vertices),
                physical.base_z,physical.clear_height,physical.structural_thickness,
                physical.construction_mode.value,properties={"semantic_source":item.source.value,
                "confidence":item.confidence.value,"authoring_revision":1,"geometry_revision":1,
                "geometry_closed":True,"import_session_id":session.id})
            project.semantic_world.objects.append(semantic);session.semantic_object_ids.append(semantic.id)
        session.decisions={"safe_auto_accept":plan.safe_auto_accept,"requires_user_review":plan.requires_user_review,
            "objects":[{"semantic_id":item.id,"deck_id":item.deck_id,"base_z":item.base_z,
                        "height":item.height,"thickness":item.thickness,"construction":item.construction}
                       for item in project.semantic_world.objects if item.id in session.semantic_object_ids]}
        by_name={item.name:item.id for item in project.semantic_world.objects if item.id in session.semantic_object_ids}
        for candidate in plan.opening_candidates:
            source_id,target_id=by_name.get(candidate.source_region),by_name.get(candidate.target_region)
            if source_id and target_id and candidate.relationship.value=="TOUCHING" and candidate.affected_walls:
                project.semantic_world.relationships.append({"id":candidate.candidate_id,"kind":"OPENING_BOUNDARY","source_id":source_id,"target_id":target_id,"source_name":candidate.source_region,"target_name":candidate.target_region,"relationship":candidate.relationship.value})
        session.advance(ImportState.RESOLVED)

    def _analysis_level(self, project, exclude_import=None):
        level=self._physical_level(project, exclude_import)
        excluded=set(project.get_import(exclude_import).semantic_object_ids) if exclude_import else set()
        for item in project.semantic_world.objects:
            if item.id in excluded: continue
            footprint=self._footprint(item)
            layout=IncomingLayout(item.id,(footprint,),deck_hint=item.deck_id,
                clear_height=item.height,structural_thickness=item.thickness,
                base_z=item.base_z,source=item.source_id)
            bounds=footprint.bounds
            props=(ResolvedRegionProperties(0,item.height,"PROJECT",item.thickness,"PROJECT"),)
            level.incoming_layouts.append(CommittedIncomingLayout(layout,item.deck_id,item.base_z,
                item.height,item.thickness,StructuralBounds(bounds.min_x,bounds.max_x,bounds.min_y,
                bounds.max_y,item.base_z-item.thickness,item.base_z+item.height+item.thickness),props))
        return level

    def _physical_level(self, project, exclude_import=None):
        level=Level("native_project",decks=copy.deepcopy(project.decks))
        excluded=set(project.get_import(exclude_import).semantic_object_ids) if exclude_import else set()
        for item in project.semantic_world.objects:
            if item.id in excluded: continue
            obj=self._semantic_object(item)
            if isinstance(obj,Room):level.rooms.append(obj)
            elif isinstance(obj,Corridor):level.corridors.append(obj)
            else:level.solids.append(obj)
        return level

    @staticmethod
    def _footprint(item):
        return Footprint2D(points=[Point2D(x,y) for x,y in item.footprint])

    def _semantic_object(self,item):
        footprint=self._footprint(item);common=dict(name=item.name,footprint=footprint,z=item.base_z,
            height=item.height,deck_id=item.deck_id)
        material=item.properties.get("material","_emptyname")
        if item.kind=="ROOM":return Room.from_footprint(**common,wall_thickness=item.thickness,
            floor_thickness=item.thickness,ceiling_thickness=item.thickness,material=material)
        if item.kind=="CORRIDOR":return Corridor.from_footprint(**common,wall_thickness=item.thickness,
            floor_thickness=item.thickness,ceiling_thickness=item.thickness,material=material)
        return Solid(**common,material=material)

    @staticmethod
    def _opening_records(level, import_id):
        return [{"id":record.plan.plan_id,"import_session_id":import_id,
                 "source":record.plan.source_region,"target":record.plan.target_region,
                 "type":record.plan.opening_type.value,"width":record.plan.width,
                 "height":record.plan.height} for record in level.opening_records]
