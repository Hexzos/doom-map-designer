"""Safe, structural SVG parsing for the DMD-supported SVG profile.

M6.1 intentionally stops at a normalized document model.  Nothing in this
module creates DMD topology, architectural objects, brushes, or maps.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import cos, isfinite, pi, sin, tan
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from dmd.importers.svg_limits import SVGImportLimits


SVG_NAMESPACE = "http://www.w3.org/2000/svg"
SUPPORTED_ELEMENTS = {"rect", "polygon", "polyline", "line", "circle", "ellipse", "path"}
CONTAINER_ELEMENTS = {"svg", "g"}
LENGTH_RE = re.compile(
    r"^\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*(px|mm|cm|in|pt|pc)?\s*$"
)
NUMBER_RE = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
PATH_TOKEN_RE = re.compile(
    r"[MmLlHhVvCcSsQqTtAaZz]|[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
)
PATH_ARITY = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}


@dataclass(frozen=True)
class SVGLength:
    raw: str
    value: float
    unit: str | None = None


@dataclass(frozen=True)
class SVGViewBox:
    min_x: float
    min_y: float
    width: float
    height: float


@dataclass(frozen=True)
class SVGVersion:
    raw: str | None
    family: str
    explicit: bool


@dataclass(frozen=True)
class SVGTransform:
    """2D affine matrix using SVG's ``matrix(a b c d e f)`` layout."""

    a: float = 1.0
    b: float = 0.0
    c: float = 0.0
    d: float = 1.0
    e: float = 0.0
    f: float = 0.0

    def __matmul__(self, other: "SVGTransform") -> "SVGTransform":
        return SVGTransform(
            self.a * other.a + self.c * other.b,
            self.b * other.a + self.d * other.b,
            self.a * other.c + self.c * other.d,
            self.b * other.c + self.d * other.d,
            self.a * other.e + self.c * other.f + self.e,
            self.b * other.e + self.d * other.f + self.f,
        )

    def apply(self, x: float, y: float) -> tuple[float, float]:
        return self.a * x + self.c * y + self.e, self.b * x + self.d * y + self.f


IDENTITY = SVGTransform()


@dataclass(frozen=True)
class SVGPathCommand:
    command: str
    values: tuple[float, ...]
    relative: bool


@dataclass
class SVGElement:
    tag: str
    id: str | None
    attributes: dict[str, str]
    metadata: dict[str, str]
    transform: SVGTransform
    world_transform: SVGTransform
    parent_id: str | None
    group_path: tuple[str, ...] = ()
    group_metadata: tuple[dict[str, str], ...] = ()
    geometry: dict[str, object] = field(default_factory=dict)
    transform_origin: str | None = None
    transform_box: str | None = None


@dataclass
class SVGGroup:
    id: str | None
    attributes: dict[str, str]
    metadata: dict[str, str]
    transform: SVGTransform
    world_transform: SVGTransform
    parent_id: str | None
    groups: list["SVGGroup"] = field(default_factory=list)
    elements: list[SVGElement] = field(default_factory=list)
    transform_origin: str | None = None
    transform_box: str | None = None


@dataclass
class SVGDocument:
    version: SVGVersion
    width: SVGLength | None
    height: SVGLength | None
    view_box: SVGViewBox | None
    preserve_aspect_ratio: str | None
    root_transform: SVGTransform
    groups: list[SVGGroup]
    elements: list[SVGElement]
    attributes: dict[str, str]


@dataclass
class SVGParseResult:
    document: SVGDocument | None = None
    warnings: list[str] = field(default_factory=list)
    unsupported_features: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.document is not None and not self.errors


def _local_name(name: str) -> str:
    return name.rsplit("}", 1)[-1].split(":", 1)[-1]


def _attributes(node: ET.Element) -> dict[str, str]:
    return {_local_name(key): value for key, value in node.attrib.items()}


def parse_length(raw: str, *, name: str = "length", positive: bool = False) -> SVGLength:
    match = LENGTH_RE.match(raw)
    if not match:
        raise ValueError(f"Invalid {name}: {raw!r}")
    value = float(match.group(1))
    if not isfinite(value) or (positive and value <= 0):
        raise ValueError(f"Invalid {name}: {raw!r}")
    return SVGLength(raw=raw, value=value, unit=match.group(2))


def _number(raw: str | None, name: str, default: float = 0.0, *, positive: bool = False) -> float:
    if raw is None:
        return default
    length = parse_length(raw, name=name, positive=positive)
    if length.unit not in (None, "px"):
        raise ValueError(f"Geometry attribute {name} cannot use {length.unit} in M6.1")
    return length.value


def parse_view_box(raw: str) -> SVGViewBox:
    values = [float(value) for value in NUMBER_RE.findall(raw)]
    residue = NUMBER_RE.sub("", raw).replace(",", "").strip()
    if len(values) != 4 or residue or not all(isfinite(value) for value in values):
        raise ValueError(f"Invalid viewBox: {raw!r}")
    if values[2] <= 0 or values[3] <= 0:
        raise ValueError("viewBox width and height must be positive")
    return SVGViewBox(*values)


