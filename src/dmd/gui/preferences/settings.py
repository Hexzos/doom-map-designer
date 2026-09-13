from enum import Enum
from pathlib import Path

from PySide6.QtCore import QSettings,QStandardPaths


class NavigationProfile(str,Enum):
    DMD_STANDARD="DMD Standard";CAD_VECTOR="CAD / Vector";BLENDER="Blender";CLASSIC_RADIANT="Classic Radiant"


PROFILE_BINDINGS={
    NavigationProfile.DMD_STANDARD:{"zoom":"wheel","pan":"middle-drag","orbit":"alt-middle-drag","forward":"Up","backward":"Down","strafe_left":"Left","strafe_right":"Right","up":"PageUp","down":"PageDown","look":"right-drag"},
    NavigationProfile.CAD_VECTOR:{"zoom":"wheel-cursor","pan":"middle-drag","frame":"F"},
    NavigationProfile.BLENDER:{"zoom":"wheel","pan":"shift-middle-drag","orbit":"middle-drag"},
    NavigationProfile.CLASSIC_RADIANT:{"zoom":"wheel","pan":"right-drag","look":"right-drag"},
}


class EditorPreferences:
    LAYOUT_VERSION=3
    DIRECTORY_NAMES={"projects":"Projects","svg":"SVG","obj":"OBJ","maps":"Maps"}
    def __init__(self,settings=None):self.settings=settings or QSettings("DoomMapDesigner","DMD")
    def save_layout(self,window):
        self.settings.setValue("layout/version",self.LAYOUT_VERSION);self.settings.setValue("layout/geometry",window.saveGeometry());self.settings.setValue("layout/state",window.saveState(self.LAYOUT_VERSION))
    def restore_layout(self,window):
        if int(self.settings.value("layout/version",0))!=self.LAYOUT_VERSION:return False
        geometry=self.settings.value("layout/geometry");state=self.settings.value("layout/state")
        if geometry is not None:window.restoreGeometry(geometry)
        return bool(state is not None and window.restoreState(state,self.LAYOUT_VERSION))
    def recent_projects(self):return [value for value in self.settings.value("recent/projects",[],type=list) if Path(value).suffix.lower()==".dmd"]
    def add_recent_project(self,path,limit=10):
        value=str(Path(path));items=[value,*[item for item in self.recent_projects() if item!=value]][:limit];self.settings.setValue("recent/projects",items)
    def navigation_profile(self):return NavigationProfile(self.settings.value("navigation/profile",NavigationProfile.DMD_STANDARD.value))
    def set_navigation_profile(self,profile):self.settings.setValue("navigation/profile",NavigationProfile(profile).value)
    def autosave_interval(self):return int(self.settings.value("autosave/seconds",300))
    def fov_min(self):return float(self.settings.value("camera/fov_min",20.0))
    def fov_max(self):return float(self.settings.value("camera/fov_max",120.0))
    def fov(self):return float(self.settings.value("camera/fov",45.0))
    def set_fov(self,value):self.settings.setValue("camera/fov",max(self.fov_min(),min(self.fov_max(),float(value))))
    def set_fov_range(self,minimum,maximum):
        minimum=max(20.0,min(120.0,float(minimum)));maximum=max(20.0,min(120.0,float(maximum)))
        if minimum>=maximum:raise ValueError("FOV_MIN_MUST_BE_LOWER_THAN_MAX")
        self.settings.setValue("camera/fov_min",minimum);self.settings.setValue("camera/fov_max",maximum);self.set_fov(self.fov())
    def game_root(self):return Path(self.settings.value("game/doom3_root","")) if self.settings.value("game/doom3_root","") else None
    def set_game_root(self,path):self.settings.setValue("game/doom3_root",str(Path(path).expanduser()) if path else "")
    def game_base(self):return str(self.settings.value("game/base","base"))
    def game_mod(self):return str(self.settings.value("game/mod",""))
    def game_mod_base(self):return str(self.settings.value("game/mod_base",""))
    def set_game_content(self,base="base",mod="",mod_base=""):
        self.settings.setValue("game/base",base or "base");self.settings.setValue("game/mod",mod);self.settings.setValue("game/mod_base",mod_base)
    def default_workspace_root(self):
        documents=QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        return Path(documents or Path.home()/"Documents")/"Doom Map Designer"
    def workspace_root(self):return Path(self.settings.value("paths/workspace_root",str(self.default_workspace_root())))
    def set_workspace_root(self,path):self.settings.setValue("paths/workspace_root",str(Path(path).expanduser()))
    def content_directory(self,kind):
        if kind not in self.DIRECTORY_NAMES:raise ValueError(f"UNKNOWN_CONTENT_DIRECTORY:{kind}")
        override=self.settings.value(f"paths/{kind}","")
        return Path(override) if override else self.workspace_root()/self.DIRECTORY_NAMES[kind]
    def set_content_directory(self,kind,path):
        if kind not in self.DIRECTORY_NAMES:raise ValueError(f"UNKNOWN_CONTENT_DIRECTORY:{kind}")
        self.settings.setValue(f"paths/{kind}",str(Path(path).expanduser()))
    def ensure_workspace_directories(self):
        directories={kind:self.content_directory(kind) for kind in self.DIRECTORY_NAMES}
        self.workspace_root().mkdir(parents=True,exist_ok=True)
        for path in directories.values():path.mkdir(parents=True,exist_ok=True)
        return directories
