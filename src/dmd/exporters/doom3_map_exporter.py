from pathlib import Path

from dmd.core.geometry import Brush, Plane
from dmd.core.project import Project
from dmd.objects.room import Room


class Doom3MapExporter:
    VERSION = 2

    TEXTURE_MATRIX = "( ( 0.125 0 0 ) ( 0 0.125 0 ) )"

    @staticmethod
    def _format_number(value: float) -> str:
        if float(value).is_integer():
            return str(int(value))

        return f"{value:.6f}".rstrip("0").rstrip(".")

    def _write_plane(self, plane: Plane, material: str) -> str:
        a = self._format_number(plane.a)
        b = self._format_number(plane.b)
        c = self._format_number(plane.c)
        d = self._format_number(plane.d)

        return (
            f'  ( {a} {b} {c} {d} ) '
            f'{self.TEXTURE_MATRIX} '
            f'"{material}" 0 0 0'
        )

    def _write_brush(self, brush: Brush, primitive_index: int) -> str:
        lines = [
            f"// primitive {primitive_index}",
            "{",
            " brushDef3",
            " {",
        ]

        for plane in brush.planes:
            lines.append(
                self._write_plane(plane, brush.material)
            )

        lines.extend([
            " }",
            "}",
        ])

        return "\n".join(lines)

    def export_project(
        self,
        project: Project,
        output_path: str | Path,
        include_player_start: bool = True,
        include_light: bool = True,
    ) -> Path:
        room_contexts = list(project.iter_room_contexts())
        if not room_contexts:
            raise ValueError("Project contains no rooms")

        output_path = Path(output_path)
        brushes = project.generate_brushes()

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

        lines.append("}")

        entity_index = 1
        first_room, first_room_level = room_contexts[0]

        # Place shared entities relative to the first room.
        player_x = first_room.interior_bounds.center_x
        player_y = first_room.interior_bounds.center_y
        first_room_z = first_room.effective_z(first_room_level)
        player_z = first_room_z + 1

        if include_player_start:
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
            light_z = first_room_z + first_room.height - 32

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
