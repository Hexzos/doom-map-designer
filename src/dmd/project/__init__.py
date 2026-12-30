"""Native Doom Map Designer project domain."""

from dmd.project.model import (
    APPLICATION_VERSION, DMD_FORMAT_VERSION, AssemblyPreview, CoordinateSystem,
    DMDProject, ImportSession, ImportState, PhysicalObject, PhysicalWorld,
    ProjectIdentity, SemanticObject, SemanticWorld, SourceRecord, SourceType,
    ImportedMeshSource, MeshData, MeshFace, Transform2D, Transform3D,
)
from dmd.project.validation import DmdValidationError, validate_project
from dmd.project.svg_integration import SvgProjectImportService
from dmd.project.authoring import (
    AREA_TYPES, CONSTRUCTION_TYPES, SEMANTIC_TYPES, AssemblyPreviewService,
    AssemblyScene, AssemblyVolume, AuthoringDiagnostic, AuthoringReadinessService,
    ObjectReadiness, ReadinessStatus, display_kind, ensure_authoring_editable,
    import_for_object, object_is_committed, stored_kind,
)
from dmd.project.editable_geometry import EditableGeometryService,GeometryDiagnostic,GeometryMetrics,GeometryValidationResult,dmd_created_properties,edited_properties,geometry_identity,object_authoring_locked
from dmd.project.revisions import PhysicalStatus,advance_authoring_properties,authoring_revision,derive_physical_status,effective_authoring_locked,physical_revision
from dmd.project.deck_authoring import DeckAuthoringService,DeckLifecycle,DeckOrganizationCommand,assign_deck_command,create_deck_command,remove_from_deck_command,rename_deck_command,reorder_deck_command
from dmd.project.locations import LocationDiagnostic,LocationService,LocationZone
from dmd.project.rebuild import DependencyAnalyzer,DependencyClass,DirtyRegion,RebuildAnalyzer,RebuildPlan,RebuildScope,RebuildUnitType,StructuralDependency,StructuralRebuildUnit,dirty_region
from dmd.project.brush_safety import ApproximationProfile,BrushSafetyReport,BrushSafetyService,CurveAnalysis,GridAnalysis,RepresentationStatus,SafetyDiagnostic,SafetyStatus,ready_for_brush_proposal
from dmd.project.structural_safety import SealSafetyReport,SealSafetyService
from dmd.project.physical_commit import BrushProposal,CommitResult,CommitScope,PhysicalCommitService,ProposalDiagnostic,ProposalStaleError,ProposalState,ProposedPhysicalUnit,physical_fingerprint
from dmd.project.physical_editing import BrushEditMode,BrushViewMode,PhysicalBrushMetrics,PhysicalBrushRef,PhysicalEditingService,PhysicalProvenance,PhysicalSafetyReport,PhysicalSafetyStatus,PlaneSolidService,create_manual_block,physical_provenance
from dmd.project.physical_operations import BrushMergePlan,PhysicalOperationRecord,PhysicalOperationStatus,PhysicalOperationsService,WallCleanupPlan
from dmd.project.boundary_connections import AUTHORING_MICRO_GAP_MM,NUMERIC_GEOMETRY_EPSILON,BoundaryConnection,BoundaryConnectionService,BoundaryConnectionState,SvgUnitMapping,SvgUnitMode,infer_svg_unit_mapping
from dmd.project.extrusion_workflow import DEFAULT_HEIGHT_PRESET,DEFAULT_WALL_THICKNESS,EXTRUDABLE_KINDS,HEIGHT_PRESETS,ConfigureExtrusionCommand,CreateDeckCommand,ExtrusionBlocked,ExtrusionObjectDiagnostic,ExtrusionReadiness,ExtrusionReadinessState,ExtrusionReadinessValidator,ExtrusionSummary,ExtrusionWorkflowService,HeightPreset,SetDeckBaseZCommand,deck_base_z,deck_physical_extents,inferred_construction,preset,preset_for_height,relative_deck_base_z,z_offset