def _matrix_for(name: str, values: list[float]) -> SVGTransform:
    if name == "matrix" and len(values) == 6:
        return SVGTransform(*values)
    if name == "translate" and len(values) in (1, 2):
        return SVGTransform(e=values[0], f=values[1] if len(values) == 2 else 0)
    if name == "scale" and len(values) in (1, 2):
        return SVGTransform(a=values[0], d=values[1] if len(values) == 2 else values[0])
    if name == "rotate" and len(values) in (1, 3):
        angle = values[0] * pi / 180
        rotation = SVGTransform(cos(angle), sin(angle), -sin(angle), cos(angle))
        if len(values) == 3:
            cx, cy = values[1:]
            return SVGTransform(e=cx, f=cy) @ rotation @ SVGTransform(e=-cx, f=-cy)
        return rotation
    if name in ("skewX", "skewY") and len(values) == 1:
        amount = tan(values[0] * pi / 180)
        return SVGTransform(c=amount) if name == "skewX" else SVGTransform(b=amount)
    raise ValueError(f"Invalid transform function {name}({', '.join(map(str, values))})")


def parse_transform(raw: str | None) -> SVGTransform:
    if not raw or not raw.strip():
        return IDENTITY
    result = IDENTITY
    position = 0
    pattern = re.compile(r"([A-Za-z]+)\s*\(([^)]*)\)")
    for match in pattern.finditer(raw):
        if raw[position:match.start()].replace(",", "").strip():
            raise ValueError(f"Invalid transform list: {raw!r}")
        name = match.group(1)
        if name not in {"matrix", "translate", "scale", "rotate", "skewX", "skewY"}:
            raise ValueError(f"Unsupported transform function: {name}")
        values = [float(value) for value in NUMBER_RE.findall(match.group(2))]
        residue = NUMBER_RE.sub("", match.group(2)).replace(",", "").strip()
        if residue or not all(isfinite(value) for value in values):
            raise ValueError(f"Invalid values for transform {name}")
        result = result @ _matrix_for(name, values)
        position = match.end()
    if raw[position:].replace(",", "").strip() or position == 0:
        raise ValueError(f"Invalid transform list: {raw!r}")
    return result


def parse_points(raw: str) -> list[tuple[float, float]]:
    values = [float(value) for value in NUMBER_RE.findall(raw)]
    residue = NUMBER_RE.sub("", raw).replace(",", "").strip()
    if residue or len(values) < 2 or len(values) % 2 or not all(isfinite(v) for v in values):
        raise ValueError(f"Invalid points list: {raw!r}")
    return list(zip(values[::2], values[1::2]))


def parse_path_data(raw: str) -> list[SVGPathCommand]:
    tokens = PATH_TOKEN_RE.findall(raw)
    residue = PATH_TOKEN_RE.sub("", raw).replace(",", "").strip()
    if not tokens or residue:
        raise ValueError("Invalid path data")
    commands: list[SVGPathCommand] = []
    index = 0
    active: str | None = None
    while index < len(tokens):
        if tokens[index].isalpha():
            active = tokens[index]
            index += 1
            if active.upper() == "Z":
                commands.append(SVGPathCommand(active, (), active.islower()))
                active = None
                continue
        if active is None:
            raise ValueError("Path values require a command")
        arity = PATH_ARITY[active.upper()]
        if index + arity > len(tokens) or any(token.isalpha() for token in tokens[index:index + arity]):
            raise ValueError(f"Not enough values for path command {active}")
        values = tuple(float(token) for token in tokens[index:index + arity])
        if not all(isfinite(value) for value in values):
            raise ValueError("Non-finite path value")
        commands.append(SVGPathCommand(active, values, active.islower()))
        index += arity
        if active in ("M", "m"):
            active = "L" if active == "M" else "l"
    return commands


def _geometry(tag: str, attrs: dict[str, str]) -> dict[str, object]:
    if tag == "rect":
        if "width" not in attrs or "height" not in attrs:
            raise ValueError("rect requires width and height")
        return {name: _number(attrs.get(name), name, positive=name in {"width", "height"})
                for name in ("x", "y", "width", "height", "rx", "ry")}
    if tag in {"polygon", "polyline"}:
        return {"points": parse_points(attrs.get("points", "")), "closed": tag == "polygon"}
    if tag == "line":
        return {name: _number(attrs.get(name), name) for name in ("x1", "y1", "x2", "y2")} | {"closed": False}
    if tag == "circle":
        if "r" not in attrs:
            raise ValueError("circle requires r")
        return {name: _number(attrs.get(name), name, positive=name == "r") for name in ("cx", "cy", "r")}
    if tag == "ellipse":
        if "rx" not in attrs or "ry" not in attrs:
            raise ValueError("ellipse requires rx and ry")
        return {name: _number(attrs.get(name), name, positive=name in {"rx", "ry"}) for name in ("cx", "cy", "rx", "ry")}
    commands = parse_path_data(attrs.get("d", ""))
    return {"commands": commands, "closed": any(command.command.upper() == "Z" for command in commands)}


