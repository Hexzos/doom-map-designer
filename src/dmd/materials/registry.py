"""VFS-backed idTech4 material discovery without shader evaluation."""
from __future__ import annotations
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from time import perf_counter
import re
from .coverage import classify_coverage
from dmd.vfs import DirectoryArchive,Doom3GameProfile,VirtualFileSystem,build_game_vfs

@dataclass(frozen=True)
class MaterialDiagnostic:code:str;message:str;severity:str="WARNING";source:str|None=None
@dataclass(frozen=True)
class MaterialEntry:
    name:str;source_file:str;source_kind:str;precedence:int;preview_state:str="PREVIEW_UNAVAILABLE";preview_image:str|None=None;vfs_source:str|None=None;shadowed_sources:tuple[str,...]=();definition:str=""
    @cached_property
    def coverage_info(self):return classify_coverage(self.definition)
    @property
    def coverage(self):return self.coverage_info[0]
    @property
    def coverage_reason(self):return self.coverage_info[1]
@dataclass(frozen=True)
class MaterialRegistryReport:
    files_scanned:int;materials_indexed:int;duplicates_resolved:int;elapsed_ms:float;diagnostics:tuple[MaterialDiagnostic,...]=()

class TextureResolver:
    EXTENSIONS=(".tga",".jpg",".jpeg",".dds")
    def __init__(self,vfs):self.vfs=vfs
    def resolve(self,logical_path):
        path=str(logical_path).strip().replace("\\","/")
        if not path:return None
        candidates=(path,) if Path(path).suffix else tuple(path+ext for ext in self.EXTENSIONS)
        return next((self.vfs.resolve(value) for value in candidates if self.vfs.contains(value)),None)
    def open_binary(self,logical_path):
        value=self.resolve(logical_path);return self.vfs.open_binary(value.virtual_path) if value else None

