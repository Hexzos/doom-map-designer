from enum import Enum
from pathlib import Path

from PySide6.QtCore import QSettings


class NavigationProfile(str,Enum):
    DMD_STANDARD="DMD Standard";CAD_VECTOR="CAD / Vector";BLENDER="Blender";CLASSIC_RADIANT="Classic Radiant"


PROFILE_BINDINGS={
    NavigationProfile.DMD_STANDARD:{"zoom":"wheel","pan":"middle-drag","orbit":"alt-middle-drag"},
    NavigationProfile.CAD_VECTOR:{"zoom":"wheel-cursor","pan":"middle-drag","frame":"F"},
    NavigationProfile.BLENDER:{"zoom":"wheel","pan":"shift-middle-drag","orbit":"middle-drag"},
    NavigationProfile.CLASSIC_RADIANT:{"zoom":"wheel","pan":"right-drag","look":"right-drag"},
}


class EditorPreferences:
    LAYOUT_VERSION=1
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
