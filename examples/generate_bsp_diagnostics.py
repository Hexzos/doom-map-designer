from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"

sys.path.insert(0, str(SRC_DIR))


from dmd.diagnostics.bsp_isolation import generate_bsp_isolation_maps


def main() -> None:
    output_directory = PROJECT_ROOT / "examples" / "generated" / "diagnostics"
    for report in generate_bsp_isolation_maps(output_directory):
        print(
            f"Test {report.name}: {report.world_brushes} world brushes, "
            f"{report.entities} entities, "
            f"{report.coincident_plane_candidates} coincident-plane candidates"
        )


if __name__ == "__main__":
    main()
