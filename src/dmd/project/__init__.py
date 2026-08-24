"""Native Doom Map Designer project domain."""

from dmd.project.model import (
    APPLICATION_VERSION, DMD_FORMAT_VERSION, AssemblyPreview, CoordinateSystem,
    DMDProject, ImportSession, ImportState, PhysicalObject, PhysicalWorld,
    ProjectIdentity, SemanticObject, SemanticWorld, SourceRecord, SourceType,
    Transform2D,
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
from dmd.project.locations import LocationDiagnostic,LocationService,LocationZone
from dmd.project.rebuild import DependencyAnalyzer,DependencyClass,DirtyRegion,RebuildAnalyzer,RebuildPlan,RebuildScope,RebuildUnitType,StructuralDependency,StructuralRebuildUnit,dirty_region
from dmd.project.brush_safety import ApproximationProfile,BrushSafetyReport,BrushSafetyService,CurveAnalysis,GridAnalysis,RepresentationStatus,SafetyDiagnostic,SafetyStatus,ready_for_brush_proposal
from dmd.project.structural_safety import SealSafetyReport,SealSafetyService
from dmd.project.physical_commit import BrushProposal,CommitResult,CommitScope,PhysicalCommitService,ProposalDiagnostic,ProposalState,ProposedPhysicalUnit,physical_fingerprint
from dmd.project.physical_editing import BrushEditMode,BrushViewMode,PhysicalBrushMetrics,PhysicalBrushRef,PhysicalEditingService,PhysicalProvenance,PhysicalSafetyReport,PhysicalSafetyStatus,PlaneSolidService,create_manual_block,physical_provenance

__all__ = [
    "APPLICATION_VERSION", "DMD_FORMAT_VERSION", "AssemblyPreview",
    "CoordinateSystem", "DMDProject", "DmdValidationError", "ImportSession",
    "ImportState", "PhysicalObject", "PhysicalWorld", "ProjectIdentity",
    "SemanticObject", "SemanticWorld", "SourceRecord", "SourceType",
    "SvgProjectImportService", "Transform2D", "validate_project",
    "AREA_TYPES", "CONSTRUCTION_TYPES", "SEMANTIC_TYPES",
    "AssemblyPreviewService", "AssemblyScene", "AssemblyVolume",
    "AuthoringDiagnostic", "AuthoringReadinessService", "ObjectReadiness",
    "ReadinessStatus", "display_kind", "ensure_authoring_editable",
    "import_for_object", "object_is_committed", "stored_kind",
    "EditableGeometryService","GeometryDiagnostic","GeometryMetrics","GeometryValidationResult","dmd_created_properties","edited_properties","geometry_identity","object_authoring_locked",
    "PhysicalStatus","advance_authoring_properties","authoring_revision","derive_physical_status","effective_authoring_locked","physical_revision",
    "LocationDiagnostic","LocationService","LocationZone","DependencyAnalyzer","DependencyClass","DirtyRegion","RebuildAnalyzer","RebuildPlan","RebuildScope","RebuildUnitType","StructuralDependency","StructuralRebuildUnit","dirty_region",
    "ApproximationProfile","BrushSafetyReport","BrushSafetyService","CurveAnalysis","GridAnalysis","RepresentationStatus","SafetyDiagnostic","SafetyStatus","ready_for_brush_proposal","SealSafetyReport","SealSafetyService",
    "BrushProposal","CommitResult","CommitScope","PhysicalCommitService","ProposalDiagnostic","ProposalState","ProposedPhysicalUnit","physical_fingerprint",
    "BrushEditMode","BrushViewMode","PhysicalBrushMetrics","PhysicalBrushRef","PhysicalEditingService","PhysicalProvenance","PhysicalSafetyReport","PhysicalSafetyStatus","PlaneSolidService","create_manual_block","physical_provenance",
]
