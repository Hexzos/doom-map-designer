from dataclasses import dataclass


@dataclass(frozen=True)
class SVGImportLimits:
    """Configurable DMD safety/editability limits, not Doom 3 engine limits."""

    max_document_elements_soft: int = 256
    max_document_elements: int = 2048
    max_structural_elements_soft: int = 64
    max_structural_elements: int = 512
    max_vertices_per_shape_soft: int = 64
    max_vertices_per_shape: int = 512
    max_total_vertices_soft: int = 512
    max_total_vertices: int = 4096
    max_total_edges_soft: int = 512
    max_total_edges: int = 4096
    max_path_commands_soft: int = 96
    max_path_commands: int = 768
    max_curve_commands_soft: int = 24
    max_curve_commands: int = 192
    max_group_depth_soft: int = 12
    max_group_depth: int = 64
    max_transform_depth_soft: int = 12
    max_transform_depth: int = 64
    max_closed_paths: int = 256
    max_closed_paths_soft: int = 64
    max_overlap_checks: int = 4096
    max_estimated_convex_parts_soft: int = 48
    max_estimated_convex_parts: int = 256
    curve_analysis_samples: int = 12
    circle_analysis_samples: int = 16
    tiny_edge_ratio: float = 1e-5
    max_source_characters: int = 10_000_000
