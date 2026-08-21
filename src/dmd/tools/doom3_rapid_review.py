"""D3.1 static visual review pack over the existing D3 sample population."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from html import escape
import json
from pathlib import Path
import re

from dmd.tools.doom3_validation import deterministic_sample, file_hash, read_jsonl, review_metrics


TARGETS = {"room":15,"corridor":15,"door":20,"step":15,"stair":10,"platform":10,
           "ambiguous":10,"unknown":5,"vertical":5,"stacked_architecture":15}
STATES = {"CONFIRMED","REJECTED","RECLASSIFIED","UNCERTAIN"}


def safe_name(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_.-]+","_",value)[:160]


def enrich(records: list[dict], kind: str) -> list[dict]:
    output=[]
    for item in records:
        value=dict(item); dims=value.get("dimensions_and_z",{})
        value["sample_map"]=value.get("map_name","")
        value["sample_confidence"]=value.get("d2_confidence","")
        value["sample_orientation"]=value.get("orientation","")
        value["sample_mode"]=value.get("dimensional_mode",dims.get("clear_height","<missing>"))
        value["sample_outlier"]="OUTLIER" if any(abs(float(v))>2048 for v in dims.values() if isinstance(v,(int,float))) else "COMMON_RANGE"
        if kind=="corridor": value["secondary_mode"]=dims.get("clear_height","<missing>")
        if kind=="door": value["resolved_opening"]="RESOLVED" if "opening_width" in dims else "UNRESOLVED"
        if kind=="stacked_architecture":
            signature=value.get("stack_signature",{}); value["stack_depth"]=signature.get("stack_depth",0)
            links=signature.get("overlap_metrics",[])
            value["irregular"]="YES" if any(link.get("overlap_larger",1)<.8 for link in links) else "NO"
            value["spanning"]="YES" if any(link.get("overlap_larger",1)<.5 and link.get("overlap_smaller",0)>=.7 for link in links) else "NO"
            value["vertical_connection"]=signature.get("vertical_connection","UNKNOWN")
        output.append(value)
    return output


def select_review(records: list[dict], kind: str, limit: int) -> list[dict]:
    records=enrich(records,kind)
    anchors=[]; seen=set()
    def pick(predicate):
        matches=[item for item in records if predicate(item) and item["candidate_id"] not in seen]
        if matches:
            item=deterministic_sample(matches,1,(),seed="dmd-doom3-d3.1-v1-anchor")[0]
            anchors.append(item); seen.add(item["candidate_id"])
    def near(item,field,target):
        try: return abs(float(item.get("dimensions_and_z",{}).get(field))-target)<=.01
        except (TypeError,ValueError): return False
    if kind=="room":
        for mode in (128,144,160,192,256): pick(lambda item,m=mode:near(item,"clear_height",m))
    if kind=="corridor":
        for mode in (32,64,96,128,144): pick(lambda item,m=mode:near(item,"clear_width",m))
        for mode in (128,160,168,192,256): pick(lambda item,m=mode:near(item,"clear_height",m))
    if kind=="door":
        for confidence in ("HIGH","MEDIUM","LOW","REVIEW_REQUIRED"): pick(lambda item,c=confidence:item["sample_confidence"]==c)
        for _ in range(4): pick(lambda item:item["resolved_opening"]=="RESOLVED")
    if kind=="stacked_architecture":
        for depth in (2,3,4,5): pick(lambda item,d=depth:item["stack_depth"]==d if d<5 else item["stack_depth"]>=d)
        for field,value in (("irregular","YES"),("spanning","YES"),("vertical_connection","PROBABLE")):
            pick(lambda item,f=field,v=value:item[f]==v)
        for confidence in ("HIGH","MEDIUM","LOW","REVIEW_REQUIRED"): pick(lambda item,c=confidence:item["sample_confidence"]==c)
    priority=["sample_confidence","sample_mode","sample_orientation","sample_outlier","sample_map"]
    if kind=="corridor": priority.insert(1,"secondary_mode")
    if kind=="door": priority.insert(0,"resolved_opening")
    if kind=="stacked_architecture": priority[:0]=["stack_depth","irregular","spanning","vertical_connection"]
    remaining=[item for item in records if item["candidate_id"] not in seen]
    fill=deterministic_sample(remaining,max(limit-len(anchors),0),tuple(priority),seed="dmd-doom3-d3.1-v1")
    return (anchors+fill)[:limit]


def bounds_svg(item: dict) -> str:
    bounds=item.get("bounding_box") or {}; dims=item.get("dimensions_and_z",{})
    width=max(float(bounds.get("max_x",1))-float(bounds.get("min_x",0)),1)
    depth=max(float(bounds.get("max_y",1))-float(bounds.get("min_y",0)),1)
    scale=min(180/width,110/depth); rw=max(width*scale,3); rh=max(depth*scale,3)
    height=float(dims.get("clear_height",dims.get("height",dims.get("top_z",0)-dims.get("bottom_z",0) if "top_z" in dims else 1)))
    height=max(abs(height),1); elev=min(height/4,105)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 150" role="img">
<rect width="420" height="150" fill="#10151d"/><text x="12" y="18" fill="#8da2b8" font-size="11">XY projection</text>
<rect x="{105-rw/2:.2f}" y="{78-rh/2:.2f}" width="{rw:.2f}" height="{rh:.2f}" fill="#247b86" fill-opacity=".42" stroke="#79d5dc"/>
<text x="215" y="18" fill="#8da2b8" font-size="11">elevation</text><line x1="220" y1="130" x2="405" y2="130" stroke="#3d4b5b"/>
<rect x="270" y="{130-elev:.2f}" width="85" height="{elev:.2f}" fill="#9b6ce0" fill-opacity=".42" stroke="#c6a7f5"/>
<text x="12" y="142" fill="#8da2b8" font-size="10">{width:g} × {depth:g} DU</text><text x="365" y="142" fill="#8da2b8" font-size="10">{height:g} DU</text></svg>'''


def stack_svg(item: dict) -> str:
    signature=item.get("stack_signature",{}); layers=signature.get("layers",[])
    if not layers: return bounds_svg(item)
    low=min(layer["z_range"][0] for layer in layers); high=max(layer["z_range"][1] for layer in layers); span=max(high-low,1)
    colors=("#49a6b2","#9b6ce0","#e09b58","#65b87a","#d96680","#6f8fe8")
    parts=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 190" role="img"><rect width="420" height="190" fill="#10151d"/>']
    for index,layer in enumerate(layers):
        z0,z1=layer["z_range"]; y1=170-(z0-low)/span*145; y0=170-(z1-low)/span*145
        area=max(float(layer.get("xy_area",1)),1); width=min(285,max(90,area**.5/4)); x=225-width/2
        parts.append(f'<rect x="{x:.1f}" y="{y0:.1f}" width="{width:.1f}" height="{max(y1-y0,4):.1f}" fill="{colors[index%len(colors)]}" fill-opacity=".45" stroke="{colors[index%len(colors)]}"/><text x="12" y="{(y0+y1)/2:.1f}" fill="#dbe7f3" font-size="11">{escape(str(layer.get("label",index+1)))} · {z0:g}–{z1:g}</text>')
    parts.append(f'<text x="12" y="15" fill="#8da2b8" font-size="11">STACK DEPTH {len(layers)} · geometric observation, not Deck semantics</text></svg>')
    return "".join(parts)


def analytical_svg(item: dict) -> str:
    return stack_svg(item) if item["candidate_type"]=="STACKED_ARCHITECTURE" else bounds_svg(item)


def locator(item: dict) -> dict:
    bounds=item.get("bounding_box") or {}; dims=item.get("dimensions_and_z",{})
    def midpoint(a,b): return (float(a)+float(b))/2
    x=midpoint(bounds.get("min_x",dims.get("center_x",0)),bounds.get("max_x",dims.get("center_x",0)))
    y=midpoint(bounds.get("min_y",dims.get("center_y",0)),bounds.get("max_y",dims.get("center_y",0)))
    z=midpoint(bounds.get("min_z",dims.get("floor_z",dims.get("bottom_z",dims.get("z_plane",0)))),bounds.get("max_z",dims.get("ceiling_z",dims.get("top_z",dims.get("z_plane",0)))))
    primitive_ids=re.findall(r"\|p(\d+)",item.get("source_measurement_ids",""))
    return {"map":item.get("map_name",""),"approximate_x":x,"approximate_y":y,"approximate_z":z,
            "entity_id":item.get("entity_id",""),"primitive_ids":primitive_ids}


def result_statistics(results: list[dict]) -> dict:
    valid=[item for item in results if item.get("review_state") in STATES]
    by_class=defaultdict(list)
    translated=[]
    for item in valid:
        by_class[item.get("candidate_type","UNKNOWN")].append(item)
        translated.append({"validation_state":item["review_state"]})
    return {"overall":review_metrics(translated),"per_class":{key:review_metrics([{"validation_state":item["review_state"]} for item in values]) for key,values in sorted(by_class.items())}}


def critical_gate(results: list[dict], required_classes: set[str] | None=None) -> dict:
    statistics=result_statistics(results); reviewed=statistics["overall"]["reviewed"]
    if not reviewed: return {"ready_for_d4":False,"reason":"NO_HUMAN_REVIEWS","critical_failures":[]}
    present={item.get("candidate_type") for item in results if item.get("review_state") in STATES}
    if required_classes and not required_classes <= present:
        return {"ready_for_d4":False,"reason":"INCOMPLETE_CLASS_COVERAGE","critical_failures":[]}
    failures=[]
    for kind,metrics in statistics["per_class"].items():
        failed=metrics["rejected"]+metrics["reclassified"]
        if metrics["reviewed"]>=5 and failed>=3 and failed/metrics["reviewed"]>=.5:
            failures.append({"candidate_type":kind,"failed":failed,"reviewed":metrics["reviewed"],"pattern":"repeated rejection/reclassification threshold"})
    return {"ready_for_d4":not failures,"reason":"CRITICAL_SYSTEMATIC_FAILURE" if failures else "SANITY_REVIEW_PASSED",
            "critical_failures":failures}


def html_document(records: list[dict]) -> str:
    cards=[]
    for index,item in enumerate(records):
        dims=escape(json.dumps(item.get("dimensions_and_z",{}),sort_keys=True)); loc=item["manual_locator"]
        cards.append(f'''<article class="card" data-id="{escape(item['candidate_id'])}"><header><span>{index+1:03d}</span><b>{escape(item['candidate_type'])}</b><em>{escape(item['d2_confidence'])}</em></header>
<h2>{escape(item['candidate_id'])}</h2><p class="map">{escape(item['map_name'])}</p><img src="svg/{escape(item['visual_file'])}" alt="Simplified analytical projection"/>
<dl><dt>D2 class</dt><dd>{escape(item['d2_classification'])}</dd><dt>Dimensions</dt><dd><code>{dims}</code></dd><dt>Reason</dt><dd>{escape(item.get('d2_reason',''))}</dd><dt>DoomEdit locator</dt><dd>{escape(loc['map'])} · X {loc['approximate_x']:g} · Y {loc['approximate_y']:g} · Z {loc['approximate_z']:g} · entity {escape(str(loc['entity_id'] or 'n/a'))} · primitives {escape(', '.join(loc['primitive_ids']) or 'n/a')}</dd></dl>
<div class="controls">{''.join(f'<button data-state="{state}">{state}</button>' for state in ('CONFIRMED','REJECTED','RECLASSIFIED','UNCERTAIN'))}</div><input class="reclass" placeholder="New class (required for RECLASSIFIED)"><textarea placeholder="Optional review note"></textarea><small>UNREVIEWED</small></article>''')
    data=json.dumps([{"candidate_id":item["candidate_id"],"candidate_type":item["candidate_type"]} for item in records])
    return f'''<!doctype html><html><head><meta charset="utf-8"><title>D3.1 Rapid Visual Review</title><style>
:root{{color-scheme:dark;font-family:system-ui;background:#0b0e13;color:#e6edf5}}body{{margin:0}}nav{{position:sticky;top:0;padding:14px 4vw;background:#111823ee;border-bottom:1px solid #263345;z-index:2;display:flex;gap:12px;align-items:center}}main{{display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:18px;padding:24px 4vw}}.card{{background:#151c26;border:1px solid #283649;border-radius:10px;padding:15px}}header{{display:flex;gap:12px;color:#9fb1c4}}header em{{margin-left:auto}}h2{{font-size:13px;overflow-wrap:anywhere}}.map{{color:#79d5dc}}img{{width:100%;background:#10151d;border-radius:6px}}dl{{display:grid;grid-template-columns:90px 1fr;gap:7px;font-size:12px}}dt{{color:#8da2b8}}dd{{margin:0;overflow-wrap:anywhere}}code{{white-space:normal}}button{{padding:7px;border:1px solid #40516a;background:#202b39;color:#e6edf5;border-radius:5px}}button.active{{background:#247b86;border-color:#79d5dc}}.controls{{display:flex;flex-wrap:wrap;gap:6px}}input,textarea{{box-sizing:border-box;width:100%;margin-top:8px;padding:8px;background:#0e141d;color:#e6edf5;border:1px solid #34445a}}textarea{{min-height:55px}}small{{display:block;margin-top:8px;color:#8da2b8}}
</style></head><body><nav><b>D3.1 Rapid Visual Review</b><span id="progress">0 / {len(records)} reviewed</span><button id="export">Export d3_1_reviews.jsonl</button><button id="clear">Clear local decisions</button></nav><main>{''.join(cards)}</main><script>
const identities={data};const key='dmd-d3-1-reviews';let reviews=JSON.parse(localStorage.getItem(key)||'{{}}');
function render(){{document.querySelectorAll('.card').forEach(card=>{{const r=reviews[card.dataset.id];card.querySelectorAll('button[data-state]').forEach(b=>b.classList.toggle('active',r&&r.review_state===b.dataset.state));card.querySelector('small').textContent=r?r.review_state:'UNREVIEWED';if(r){{card.querySelector('.reclass').value=r.optional_reclassification||'';card.querySelector('textarea').value=r.optional_note||''}}}});document.querySelector('#progress').textContent=Object.keys(reviews).length+' / {len(records)} reviewed'}}
document.querySelectorAll('.card').forEach(card=>{{card.querySelectorAll('button[data-state]').forEach(button=>button.onclick=()=>{{const reclass=card.querySelector('.reclass').value.trim();if(button.dataset.state==='RECLASSIFIED'&&!reclass){{alert('Enter a new class first.');return}}const meta=identities.find(x=>x.candidate_id===card.dataset.id);reviews[card.dataset.id]={{...meta,review_state:button.dataset.state,optional_reclassification:reclass,optional_note:card.querySelector('textarea').value.trim(),review_timestamp:new Date().toISOString()}};localStorage.setItem(key,JSON.stringify(reviews));render()}})}});
document.querySelector('#export').onclick=()=>{{const text=Object.values(reviews).map(x=>JSON.stringify(x)).join('\n')+'\n';const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{{type:'application/x-ndjson'}}));a.download='d3_1_reviews.jsonl';a.click()}};document.querySelector('#clear').onclick=()=>{{if(confirm('Clear local review decisions?')){{reviews={{}};localStorage.removeItem(key);render()}}}};render();</script></body></html>'''


def run_d31(d3_dir: Path, output_dir: Path) -> dict:
    output_dir.mkdir(parents=True,exist_ok=True); (output_dir/"data").mkdir(exist_ok=True); (output_dir/"svg").mkdir(exist_ok=True); (output_dir/"results").mkdir(exist_ok=True)
    source_paths={kind:d3_dir/f"{kind}_review.jsonl" for kind in TARGETS}
    before={kind:file_hash(path) for kind,path in source_paths.items()}
    selected=[]
    for kind,target in TARGETS.items(): selected.extend(select_review(read_jsonl(source_paths[kind]),kind,target))
    for item in selected:
        item["manual_locator"]=locator(item); name=safe_name(item["candidate_id"])+".svg"; item["visual_file"]=name
        (output_dir/"svg"/name).write_text(analytical_svg(item),encoding="utf-8")
    (output_dir/"data"/"review_records.json").write_text(json.dumps(selected,indent=2),encoding="utf-8")
    (output_dir/"index.html").write_text(html_document(selected),encoding="utf-8")
    result_path=output_dir/"results"/"d3_1_reviews.jsonl"
    if not result_path.exists(): result_path.write_text("",encoding="utf-8")
    results=read_jsonl(result_path); statistics=result_statistics(results); gate=critical_gate(results,set(item["candidate_type"] for item in selected))
    after={kind:file_hash(path) for kind,path in source_paths.items()}
    if before!=after: raise RuntimeError("D3 source records changed during D3.1")
    summary={"records_prepared":len(selected),"campaign_maps_represented":len({item["map_name"] for item in selected}),
             "records_by_class":dict(Counter(item["candidate_type"] for item in selected)),"human_validation":statistics,
             "critical_systematic_failures":gate["critical_failures"],"non_critical_limitations":["analytical bounding-box views omit textures and exact BSP occupancy","unresolved doors may still be valid Door classifications","small samples detect major failures rather than prove population accuracy"],
             "door_findings":[],"step_trim_findings":[],"room_corridor_findings":[],"stacked_architecture_findings":[],
             "d2_modified":False,"d3_modified":False,"dmd_presets_generated":0,"dmd_deck_semantics_generated":0,"doom3_map_files_modified":False,
             "ready_for_d4":gate["ready_for_d4"],"gate_reason":gate["reason"],"review_artifact":str(output_dir/"index.html")}
    (output_dir/"d3_1_summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    return summary


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("--d3-analysis",type=Path,required=True); parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args(argv); print(json.dumps(run_d31(args.d3_analysis.resolve(),args.output.resolve()),indent=2))


if __name__=="__main__": main()
