"""Portable idTech4 profile plus local installation discovery."""
from dataclasses import dataclass
from pathlib import Path
from .core import DirectoryArchive,Pk4Archive,VfsDiagnostic,VfsError,VirtualFileSystem

@dataclass(frozen=True)
class Doom3GameProfile:
    name:str="doom3_default";base_directory:str="base";archive_types:tuple[str,...]=("pk4",);material_directories:tuple[str,...]=("materials",);texture_extensions:tuple[str,...]=(".tga",".jpg",".jpeg",".dds");technical_materials:tuple[str,...]=("textures/common/caulk","textures/editor/visportal")

def build_game_vfs(game_root,profile=None,mod=None,mod_base=None):
    profile=profile or Doom3GameProfile();vfs=VirtualFileSystem();root=Path(game_root).expanduser() if game_root else None
    if not root or not root.is_dir():vfs.add_diagnostic(VfsDiagnostic("GAME_ROOT_NOT_FOUND","Configure a valid Doom 3 Game Root.","WARNING"));return vfs
    for scope,name,scope_priority in (("BASE",profile.base_directory,0),("MOD_BASE",mod_base,1000),("MOD",mod,2000)):
        if not name:continue
        directory=root/name
        if not directory.is_dir():vfs.add_diagnostic(VfsDiagnostic("BASE_PATH_NOT_FOUND" if scope=="BASE" else "SEARCH_PATH_NOT_FOUND",f"{scope} directory is unavailable.","WARNING",scope));continue
        archives=sorted((path for path in directory.iterdir() if path.is_file() and path.suffix.lower().lstrip(".") in profile.archive_types),key=lambda path:path.name.lower())
        if scope=="BASE" and not archives:vfs.add_diagnostic(VfsDiagnostic("NO_PK4_FOUND","No PK4 archives were found in the Doom 3 base directory.","WARNING",str(directory)))
        for index,path in enumerate(archives):
            try:vfs.mount(Pk4Archive(path,f"{scope}:{path.name}",f"{scope}_PK4"),scope_priority+index)
            except VfsError as exc:vfs.add_diagnostic(VfsDiagnostic(str(exc),f"Unable to mount {path.name}","ERROR",f"{scope}:{path.name}"))
        vfs.mount(DirectoryArchive(directory,f"{scope}:Loose Files",f"{scope}_LOOSE"),scope_priority+500)
    return vfs
