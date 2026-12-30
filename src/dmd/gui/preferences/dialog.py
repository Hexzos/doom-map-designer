from pathlib import Path

from PySide6.QtWidgets import QComboBox,QDialog,QDialogButtonBox,QDoubleSpinBox,QFileDialog,QFormLayout,QHBoxLayout,QLineEdit,QPushButton,QSpinBox,QWidget

from dmd.gui.preferences.settings import NavigationProfile


class PreferencesDialog(QDialog):
    def __init__(self,preferences,parent=None):
        super().__init__(parent);self.preferences=preferences;self.setWindowTitle("DMD Preferences");self.navigation=QComboBox();self.navigation.addItems([item.value for item in NavigationProfile]);self.navigation.setCurrentText(preferences.navigation_profile().value);self.autosave=QSpinBox();self.autosave.setRange(10,3600);self.autosave.setValue(preferences.autosave_interval());self.directories={kind:QLineEdit(str(preferences.content_directory(kind))) for kind in preferences.DIRECTORY_NAMES};self.game_root=QLineEdit(str(preferences.game_root() or ""));self.game_base=QLineEdit(preferences.game_base());self.game_mod=QLineEdit(preferences.game_mod());self.game_mod_base=QLineEdit(preferences.game_mod_base());buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout=QFormLayout(self);layout.addRow("Navigation profile",self.navigation);layout.addRow("Autosave interval (seconds)",self.autosave)
        self.fov=QDoubleSpinBox();self.fov_min=QDoubleSpinBox();self.fov_max=QDoubleSpinBox();self.fov.setRange(20,120);self.fov.setValue(preferences.fov());self.fov.setSuffix("° vertical")
        for control,value in ((self.fov_min,preferences.fov_min()),(self.fov_max,preferences.fov_max())):control.setRange(20,120);control.setValue(value);control.setSuffix("° vertical")
        layout.addRow("Perspective camera FOV",self.fov);layout.addRow("Minimum camera FOV",self.fov_min);layout.addRow("Maximum camera FOV",self.fov_max)
        for kind,label in (("projects","Projects"),("svg","SVG imports"),("obj","OBJ imports"),("maps","MAP files")):layout.addRow(label,self._directory_row(kind))
        game_row=QWidget();game_layout=QHBoxLayout(game_row);game_layout.setContentsMargins(0,0,0,0);game_browse=QPushButton("Browse…");game_browse.clicked.connect(self._browse_game_root);game_layout.addWidget(self.game_root);game_layout.addWidget(game_browse);layout.addRow("Doom 3 Game Root",game_row);layout.addRow("Base directory",self.game_base);layout.addRow("Mod (optional)",self.game_mod);layout.addRow("Mod Base (optional)",self.game_mod_base)
        layout.addRow(buttons)
    def _directory_row(self,kind):
        container=QWidget();row=QHBoxLayout(container);row.setContentsMargins(0,0,0,0);browse=QPushButton("Browse…");browse.clicked.connect(lambda checked=False,value=kind:self._browse(value));row.addWidget(self.directories[kind]);row.addWidget(browse);return container
    def _browse(self,kind):
        path=QFileDialog.getExistingDirectory(self,f"Choose {kind.upper()} directory",self.directories[kind].text())
        if path:self.directories[kind].setText(path)
    def _browse_game_root(self):
        path=QFileDialog.getExistingDirectory(self,"Choose Doom 3 installation",self.game_root.text())
        if path:self.game_root.setText(path)
    def accept(self):
        self.preferences.set_navigation_profile(self.navigation.currentText());self.preferences.settings.setValue("autosave/seconds",self.autosave.value());self.preferences.set_fov_range(self.fov_min.value(),self.fov_max.value());self.preferences.set_fov(self.fov.value())
        for kind,field in self.directories.items():
            if field.text().strip():self.preferences.set_content_directory(kind,Path(field.text().strip()))
        self.preferences.set_game_root(self.game_root.text().strip());self.preferences.set_game_content(self.game_base.text().strip(),self.game_mod.text().strip(),self.game_mod_base.text().strip())
        self.preferences.ensure_workspace_directories();super().accept()
