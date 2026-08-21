"""Token-level audit of every patchDef2 primitive in generated reference maps."""

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.exporters.patch_syntax_validator import PatchSyntaxError, validate_patch_primitive


def audit(path: Path):
    lines = path.read_text(encoding="utf-8").splitlines()
    records = []
    index = 0
    while index < len(lines):
        match = re.match(r"\s*//\s*primitive\s+(\d+)", lines[index])
        if not match:
            index += 1
            continue
        start, probe, depth = index, index + 1, 0
        while probe < len(lines):
            depth += lines[probe].count("{") - lines[probe].count("}")
            if probe > index + 1 and depth == 0:
                break
            probe += 1
        block = "\n".join(lines[start + 1:probe + 1])
        if "patchDef2" in block:
            identifier = re.search(r"//\s*patchSurface\s+(\S+)", block)
            try:
                syntax = validate_patch_primitive(block)
                records.append((int(match.group(1)), identifier.group(1) if identifier else None,
                                start + 1, probe + 1, syntax, None))
            except PatchSyntaxError as exc:
                records.append((int(match.group(1)), identifier.group(1) if identifier else None,
                                start + 1, probe + 1, None, str(exc)))
        index = probe + 1
    return records


def main():
    for relative in sys.argv[1:]:
        path = ROOT / relative
        records = audit(path)
        print(path.name)
        for primitive, identifier, start, end, syntax, error in records:
            if syntax:
                print(f"  primitive={primitive} id={identifier} lines={start}-{end} "
                      f"grid={syntax.width}x{syntax.height} groups={syntax.control_groups} "
                      f"points={syntax.control_points} status=PASS")
            else:
                print(f"  primitive={primitive} id={identifier} lines={start}-{end} status=FAIL {error}")


if __name__ == "__main__":
    main()
