from pathlib import Path
import sys

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dmd.importers.svg_importer import SVGDocumentParser, parse_path_data, parse_transform


FIXTURES = Path(__file__).parent / "fixtures" / "svg"


def parsed(name):
    result = SVGDocumentParser().parse_file(FIXTURES / name)
    assert result.ok, result.errors
    return result


@pytest.mark.parametrize(
    ("filename", "family"),
    [("svg_1_0_basic.svg", "1.0"), ("svg_1_1_basic.svg", "1.1"),
     ("svg_2_basic.svg", "2/unspecified")],
)
def test_supported_versions_normalize_equivalent_geometry(filename, family):
    result = parsed(filename)
    assert result.document.version.family == family
    assert result.document.elements[0].geometry == {
        "x": 10, "y": 10, "width": 40, "height": 30, "rx": 0, "ry": 0,
    }


def test_document_dimensions_viewbox_and_aspect_ratio_are_structured():
    result = SVGDocumentParser().parse_string(
        '<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="8.5in" '
        'viewBox="-10 5 200 100" preserveAspectRatio="xMidYMid meet"/>'
    )
    document = result.document
    assert result.ok
    assert (document.width.value, document.width.unit, document.width.raw) == (210, "mm", "210mm")
    assert (document.height.value, document.height.unit) == (8.5, "in")
    assert (document.view_box.min_x, document.view_box.min_y,
            document.view_box.width, document.view_box.height) == (-10, 5, 200, 100)
    assert document.preserve_aspect_ratio == "xMidYMid meet"


@pytest.mark.parametrize("viewbox", ["0 0 0 10", "0 0 10 -1", "one two three four"])
def test_invalid_viewbox_is_fatal(viewbox):
    result = SVGDocumentParser().parse_string(f'<svg viewBox="{viewbox}"/>')
    assert not result.ok
    assert result.document is None
    assert result.errors


def test_invalid_xml_and_non_svg_root_are_rejected():
    parser = SVGDocumentParser()
    assert not parser.parse_string("<svg>").ok
    assert not parser.parse_string("<html/>").ok


def test_default_and_prefixed_namespaces_are_supported():
    default = SVGDocumentParser().parse_string(
        '<svg xmlns="http://www.w3.org/2000/svg"><rect width="1" height="1"/></svg>')
    prefixed = SVGDocumentParser().parse_string(
        '<s:svg xmlns:s="http://www.w3.org/2000/svg"><s:rect width="1" height="1"/></s:svg>')
    assert default.ok and prefixed.ok
    assert default.document.elements[0].tag == prefixed.document.elements[0].tag == "rect"


def test_nested_group_hierarchy_and_parent_references_are_preserved():
    document = parsed("svg_nested_groups.svg").document
    deck = document.groups[0]
    rooms = deck.groups[0]
    room = rooms.elements[0]
    assert (deck.id, rooms.id, room.id) == ("deck_0", "rooms", "room_a")
    assert rooms.parent_id == "deck_0"
    assert room.parent_id == "rooms"


def test_dmd_metadata_is_preserved_without_interpretation():
    deck = parsed("svg_dmd_metadata.svg").document.groups[0]
    room = deck.elements[0]
    assert deck.metadata == {"data-dmd-deck": "1"}
    assert room.metadata == {"data-dmd-type": "room", "data-dmd-z": "64"}


@pytest.mark.parametrize(
    "expression",
    ["translate(1,2)", "scale(2 3)", "rotate(45)", "rotate(45 10 20)",
     "skewX(10)", "skewY(10)", "matrix(1 2 3 4 5 6)"],
)
def test_each_supported_transform_function_parses(expression):
    assert parse_transform(expression) is not None


def test_transform_order_is_significant():
    translate_rotate = parse_transform("translate(100,50) rotate(90)")
    rotate_translate = parse_transform("rotate(90) translate(100,50)")
    assert translate_rotate.apply(1, 0) == pytest.approx((100, 51))
    assert rotate_translate.apply(1, 0) == pytest.approx((-50, 101))


def test_nested_transforms_have_composed_world_transform():
    room = parsed("svg_nested_transforms.svg").document.groups[0].elements[0]
    assert room.transform.apply(0, 0) == pytest.approx((5, 3))
    assert room.world_transform.apply(0, 0) == pytest.approx((20, 26))


def test_transform_origin_and_box_are_preserved_with_warning():
    result = SVGDocumentParser().parse_string(
        '<svg><rect width="10" height="10" transform-origin="center" transform-box="fill-box"/></svg>')
    element = result.document.elements[0]
    assert (element.transform_origin, element.transform_box) == ("center", "fill-box")
    assert len(result.warnings) == 2


def test_all_basic_shapes_are_structured_and_polyline_stays_open():
    elements = {element.id: element for element in parsed("svg_shapes.svg").document.elements}
    assert elements["rect"].geometry["rx"] == 3
    assert elements["rect"].geometry["ry"] == 4
    assert elements["polygon"].geometry == {"points": [(0, 0), (10, 0), (10, 10)], "closed": True}
    assert elements["polyline"].geometry["closed"] is False
    assert elements["line"].geometry == {"x1": 1, "y1": 2, "x2": 3, "y2": 4, "closed": False}
    assert elements["circle"].geometry == {"cx": 10, "cy": 20, "r": 5}
    assert elements["ellipse"].geometry == {"cx": 30, "cy": 40, "rx": 8, "ry": 4}


def test_path_parser_recognizes_all_commands_and_relative_variants():
    path = parsed("svg_paths.svg").document.elements[0]
    commands = path.geometry["commands"]
    assert {command.command.upper() for command in commands} == set("MLHVCSQTAZ")
    assert any(command.relative for command in commands)
    assert any(not command.relative for command in commands)
    assert path.geometry["closed"] is True


def test_path_repeated_moveto_pairs_become_lineto():
    commands = parse_path_data("M 0 0 10 10 20 20")
    assert [command.command for command in commands] == ["M", "L", "L"]


def test_unsupported_elements_warn_but_supported_geometry_survives():
    result = parsed("svg_unsupported_elements.svg")
    assert [element.tag for element in result.document.elements] == ["rect"]
    assert {"text", "image"}.issubset(result.unsupported_features)
    assert "external-reference" in result.unsupported_features
    assert len(result.warnings) == 3


def test_doctype_entities_are_rejected_without_resolution():
    result = SVGDocumentParser().parse_string(
        '<!DOCTYPE svg [<!ENTITY x SYSTEM "file:///etc/passwd">]><svg><text>&x;</text></svg>')
    assert not result.ok
    assert "not allowed" in result.errors[0]