__all__ = [
    "APPLICATION_VERSION", "DMD_FORMAT_VERSION", "AssemblyPreview",
    "CoordinateSystem", "DMDProject", "DmdValidationError", "ImportSession",
    "ImportState", "PhysicalObject", "PhysicalWorld", "ProjectIdentity",
    "SemanticObject", "SemanticWorld", "SourceRecord", "SourceType",
    "SvgProjectImportService", "ImportedMeshSource", "MeshData", "MeshFace", "Transform2D", "Transform3D", "validate_project",
    "AREA_TYPES", "CONSTRUCTION_TYPES", "SEMANTIC_TYPES",
    "AssemblyPreviewService", "AssemblyScene", "AssemblyVolume",
    "AuthoringDiagnostic", "AuthoringReadinessService", "ObjectReadiness",
    "ReadinessStatus", "display_kind", "ensure_authoring_editable",
    "import_for_object", "object_is_committed", "stored_kind",
    "EditableGeometryService","GeometryDiagnostic","GeometryMetrics","GeometryValidationResult","dmd_created_properties","edited_properties","geometry_identity","object_authoring_locked",
    "PhysicalStatus","advance_authoring_properties","authoring_revision","derive_physical_status","effective_authoring_locked","physical_revision",
    "DeckAuthoringService","DeckLifecycle","DeckOrganizationCommand","assign_deck_command","create_deck_command","remove_from_deck_command","rename_deck_command","reorder_deck_command",
    "LocationDiagnostic","LocationService","LocationZone","DependencyAnalyzer","DependencyClass","DirtyRegion","RebuildAnalyzer","RebuildPlan","RebuildScope","RebuildUnitType","StructuralDependency","StructuralRebuildUnit","dirty_region",
    "ApproximationProfile","BrushSafetyReport","BrushSafetyService","CurveAnalysis","GridAnalysis","RepresentationStatus","SafetyDiagnostic","SafetyStatus","ready_for_brush_proposal","SealSafetyReport","SealSafetyService",
    "BrushProposal","CommitResult","CommitScope","PhysicalCommitService","ProposalDiagnostic","ProposalStaleError","ProposalState","ProposedPhysicalUnit","physical_fingerprint",
    "BrushEditMode","BrushViewMode","PhysicalBrushMetrics","PhysicalBrushRef","PhysicalEditingService","PhysicalProvenance","PhysicalSafetyReport","PhysicalSafetyStatus","PlaneSolidService","create_manual_block","physical_provenance",
    "BrushMergePlan","PhysicalOperationRecord","PhysicalOperationStatus","PhysicalOperationsService","WallCleanupPlan",
    "AUTHORING_MICRO_GAP_MM","NUMERIC_GEOMETRY_EPSILON","BoundaryConnection","BoundaryConnectionService","BoundaryConnectionState","SvgUnitMapping","SvgUnitMode","infer_svg_unit_mapping",
    "DEFAULT_HEIGHT_PRESET","DEFAULT_WALL_THICKNESS","EXTRUDABLE_KINDS","HEIGHT_PRESETS","ConfigureExtrusionCommand","CreateDeckCommand","ExtrusionBlocked","ExtrusionObjectDiagnostic","ExtrusionReadiness","ExtrusionReadinessState","ExtrusionReadinessValidator","ExtrusionSummary","ExtrusionWorkflowService","HeightPreset","SetDeckBaseZCommand","deck_base_z","inferred_construction","preset","preset_for_height","z_offset",
]
from dmd.project.semantic_spatial import SemanticSpatialResolver,SemanticSpatialResult,ResolvedConstructionRegion,SpatialRelation,SpatialRelationship,SameTypeOverlapPolicy
from dmd.project.semantic_spatial import BoundaryDisposition,SharedBoundaryInterval,SharedBoundaryPolicy
from dmd.project.coprocessor import BrushCandidate,BrushCoprocessor,CapabilityMatrix,CapabilityRequest,CapabilityType,ComplexityClass,ComplexityReport,CoprocessorContext,CoprocessorMode,CoprocessorResult,CoprocessorScheduler,CoprocessorStatus,CurveFidelityGuard,FailureReason,FidelityAnalyzer,FidelityMetrics,GeometryBudgetReport,GeometryComplexityAnalyzer,GeometryRiskAnalyzer,JointResolver,LongWallAnalyzer,PrimaryStrategyReport,ProposalMerger,RectilinearDecomposer,RectilinearRepairBuilder,SafeResidualResolver,Strategy,StrategyEvaluator,TriangleSafetyAnalyzer,TriangleStatus,VertexRisk
from dmd.project.physical_authoring import AuthoringDiagnostic,AuthoringStatus,BrushAuthoringProposal,BrushAuthoringService,CSGOperation,PhysicalCSGService,PortalSealReport,PortalSealValidator,TECHNICAL_KEY,TechnicalEntityService,VisportalValidator
from dmd.project.boundary_authority import BoundaryAuthority,BoundaryResolution,BoundaryResolutionRecord,ClosedBoundaryResolver,ResolvedOpenConstruction
from dmd.project.technical_authoring import AutoLightBlocked,AutoLightSetProposal,AutoLightSetService,LightCandidate,LightPlacementProfile,find_technical,technical_entities
from dmd.project.corner_radius import BrushCornerRadiusService,RoundedFootprintCandidate,SVGCornerRadiusService
from dmd.project.deck_workflow import CreateDeckFromSelectionCommand,CreateDeckFromSelectionService,DeckPlacementPolicy,DeckProposal,DECK_WORKFLOW_KEY,MARGIN_PRESETS
from dmd.project.validation_report import PhysicalValidationService,ValidationCheck,ValidationReport,project_validation_revision
from dmd.project.performance import PerformanceStage,PerformanceTrace,active_performance_trace,performance_stage,performance_trace,project_performance_revision
from dmd.project.obj_import import AXIS_CONVERSIONS,ObjImportPreview,ObjImportService
__all__ += ["BoundaryAuthority","BoundaryResolution","BoundaryResolutionRecord","ClosedBoundaryResolver","ResolvedOpenConstruction"]
__all__ += ["AutoLightBlocked","AutoLightSetProposal","AutoLightSetService","LightCandidate","LightPlacementProfile","find_technical","technical_entities"]
__all__ += ["BoundaryDisposition","SharedBoundaryInterval","SharedBoundaryPolicy"]
__all__ += ["BrushCornerRadiusService","RoundedFootprintCandidate","SVGCornerRadiusService"]
__all__ += ["CreateDeckFromSelectionCommand","CreateDeckFromSelectionService","DeckPlacementPolicy","DeckProposal","DECK_WORKFLOW_KEY","MARGIN_PRESETS"]
__all__ += ["PhysicalValidationService","ValidationCheck","ValidationReport","project_validation_revision"]
__all__ += ["PerformanceStage","PerformanceTrace","active_performance_trace","performance_stage","performance_trace","project_performance_revision"]
__all__ += ["AXIS_CONVERSIONS","ObjImportPreview","ObjImportService"]
