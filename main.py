"""Start the editor from a source checkout."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

if __name__ == "__main__":
    from multiprocessing import freeze_support
    freeze_support()
    from dmd.gui.application import main
    raise SystemExit(main())
