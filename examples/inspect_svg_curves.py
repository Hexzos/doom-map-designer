"""Print M7.2 parametric geometry; this does not generate a Doom map."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.importers.svg_curve_adapter import SVGCurveAdapter
from dmd.importers.svg_importer import SVGDocumentParser
from dmd.importers.svg_suitability import SVGStructuralSuitabilityAnalyzer


def main():
    source = ROOT / "examples" / "svg" / "dmd_m7_2_curves.svg"
    parsed = SVGDocumentParser().parse_file(source)
    report = SVGStructuralSuitabilityAnalyzer().analyze(parsed)
    result = SVGCurveAdapter().convert(report)
    for path in result.paths:
        print(f"{path.id} closed={path.closed}")
        for segment in path.segments:
            bounds = segment.bounds
            print(
                f"  {type(segment).__name__} {segment.id} "
                f"bounds=({bounds.min_x:.3f},{bounds.min_y:.3f})-"
                f"({bounds.max_x:.3f},{bounds.max_y:.3f}) "
                f"t0={segment.tangent_at(0)} t1={segment.tangent_at(1)}"
            )


if __name__ == "__main__":
    main()
