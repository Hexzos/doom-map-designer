"""Independent token-level validation for emitted Doom 3 patchDef2 syntax."""

from __future__ import annotations

from dataclasses import dataclass
import re


TOKEN = re.compile(r'"[^"]*"|patchDef2|[{}()]|[-+]?(?:\d+(?:\.\d*)?|\.\d+)')


@dataclass(frozen=True)
class PatchSyntaxInspection:
    width: int
    height: int
    control_groups: int
    control_points: int
    values_per_point: int


class PatchSyntaxError(ValueError):
    pass


def validate_patch_primitive(source: str) -> PatchSyntaxInspection:
    """Parse one complete primitive using the idMapPatch width-major grammar."""
    clean = re.sub(r"//[^\n]*", "", source)
    tokens = TOKEN.findall(clean)
    position = 0

    def take(expected: str | None = None) -> str:
        nonlocal position
        if position >= len(tokens):
            raise PatchSyntaxError(f"Unexpected end of patch; expected {expected or 'token'}")
        token = tokens[position]
        position += 1
        if expected is not None and token != expected:
            raise PatchSyntaxError(f"Expected {expected!r}, found {token!r}")
        return token

    take("{"); take("patchDef2"); take("{")
    material = take()
    if not (material.startswith('"') and material.endswith('"')):
        raise PatchSyntaxError("Expected exactly one quoted patch material")
    take("(")
    try:
        width, height = int(take()), int(take())
    except ValueError as exc:
        raise PatchSyntaxError("Patch width and height must be integers") from exc
    if [take(), take(), take()] != ["0", "0", "0"]:
        raise PatchSyntaxError("patchDef2 size matrix must end in exactly 0 0 0")
    take(")"); take("(")
    point_count = 0
    for _ in range(width):
        take("(")
        for _ in range(height):
            take("(")
            for _ in range(5):
                try:
                    float(take())
                except ValueError as exc:
                    raise PatchSyntaxError("Patch control point must contain five numeric XYZST values") from exc
            take(")")
            point_count += 1
        take(")")
    take(")"); take("}"); take("}")
    if position != len(tokens):
        raise PatchSyntaxError(f"Unexpected token after complete patch primitive: {tokens[position]!r}")
    return PatchSyntaxInspection(width, height, width, point_count, 5)


@dataclass(frozen=True)
class MapPatchInspection:
    primitive_index: int
    patch_id: str | None
    start_line: int
    end_line: int
    syntax: PatchSyntaxInspection


def inspect_map_patches(source: str) -> list[MapPatchInspection]:
    """Extract and validate every complete patch primitive in a map document."""
    lines = source.splitlines()
    inspections = []
    index = 0
    while index < len(lines):
        match = re.match(r"\s*//\s*primitive\s+(\d+)\s*$", lines[index])
        if not match:
            index += 1
            continue
        start = index
        probe = index + 1
        depth = 0
        seen_open = False
        while probe < len(lines):
            depth += lines[probe].count("{") - lines[probe].count("}")
            seen_open |= "{" in lines[probe]
            if seen_open and depth == 0:
                break
            probe += 1
        primitive = "\n".join(lines[start:probe + 1])
        if "patchDef2" in primitive:
            patch_match = re.search(r"//\s*patchSurface\s+([^\s]+)", primitive)
            syntax = validate_patch_primitive("\n".join(lines[start + 1:probe + 1]))
            inspections.append(MapPatchInspection(
                int(match.group(1)), patch_match.group(1) if patch_match else None,
                start + 1, probe + 1, syntax))
        index = probe + 1
    return inspections
