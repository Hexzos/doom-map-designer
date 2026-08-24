"""Create the deterministic M14.3 selective physical rebuild reference project."""

from pathlib import Path

from dmd.core.deck import Deck
from dmd.persistence import DmdProjectStore
from dmd.project import DMDProject,ImportSession,ImportState,SemanticObject,SourceRecord,SourceType,Transform2D,dmd_created_properties

ROOT=Path(__file__).resolve().parents[1];OUTPUT=ROOT/"examples"/"projects"/"dmd_m14_3_reference.dmd"

def build_project():
    project=DMDProject.new("DMD M14.3 Selective Physical Rebuild",project_id="project:m14-3-reference")
    project.add_deck(Deck("deck_1","Deck 1",0,0));project.add_deck(Deck("deck_2","Deck 2",1,256))
    source=SourceRecord("source:m14-3",SourceType.SVG,"../sources/m14_3_reference.svg","m14_3_reference.svg","sha256:m14-3",{"source_identity":"m14-3-reference"});project.add_source(source)
    specs=(
      ("semantic:room-a","Room_A","ROOM","deck_1",((0,0),(192,0),(192,160),(0,160)),0,160,16,"HOLLOW"),
      ("semantic:corridor-a","Corridor_A","CORRIDOR","deck_1",((192,48),(352,48),(352,112),(192,112)),0,160,8,"HOLLOW"),
      ("semantic:room-b","Room_B","ROOM","deck_1",((352,0),(544,0),(560,16),(560,160),(352,160)),0,160,4,"HOLLOW"),
      ("semantic:solid-a","Solid_A","STRUCTURAL_SOLID","deck_1",((64,208),(128,208),(128,272),(64,272)),0,128,8,"SOLID"),
      ("semantic:room-c","Room_C","ROOM","deck_2",((0,0),(192,0),(192,160),(0,160)),256,160,16,"HOLLOW"),)
    for object_id,name,kind,deck,points,z,height,thickness,construction in specs:
        props=dmd_created_properties("REFERENCE");props.update(source_geometry_identity=f"m14-3:{object_id}",semantic_source="USER_REVIEW",confidence="HIGH")
        project.semantic_world.objects.append(SemanticObject(object_id,name,kind,deck,source.id,name,points,z,height,thickness,construction,properties=props))
    ids=[obj.id for obj in project.semantic_world.objects];project.imports.append(ImportSession("import:m14-3",source.id,ImportState.RESOLVED,Transform2D(),ids,[],{"deck_assignment":"reviewed"},{"source_identity":"m14-3-reference"}))
    project.semantic_world.relationships=[{"id":"relationship:room-b-corridor","kind":"OPENING_BOUNDARY","source_id":"semantic:room-b","target_id":"semantic:corridor-a"}]
    return project

def main():DmdProjectStore().save_as(build_project(),OUTPUT);print(OUTPUT.relative_to(ROOT))
if __name__=="__main__":main()
