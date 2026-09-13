"""M15.4-M1 opt-in structured timings for the real authoring pipeline."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass,field
from time import perf_counter_ns
from hashlib import sha256

_active=ContextVar("dmd_performance_trace",default=None)

@dataclass
class PerformanceStage:
    name:str;elapsed_ms:float=0.0;invocation_count:int=0;input_count:int|None=None;output_count:int|None=None;metadata:dict=field(default_factory=dict)
    def as_dict(self):return {"name":self.name,"elapsed_ms":round(self.elapsed_ms,6),"invocation_count":self.invocation_count,"input_count":self.input_count,"output_count":self.output_count,"metadata":self.metadata}

@dataclass
class PerformanceTrace:
    operation:str;project_revision:str;selected_object_count:int;metadata:dict=field(default_factory=dict);stages:dict=field(default_factory=dict);total_ms:float=0.0
    def record(self,name,elapsed_ms,input_count=None,output_count=None,metadata=None):
        value=self.stages.setdefault(name,PerformanceStage(name));value.elapsed_ms+=elapsed_ms;value.invocation_count+=1
        if input_count is not None:value.input_count=(value.input_count or 0)+input_count
        if output_count is not None:value.output_count=(value.output_count or 0)+output_count
        if metadata:value.metadata.update(metadata)
    def as_dict(self):return {"operation":self.operation,"project_revision":self.project_revision,"selected_object_count":self.selected_object_count,"stages":[value.as_dict() for value in self.stages.values()],"total_ms":round(self.total_ms,6),"metadata":self.metadata}
    def format(self):
        rows=[f"Performance {self.operation} · {self.selected_object_count} objects"];rows.extend(f"  {v.name:<20} {v.elapsed_ms:9.3f} ms  {v.invocation_count:4d}x" for v in self.stages.values());rows.append(f"  {'TOTAL':<20} {self.total_ms:9.3f} ms");return "\n".join(rows)

@contextmanager
def performance_trace(operation,project_revision,selected_object_count,**metadata):
    trace=PerformanceTrace(str(operation),str(project_revision),int(selected_object_count),dict(metadata));token=_active.set(trace);start=perf_counter_ns()
    try:yield trace
    finally:trace.total_ms=(perf_counter_ns()-start)/1_000_000;_active.reset(token)

@contextmanager
def performance_stage(name,input_count=None,output_count=None,**metadata):
    trace=_active.get()
    if trace is None:yield;return
    start=perf_counter_ns()
    try:yield
    finally:trace.record(str(name),(perf_counter_ns()-start)/1_000_000,input_count,output_count,metadata)

def active_performance_trace():return _active.get()

def project_performance_revision(project):
    semantic=[(o.id,o.kind,o.deck_id,o.footprint,o.base_z,o.height,o.thickness,o.construction,repr(o.properties)) for o in project.semantic_world.objects];physical=[(o.id,tuple((p.a,p.b,p.c,p.d) for b in o.brushes for p in b.planes),repr(o.properties)) for o in project.physical_world.objects];return "sha256:"+sha256(repr((semantic,physical)).encode()).hexdigest()
