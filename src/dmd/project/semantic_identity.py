"""Mapper-facing semantic identity derived from authoritative model state."""
import re
from dmd.project.authoring import display_kind

_AUTO=re.compile(r"^(DMD|Imported SVG|Drawn) (Reference|Room|Corridor|Solid|Void|Negative|Vertical Connector)(?: \d+)?$",re.I)

def automatic_name_origin(obj):
    match=_AUTO.match(str(obj.name));return match.group(1) if match else "DMD"

def effective_semantic_name(obj,index=1):
    if obj.properties.get("display_name_origin")=="USER":return obj.name
    if obj.properties.get("display_name_origin") is None and not _AUTO.match(str(obj.name)):return obj.name
    return f"{automatic_name_origin(obj)} {display_kind(obj.kind).replace('_',' ').title()} {int(index)}"
