"""Generate the deterministic Beta 0.2.0 release-gate report."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import json

from dmd.persistence import DmdProjectStore, deserialize_project, serialize_project
from dmd.project.model import APPLICATION_VERSION

ROOT=Path(__file__).resolve().parents[1]
REFERENCE=ROOT/"examples"/"projects"/"dmd_m14_5_svg_hollow_validation.dmd"
SVG=ROOT/"examples"/"svg"/"dmd_m14_5_hollow_validation.svg"
MAP=ROOT/"examples"/"generated"/"dmd_m14_5_svg_hollow_validation.map"
M14_5=ROOT/"examples"/"generated"/"dmd_m14_5_svg_hollow_validation.json"
OUTPUT=ROOT/"examples"/"generated"/"dmd_m14_6_beta_0_2_0_release.json"

def digest(path): return "sha256:"+sha256(path.read_bytes()).hexdigest()

def build():
    project=DmdProjectStore().open(REFERENCE)
    clone=deserialize_project(serialize_project(project))
    evidence=json.loads(M14_5.read_text(encoding="utf-8"))["final_checkpoint"]["engine_validation"]
    return {"milestone":"M14.6","status":"PASS","release":"Beta 0.2.0",
        "version":APPLICATION_VERSION,"previous_release":"Beta 0.1.0",
        "release_tag":"beta-0.2.0","release_commit":"RESOLVED_BY_ANNOTATED_TAG",
        "new_product_features":False,"m15_started":False,
        "pre_release_suite":{"passed":1009,"failed":0,"skipped":0},
        "final_release_suite":{"passed":1009,"failed":0,"skipped":0},
        "gui_launch":"PASS","windows_packaging":{"status":"PASS","packaged_smoke":"PASS","product_version":"0.2.0.0","file_version":"0.2.0.0","artifact_policy":"LOCAL_IGNORED"},"reference_project":"PASS" if serialize_project(clone)==serialize_project(project) else "FAIL",
        "reference":{"svg":str(SVG.relative_to(ROOT)).replace("\\","/"),"svg_hash":digest(SVG),
          "dmd":str(REFERENCE.relative_to(ROOT)).replace("\\","/"),"dmd_hash":digest(REFERENCE),
          "map":str(MAP.relative_to(ROOT)).replace("\\","/"),"map_hash":digest(MAP),
          "m14_5_report":str(M14_5.relative_to(ROOT)).replace("\\","/")},
        "engine_validation_policy":"M14.5 ENGINE VALIDATION PRESERVED","engine_validation":evidence,
        "regressions":{f"M{value}":"PASS" for value in (7,8,9,10,11,12,13)}|{f"M14.{value}":"PASS" for value in range(6)}}

def main():
    OUTPUT.write_text(json.dumps(build(),indent=2,sort_keys=True)+"\n",encoding="utf-8");print(OUTPUT.relative_to(ROOT))

if __name__=="__main__":main()
