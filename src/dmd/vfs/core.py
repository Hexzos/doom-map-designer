"""Original read-only idTech4 VFS backed by directories and ZIP-compatible PK4s."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path,PurePosixPath,PureWindowsPath
from time import perf_counter
from zipfile import BadZipFile,ZipFile,ZipInfo
import threading

class VfsError(ValueError):pass
def normalize_virtual_path(value:str)->str:
    raw=str(value).replace("\\","/").strip()
    if not raw or raw.startswith("/") or PureWindowsPath(raw).drive:raise VfsError("VFS_PATH_INVALID")
    parts=PurePosixPath(raw).parts
    if any(part in {"",".",".."} for part in parts):raise VfsError("VFS_PATH_INVALID")
    return "/".join(parts)

@dataclass(frozen=True)
class VfsDiagnostic:code:str;message:str;severity:str="WARNING";source:str|None=None;virtual_path:str|None=None
@dataclass(frozen=True)
class VirtualFileInfo:virtual_path:str;source_id:str;source_kind:str;priority:int;size:int;compressed_size:int|None=None;mtime_ns:int|None=None
@dataclass(frozen=True)
class ResolvedVirtualFile:virtual_path:str;winning_source:str;info:VirtualFileInfo;shadowed_sources:tuple[str,...]=()

class ArchiveSource:
    source_id:str;source_kind:str
    def contains(self,path):return self.stat(path) is not None
    def open_binary(self,path):raise NotImplementedError
    def open_text(self,path,encoding="utf-8"):
        data=self.open_binary(path)
        try:return data.decode(encoding)
        except UnicodeDecodeError:
            try:return data.decode("cp1252")
            except UnicodeDecodeError as exc:raise VfsError("TEXT_DECODE_FAILED") from exc
    def stat(self,path):raise NotImplementedError
    def iter_files(self,prefix=""):raise NotImplementedError
    def close(self):pass

class DirectoryArchive(ArchiveSource):
    def __init__(self,root,source_id=None,source_kind="DIRECTORY"):
        self.root=Path(root);self.source_id=source_id or self.root.name or "loose";self.source_kind=source_kind;self._entries={}
        if self.root.is_dir():
            for path in sorted((p for p in self.root.rglob("*") if p.is_file()),key=lambda p:p.as_posix().lower()):
                virtual=normalize_virtual_path(path.relative_to(self.root).as_posix());self._entries.setdefault(virtual.lower(),(virtual,path))
    def _entry(self,path):
        try:return self._entries.get(normalize_virtual_path(path).lower())
        except VfsError:return None
    def open_binary(self,path):
        entry=self._entry(path)
        if not entry:raise FileNotFoundError(str(path))
        return entry[1].read_bytes()
    def stat(self,path):
        entry=self._entry(path)
        if not entry:return None
        value=entry[1].stat();return VirtualFileInfo(entry[0],self.source_id,self.source_kind,0,value.st_size,None,value.st_mtime_ns)
    def iter_files(self,prefix=""):
        prefix=str(prefix).replace("\\","/").lstrip("/").lower();return tuple(value[0] for key,value in self._entries.items() if key.startswith(prefix))

class Pk4Archive(ArchiveSource):
    """Indexes central-directory metadata; each read opens only its requested entry."""
    SUPPORTED={0,8}
    def __init__(self,path,source_id=None,source_kind="PK4"):
        self.path=Path(path);self.source_id=source_id or self.path.name;self.source_kind=source_kind;self._entries={};self.diagnostics=[];self._lock=threading.RLock()
        try:
            with ZipFile(self.path,"r") as archive:
                for info in archive.infolist():
                    if info.is_dir():continue
                    try:virtual=normalize_virtual_path(info.filename)
                    except VfsError:self.diagnostics.append(VfsDiagnostic("VFS_PATH_INVALID",f"Rejected unsafe archive entry: {info.filename}","ERROR",self.source_id));continue
                    if info.compress_type not in self.SUPPORTED:self.diagnostics.append(VfsDiagnostic("ARCHIVE_UNSUPPORTED_COMPRESSION",f"Unsupported compression method {info.compress_type}","ERROR",self.source_id,virtual));continue
                    self._entries.setdefault(virtual.lower(),(virtual,info))
        except BadZipFile as exc:raise VfsError("ARCHIVE_INVALID_ZIP") from exc
        except OSError as exc:raise VfsError("ARCHIVE_OPEN_FAILED") from exc
    def _entry(self,path):
        try:return self._entries.get(normalize_virtual_path(path).lower())
        except VfsError:return None
    def open_binary(self,path):
        entry=self._entry(path)
        if not entry:raise FileNotFoundError(str(path))
        try:
            with self._lock,ZipFile(self.path,"r") as archive:return archive.read(entry[1])
        except (BadZipFile,OSError,RuntimeError) as exc:raise VfsError("ARCHIVE_ENTRY_READ_FAILED") from exc
    def stat(self,path):
        entry=self._entry(path)
        if not entry:return None
        info:ZipInfo=entry[1];return VirtualFileInfo(entry[0],self.source_id,self.source_kind,0,info.file_size,info.compress_size,self.path.stat().st_mtime_ns)
    def iter_files(self,prefix=""):
        prefix=str(prefix).replace("\\","/").lstrip("/").lower();return tuple(value[0] for key,value in self._entries.items() if key.startswith(prefix))

class VirtualFileSystem:
    def __init__(self):self._mounts=[];self._index={};self._diagnostics=[];self._configuration_diagnostics=[];self.scan_ms=0.0
    def add_diagnostic(self,value):self._configuration_diagnostics.append(value)
    def mount(self,source:ArchiveSource,priority=0):self._mounts.append((int(priority),len(self._mounts),source));self._reindex();return source
    def unmount(self,source_id):
        removed=[source for _p,_o,source in self._mounts if source.source_id==source_id];self._mounts=[value for value in self._mounts if value[2].source_id!=source_id]
        for source in removed:source.close()
        self._reindex()
    def close(self):
        for _priority,_order,source in self._mounts:source.close()
        self._mounts.clear();self._index.clear()
    def _reindex(self):
        started=perf_counter();index={};diagnostics=[]
        for priority,order,source in self._mounts:
            diagnostics.extend(getattr(source,"diagnostics",()))
            for path in source.iter_files():
                info=source.stat(path);info=VirtualFileInfo(info.virtual_path,info.source_id,info.source_kind,priority,info.size,info.compressed_size,info.mtime_ns);index.setdefault(path.lower(),[]).append((priority,order,source,info))
        for values in index.values():values.sort(key=lambda value:(value[0],value[1]),reverse=True)
        for values in index.values():
            if len(values)>1:diagnostics.append(VfsDiagnostic("OVERRIDDEN_ASSET",f"{values[0][3].virtual_path} overrides {len(values)-1} lower-priority source(s)","INFO",values[0][2].source_id,values[0][3].virtual_path))
        self._index=index;self._diagnostics=diagnostics;self.scan_ms=(perf_counter()-started)*1000
    def resolve(self,path):
        virtual=normalize_virtual_path(path);values=self._index.get(virtual.lower())
        if not values:return None
        winner=values[0];return ResolvedVirtualFile(winner[3].virtual_path,winner[2].source_id,winner[3],tuple(value[2].source_id for value in values[1:]))
    def contains(self,path):return self.resolve(path) is not None
    def _source(self,path):
        virtual=normalize_virtual_path(path);values=self._index.get(virtual.lower())
        if not values:raise FileNotFoundError(virtual)
        return values[0][2],values[0][3].virtual_path
    def open_binary(self,path):source,virtual=self._source(path);return source.open_binary(virtual)
    def open_text(self,path,encoding="utf-8"):source,virtual=self._source(path);return source.open_text(virtual,encoding)
    def get_info(self,path):resolved=self.resolve(path);return resolved.info if resolved else None
    def iter_files(self,prefix="",extension=None):
        prefix=str(prefix).replace("\\","/").lstrip("/").lower();extension=extension.lower() if extension else None
        return tuple(sorted((values[0][3].virtual_path for key,values in self._index.items() if key.startswith(prefix) and (not extension or key.endswith(extension))),key=str.lower))
    def reload(self):
        records=list(self._mounts);self._mounts=[];reload_diagnostics=[]
        for priority,order,source in records:
            try:source=Pk4Archive(source.path,source.source_id,source.source_kind) if isinstance(source,Pk4Archive) else DirectoryArchive(source.root,source.source_id,source.source_kind)
            except VfsError as exc:reload_diagnostics.append(VfsDiagnostic(str(exc),f"Could not reload {source.source_id}","ERROR",source.source_id));continue
            self._mounts.append((priority,order,source))
        self._reindex();self._diagnostics.extend(reload_diagnostics);return self.stats()
    def diagnostics(self):return tuple((*self._configuration_diagnostics,*self._diagnostics))
    def stats(self):return {"mounted_sources":len(self._mounts),"mounted_directories":sum(isinstance(v[2],DirectoryArchive) for v in self._mounts),"mounted_pk4":sum(isinstance(v[2],Pk4Archive) for v in self._mounts),"indexed_files":len(self._index),"override_count":sum(len(v)-1 for v in self._index.values()),"scan_ms":self.scan_ms}
