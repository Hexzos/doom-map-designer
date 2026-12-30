from pathlib import Path
from math import isfinite

from dmd.core.geometry import Brush, Plane, SurfaceState
from dmd.core.patch import PatchSurface
from dmd.core.project import Project
from dmd.exporters.patch_syntax_validator import validate_patch_primitive
from dmd.objects.room import Room


def _safe_interior_point(footprint):
    """Choose a deterministic point inside a concave footprint, not its bbox."""
    bounds=footprint.bounds;candidate=(bounds.center_x,bounds.center_y);vertices=footprint.ordered_vertices;inside=False
    for a,b in zip(vertices,vertices[1:]+vertices[:1]):
        if (a.y>candidate[1])!=(b.y>candidate[1]) and candidate[0]<(b.x-a.x)*(candidate[1]-a.y)/(b.y-a.y)+a.x:inside=not inside
    if inside:return candidate
    from dmd.core.decomposition import decompose_to_convex
    parts=decompose_to_convex(footprint)
    part=max(parts,key=lambda value:value.area)
    vertices=part.ordered_vertices
    # A convex polygon's vertex mean is inside it. Selecting the largest part
    # also keeps diagnostic entities away from narrow concave appendages.
    return (sum(value.x for value in vertices)/len(vertices),
            sum(value.y for value in vertices)/len(vertices))