class SVGDocumentParser:
    def parse_file(self, path: str | Path) -> SVGParseResult:
        try:
            return self.parse_string(Path(path).read_text(encoding="utf-8"))
        except (OSError, UnicodeError) as error:
            return SVGParseResult(errors=[f"Unable to read SVG: {error}"])

    def parse_string(self, source: str) -> SVGParseResult:
        result = SVGParseResult()
        if len(source) > SVGImportLimits().max_source_characters:
            result.errors.append("SVG source exceeds the parser hard safety limit")
            return result
        if re.search(r"<!DOCTYPE|<!ENTITY", source, re.IGNORECASE):
            result.errors.append("DOCTYPE and entity declarations are not allowed")
            return result
        try:
            root = ET.fromstring(source)
        except ET.ParseError as error:
            result.errors.append(f"Invalid XML: {error}")
            return result
        if _local_name(root.tag) != "svg":
            result.errors.append("Document root must be svg")
            return result
        try:
            result.document = self._document(root, result)
        except ValueError as error:
            result.errors.append(str(error))
            result.document = None
        return result

    def _document(self, root: ET.Element, result: SVGParseResult) -> SVGDocument:
        attrs = _attributes(root)
        raw_version = attrs.get("version")
        if raw_version in {"1.0", "1.1"}:
            family = raw_version
        elif raw_version in {None, "2", "2.0"}:
            family = "2/unspecified"
        else:
            family = "compatible/unspecified"
            result.warnings.append(f"Unrecognized SVG version {raw_version!r}; parsing supported profile")
        width = parse_length(attrs["width"], name="width", positive=True) if "width" in attrs else None
        height = parse_length(attrs["height"], name="height", positive=True) if "height" in attrs else None
        view_box = parse_view_box(attrs["viewBox"]) if "viewBox" in attrs else None
        root_transform = parse_transform(attrs.get("transform"))
        groups: list[SVGGroup] = []
        elements: list[SVGElement] = []
        for child in root:
            parsed = self._node(child, root_transform, None, result, 1, (), ())
            if isinstance(parsed, SVGGroup):
                groups.append(parsed)
            elif isinstance(parsed, SVGElement):
                elements.append(parsed)
        return SVGDocument(
            SVGVersion(raw_version, family, raw_version is not None), width, height,
            view_box, attrs.get("preserveAspectRatio"), root_transform, groups,
            elements, attrs,
        )

    def _node(self, node: ET.Element, parent_transform: SVGTransform,
              parent_id: str | None, result: SVGParseResult,
              depth: int, group_path: tuple[str, ...],
              group_metadata: tuple[dict[str, str], ...]) -> SVGGroup | SVGElement | None:
        if depth > 128:
            raise ValueError("SVG nesting exceeds the parser hard safety limit")
        tag = _local_name(node.tag)
        attrs = _attributes(node)
        node_id = attrs.get("id")
        for name, value in attrs.items():
            if name in {"href", "src"} and ("://" in value or value.startswith("//")):
                result.warnings.append(f"External reference on <{tag}> was not loaded")
                result.unsupported_features.append("external-reference")
        if tag == "script":
            result.unsupported_features.append("script")
            result.warnings.append("Ignored unsupported element <script>")
            return None
        if tag not in SUPPORTED_ELEMENTS | {"g", "svg"}:
            result.unsupported_features.append(tag)
            result.warnings.append(f"Ignored unsupported element <{tag}>")
            return None
        for name, value in attrs.items():
            if name in {"transform-origin", "transform-box"}:
                result.warnings.append(f"Preserved {name} without applying CSS layout semantics")
        local_transform = parse_transform(attrs.get("transform"))
        world_transform = parent_transform @ local_transform
        metadata = {name: value for name, value in attrs.items() if name.startswith("data-dmd-")}
        common = dict(
            id=node_id, attributes=attrs, metadata=metadata, transform=local_transform,
            world_transform=world_transform, parent_id=parent_id,
            transform_origin=attrs.get("transform-origin"), transform_box=attrs.get("transform-box"),
        )
        if tag in {"g", "svg"}:
            group = SVGGroup(**common)
            child_path = group_path + ((node_id,) if node_id else ())
            child_metadata = group_metadata + ((metadata,) if metadata else ())
            for child in node:
                parsed = self._node(
                    child, world_transform, node_id or parent_id, result, depth + 1,
                    child_path, child_metadata,
                )
                if isinstance(parsed, SVGGroup):
                    group.groups.append(parsed)
                elif isinstance(parsed, SVGElement):
                    group.elements.append(parsed)
            return group
        return SVGElement(
            tag=tag, geometry=_geometry(tag, attrs), group_path=group_path,
            group_metadata=group_metadata, **common,
        )


def parse_svg(source: str) -> SVGParseResult:
    return SVGDocumentParser().parse_string(source)