class MaterialRegistry:
    """Material declarations resolve using the same VFS precedence as assets."""
    _HEADER=re.compile(r"(?m)^\s*([^\s/{][^\r\n{]*?)\s*\{")
    _PREVIEW_DIRECTIVES=("qer_editorimage","diffusemap","map","specularmap","bumpmap")
    def __init__(self,paths=(),vfs=None):
        self.paths=tuple(self._path_record(value,index) for index,value in enumerate(paths));self.vfs=vfs or self._vfs_from_paths();self._material_prefix="" if self.paths else "materials/";self.entries={};self.report=MaterialRegistryReport(0,0,0,0.0);self._signature=None;self.textures=TextureResolver(self.vfs)
    @staticmethod
    def _path_record(value,index):
        if isinstance(value,dict):return Path(value["path"]),str(value.get("kind","MOD")),int(value.get("precedence",index))
        return Path(value),"BASE" if index==0 else "MOD",index
    def _vfs_from_paths(self):
        value=VirtualFileSystem()
        for path,kind,precedence in self.paths:
            root=path.parent if path.is_file() else path;value.mount(DirectoryArchive(root,f"{kind}:{root.name}",kind),precedence)
        return value
    @classmethod
    def from_profile(cls,profile,local_game_root=None):
        configured=list(profile.get("material_paths") or [])
        if configured:return cls(configured)
        game_profile=Doom3GameProfile(name=profile.get("name","doom3_default"),base_directory=profile.get("base_path","base"))
        return cls(vfs=build_game_vfs(local_game_root or profile.get("game_root"),game_profile,mod=profile.get("mod"),mod_base=profile.get("mod_base")))
    @staticmethod
    def _blocks(text):
        clean=re.sub(r"/\*.*?\*/|//[^\r\n]*","",text,flags=re.S);result=[]
        for match in MaterialRegistry._HEADER.finditer(clean):
            depth=0;end=None
            for index in range(match.end()-1,len(clean)):
                if clean[index]=="{":depth+=1
                elif clean[index]=="}":
                    depth-=1
                    if depth==0:end=index+1;break
            if end:result.append((match.group(1).strip().replace("\\","/"),clean[match.start():end]))
        return result
    def discover(self,force=False):
        started=perf_counter();diagnostics=[];duplicates=0;files=self.vfs.iter_files(self._material_prefix,extension=".mtr");signature=tuple((path,self.vfs.get_info(path).source_id,self.vfs.get_info(path).mtime_ns,self.vfs.get_info(path).size) for path in files)
        if not force and signature==self._signature:return self.report
        entries={}
        for path in files:
            resolved=self.vfs.resolve(path)
            try:text=self.vfs.open_text(path)
            except (OSError,ValueError,UnicodeError) as exc:diagnostics.append(MaterialDiagnostic("MATERIAL_SOURCE_UNAVAILABLE",str(exc),"ERROR",path));continue
            blocks=self._blocks(text)
            if text.count("{")!=text.count("}"):diagnostics.append(MaterialDiagnostic("MATERIAL_DECLARATION_FAILED","Unbalanced material declaration braces.","ERROR",path))
            for name,definition in blocks:
                if not name or any(ch.isspace() for ch in name):continue
                key=name.lower();old=entries.get(key);duplicates+=int(old is not None)
                if old and resolved.info.priority<old.precedence:continue
                candidates=[]
                for directive in self._PREVIEW_DIRECTIVES:
                    candidates.extend(re.findall(rf"(?i)\b{directive}\s+([^\s{{}}]+)",definition))
                candidates=tuple(value.strip('"') for value in candidates if not value.startswith(("$","_","(")))
                resolved_preview=next(((candidate,self.textures.resolve(candidate)) for candidate in candidates if self.textures.resolve(candidate)),None);preview,texture=resolved_preview if resolved_preview else (candidates[0],None) if candidates else (None,None)
                state="PREVIEW_READY" if texture else "PREVIEW_UNSUPPORTED" if preview and Path(preview).suffix.lower() not in TextureResolver.EXTENSIONS else "PREVIEW_MISSING" if preview else "PREVIEW_UNAVAILABLE"
                entries[key]=MaterialEntry(name,path,resolved.info.source_kind,resolved.info.priority,state,texture.virtual_path if texture else preview,resolved.winning_source,resolved.shadowed_sources,definition)
        if duplicates:diagnostics.append(MaterialDiagnostic("MATERIAL_OVERRIDE_RESOLVED",f"{duplicates} duplicate/override declaration(s) resolved using VFS precedence.","INFO"))
        diagnostics.extend(MaterialDiagnostic(item.code,item.message,item.severity,item.source) for item in self.vfs.diagnostics());self.entries=entries;self._signature=signature;self.report=MaterialRegistryReport(len(files),len(entries),duplicates,(perf_counter()-started)*1000,tuple(diagnostics));return self.report
    def reload(self):self.vfs.reload();self._signature=None;return self.discover(force=True)
    def resolve(self,name):return self.entries.get(str(name).strip().lower())
    def search(self,query="",source_kind=None):
        needle=query.strip().lower();values=(value for value in self.entries.values() if needle in value.name.lower())
        if source_kind:values=(value for value in values if value.source_kind==source_kind)
        return tuple(sorted(values,key=lambda value:value.name.lower()))
    @staticmethod
    def is_texture_entry(entry):
        # Browser filtering only: retain every declaration in the authoritative registry.
        image_extensions={".tga",".jpg",".jpeg",".dds",".png",".bmp",".webp"}
        name=entry.name.lower()
        suffix=Path(name).suffix
        if suffix and suffix not in image_extensions:return False
        return (name.startswith("textures/") or
                bool(entry.preview_image and Path(entry.preview_image).suffix.lower() in image_extensions))
    def preview_bytes(self,name):
        entry=self.resolve(name);return self.vfs.open_binary(entry.preview_image) if entry and entry.preview_state=="PREVIEW_READY" else None
    def diagnostics(self):return self.report.diagnostics