class Doom3MapExporter:
    VERSION = 2

    @staticmethod
    def _format_number(value: float) -> str:
        if float(value).is_integer():
            return str(int(value))

        # Plane normals commonly contain irrational values (45° bevels and
        # radial sectors). Six decimals move their intersection away from the
        # authored grid point by sub-millimetric Doom units, which can expose
        # hairline seams after DoomEdit normalizes the plane. Ten decimals
        # retains stable shared boundaries while remaining deterministic.
        return f"{value:.10f}".rstrip("0").rstrip(".")

    def _write_plane(self, plane: Plane, material: str | SurfaceState) -> str:
        a = self._format_number(plane.a)
        b = self._format_number(plane.b)
        c = self._format_number(plane.c)
        d = self._format_number(plane.d)

        surface = material if isinstance(material, SurfaceState) else SurfaceState(material=material)
        matrix = surface.texture_matrix()
        texture_matrix = "( ( {} {} {} ) ( {} {} {} ) )".format(
            *(self._format_number(value) for row in matrix for value in row))
        return (
            f'  ( {a} {b} {c} {d} ) '
            f'{texture_matrix} '
            f'"{surface.material}" 0 0 0'
        )

    def _write_brush(self, brush: Brush, primitive_index: int) -> str:
        lines = [
            f"// primitive {primitive_index}",
            "{",
            " brushDef3",
            " {",
        ]

        for index, plane in enumerate(brush.planes):
            lines.append(
                self._write_plane(plane, brush.surfaces[index])
            )

        lines.extend([
            " }",
            "}",
        ])

        return "\n".join(lines)

    def _write_patch(self, patch: PatchSurface, primitive_index: int) -> str:
        try:
            self._validate_patch_for_export(patch)
            lines = [
                f"// primitive {primitive_index}", "{", f" // patchSurface {patch.id}",
                " patchDef2", " {",
                f'  "{patch.material}"',
                f"  ( {patch.columns} {patch.rows} 0 0 0 )", "  (",
            ]
            # idMapPatch::Write is width-major: one outer matrix group per
            # column, containing ``height`` control points. PatchSurface keeps
            # the conventional row-major in-memory grid, so transpose only at
            # this serialization boundary.
            for column in range(patch.columns):
                controls = " ".join(
                    f"( {self._format_number(point.x)} {self._format_number(point.y)} "
                    f"{self._format_number(point.z)} {self._format_number(point.s)} "
                    f"{self._format_number(point.t)} )"
                    for point in (patch.control_points[row][column]
                                  for row in range(patch.rows)))
                lines.append(f"   ( {controls} )")
            lines.extend(["  )", " }", "}"])
            output = "\n".join(lines)
            if output.count("{") != output.count("}") or output.count("(") != output.count(")"):
                raise ValueError("unbalanced patch primitive delimiters")
            validate_patch_primitive("\n".join(lines[1:]))
            return output
        except (AttributeError, TypeError, ValueError) as exc:
            raise ValueError(f"PATCH_EXPORT_FAILED: {patch.id}: {exc}") from exc

    @staticmethod
    def _validate_patch_for_export(patch: PatchSurface) -> None:
        if patch.rows != len(patch.control_points) or patch.columns <= 0 or \
                any(len(row) != patch.columns for row in patch.control_points):
            raise ValueError("PATCH_INVALID_GRID: dimensions do not match control grid")
        if sum(len(row) for row in patch.control_points) != patch.rows * patch.columns:
            raise ValueError("PATCH_INVALID_GRID: PatchSurface must contain exactly one complete grid")
        for row in patch.control_points:
            for point in row:
                if not all(isfinite(value) for value in (point.x, point.y, point.z, point.s, point.t)):
                    raise ValueError("PATCH_INVALID_CONTROL_POINT: XYZST values must be finite")

    def export_project(
        self,
        project: Project,
        output_path: str | Path,
        include_player_start: bool = True,
        include_light: bool = True,
    ) -> Path:
        room_contexts = list(project.iter_room_contexts())
        corridor_contexts = [
            (corridor, level)
            for level in project.levels
            for corridor in level.corridors
        ]
        if not room_contexts and not corridor_contexts and not getattr(project, "brush_only", False):
            raise ValueError("Project contains no rooms")

        output_path = Path(output_path)
        brushes = project.generate_brushes()
        patches = project.generate_patches()

        lines = [
            f"Version {self.VERSION}",
            "// entity 0",
            "{",
            '"classname" "worldspawn"',
        ]

        for index, brush in enumerate(brushes):
            lines.append(
                self._write_brush(brush, index)
            )

        for index, patch in enumerate(patches, len(brushes)):
            lines.append(self._write_patch(patch, index))

        lines.append("}")

        entity_index = 1
        if not room_contexts and not corridor_contexts:
            if not brushes:
                raise ValueError("Empty physical world")
            # No inferred diagnostic spawn or light without a known interior.
            include_player_start = include_light = False
        else:
            first_object, first_level = (room_contexts or corridor_contexts)[0]

            # Place shared diagnostic entities relative to the first structural
            # interior, including Corridor-only reference maps.
            player_x,player_y=_safe_interior_point(first_object.footprint)
            first_object_z = first_object.effective_z(first_level)
            player_z = first_object_z + 1

        technical_entities=tuple(getattr(project,"technical_entities",()))
        technical_spawns=tuple(entity for entity in technical_entities if entity.get("kind")=="PLAYER_SPAWN")
        if include_player_start and not technical_spawns:
            lines.extend([
                f"// entity {entity_index}",
                "{",
                '"classname" "info_player_start"',
                '"name" "info_player_start_1"',
                (
                    f'"origin" '
                    f'"{self._format_number(player_x)} '
                    f'{self._format_number(player_y)} '
                    f'{self._format_number(player_z)}"'
                ),
                "}",
            ])

            entity_index += 1

        if include_light:
            light_z = first_object_z + first_object.clear_height - 32

            lines.extend([
                f"// entity {entity_index}",
                "{",
                '"classname" "light"',
                '"name" "dmd_test_light_1"',
                (
                    f'"origin" '
                    f'"{self._format_number(player_x)} '
                    f'{self._format_number(player_y)} '
                    f'{self._format_number(light_z)}"'
                ),
                '"light" "300"',
                "}",
            ])

            entity_index += 1

        for entity in technical_entities:
            if entity.get("kind")=="PLAYER_SPAWN":
                lines.extend([f"// entity {entity_index}","{",'"classname" "info_player_start"',f'"name" "{entity["name"]}"',f'"origin" "{" ".join(self._format_number(v) for v in entity["origin"])}"',f'"angle" "{self._format_number(entity.get("angle",0))}"',"}"]);entity_index+=1;continue
            if entity.get("kind")!="LIGHT":continue
            lines.extend([f"// entity {entity_index}","{",'"classname" "light"',f'"name" "{entity["name"]}"',f'"origin" "{" ".join(self._format_number(v) for v in entity["origin"])}"'])
            if entity.get("light_type")=="POINT":
                lines.append(f'"light_radius" "{" ".join(self._format_number(v) for v in entity["light_radius"])}"')
                lines.append(f'"_color" "{" ".join(self._format_number(v) for v in entity.get("_color",(1,1,1)))}"')
            else:
                for key in ("light_target","light_right","light_up","light_start","light_end"):lines.append(f'"{key}" "{" ".join(self._format_number(v) for v in entity[key])}"')
            lines.append("}");entity_index+=1

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        output_path.write_text(
            "\n".join(lines) + "\n",
            encoding="utf-8",
        )

        return output_path

    def export_room(
        self,
        room: Room,
        output_path: str | Path,
        include_player_start: bool = True,
        include_light: bool = True,
    ) -> Path:
        """Export one room through the project-based export pipeline."""
        project = Project(name=room.name, rooms=[room])
        return self.export_project(
            project,
            output_path,
            include_player_start=include_player_start,
            include_light=include_light,
        )
