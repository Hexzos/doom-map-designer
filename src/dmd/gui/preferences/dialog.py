from PySide6.QtWidgets import QComboBox,QDialog,QDialogButtonBox,QFormLayout,QSpinBox

from dmd.gui.preferences.settings import NavigationProfile


class PreferencesDialog(QDialog):
    def __init__(self,preferences,parent=None):
        super().__init__(parent);self.preferences=preferences;self.setWindowTitle("DMD Preferences");self.navigation=QComboBox();self.navigation.addItems([item.value for item in NavigationProfile]);self.navigation.setCurrentText(preferences.navigation_profile().value);self.autosave=QSpinBox();self.autosave.setRange(10,3600);self.autosave.setValue(preferences.autosave_interval());buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout=QFormLayout(self);layout.addRow("Navigation profile",self.navigation);layout.addRow("Autosave interval (seconds)",self.autosave);layout.addRow(buttons)
    def accept(self):
        self.preferences.set_navigation_profile(self.navigation.currentText());self.preferences.settings.setValue("autosave/seconds",self.autosave.value());super().accept()
