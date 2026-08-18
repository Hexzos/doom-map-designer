from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dmd.importers.svg_level_export import export_svg_to_map


def main() -> None:
    result = export_svg_to_map(
        PROJECT_ROOT / "examples" / "svg" / "dmd_m6_6_end_to_end.svg",
        PROJECT_ROOT / "examples" / "generated" / "dmd_m6_6_svg_end_to_end.map",
    )
    print(
        f"{result.export_status.value}: {result.statistics.objects_exported} objects, "
        f"{result.statistics.brush_count} world brushes"
    )
    if result.export_path is None:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
