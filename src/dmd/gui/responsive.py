"""Qt logical-pixel sizing. Only presentation changes here."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractButton, QComboBox, QFormLayout,
                               QLabel, QMenu, QToolButton)


def handle_pixels(view):
    return max(52, min(88, int(min(view.width(), view.height()) * .14)))


class ViewportTools:
    """Share QAction instances and forward widget-only commands to their owner."""
    def __init__(self, scroller, docks, workspace):
        self.workspace = workspace
        self.panel = scroller.widget()
        self.row = self.panel.layout()
        self.docks = docks
        self.panel.setMinimumWidth(0)
        self.mode = 'expanded'
        self.hidden = []
        self.items = []
        label = ''
        for i in range(self.row.count()):
            widget = self.row.itemAt(i).widget()
            if isinstance(widget, QLabel):
                label = widget.text()
                widget.hide()
            elif isinstance(widget, (QAbstractButton,QComboBox)):
                if isinstance(widget,QComboBox):
                    widget.setAccessibleName(label or widget.accessibleName())
                    if not widget.toolTip():
                        widget.setToolTip(widget.accessibleName())
                widget.setMinimumHeight(30)
                widget.setMinimumWidth(30)
                self.items.append(widget)
                label = ''
        self.more = QToolButton()
        self.more.setText('•••')
        self.more.setStyleSheet('QToolButton::menu-indicator {image:none;}')
        self.more.setAccessibleName('More viewport tools')
        self.more.setToolTip('More viewport tools and panels')
        self.more.setMinimumSize(42,32)
        self.more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.menu = QMenu(self.more)
        self.menu.aboutToShow.connect(self.populate)
        self.more.setMenu(self.menu)
        self.row.addWidget(self.more)
        self.more.hide()

    def populate(self):
        self.menu.clear()
        for w in self.hidden:
            if isinstance(w,QComboBox):
                sub = self.menu.addMenu(w.accessibleName() or w.currentText())
                sub.setEnabled(w.isEnabled())
                for i in range(w.count()):
                    action = sub.addAction(w.itemText(i))
                    action.setCheckable(True)
                    action.setChecked(i == w.currentIndex())
                    index = w.model().index(i,w.modelColumn(),w.rootModelIndex())
                    action.setEnabled(bool(index.flags() & Qt.ItemFlag.ItemIsEnabled))
                    action.setToolTip(w.itemData(i,Qt.ItemDataRole.ToolTipRole) or w.toolTip())
                    action.triggered.connect(lambda checked=False, n=i, field=w: field.setCurrentIndex(n))
            elif isinstance(w,QToolButton) and w.defaultAction():
                self.menu.addAction(w.defaultAction())
            else:
                action = self.menu.addAction(w.text() or w.accessibleName())
                action.setToolTip(w.toolTip())
                action.setEnabled(w.isEnabled())
                action.setCheckable(w.isCheckable())
                action.setChecked(w.isChecked())
                action.triggered.connect(lambda checked=False, button=w: button.click())
        self.menu.addSeparator()
        for dock in self.docks:
            self.menu.addAction(dock.toggleViewAction())

    def fit(self, width):
        # Leave Cutaway visibility to the camera selector. It is only relevant in Orbital.
        active = []
        for w in self.items:
            if w is self.workspace.cutaway:
                if self.workspace.spatial_view.currentText()!='Orbital':
                    w.hide()
                    continue
            elif w not in self.hidden and w.isHidden():
                continue
            active.append(w)
        widths = {w:max(w.minimumSizeHint().width(),w.sizeHint().width(),30) for w in active}
        full = sum(widths.values()) + 8*len(active) + 16
        compact = sum(widths.values()) + 4*len(active) + 10
        if width >= full + (20 if self.mode!='expanded' else 0):
            self.mode = 'expanded'
        elif width >= compact + (20 if self.mode=='overflow' else 0):
            self.mode = 'compact'
        else:
            self.mode = 'overflow'
        gap = 8 if self.mode=='expanded' else 4
        self.row.setSpacing(gap)
        self.row.setContentsMargins(gap,2,gap,2)
        rest = width-2*gap
        overflow = self.mode=='overflow'
        self.more.setVisible(overflow)
        if overflow:
            rest -= max(42,self.more.sizeHint().width())+gap
        self.hidden = []
        for w in active:
            cost = widths[w]+gap
            if overflow and cost>rest:
                self.hidden.append(w)
            else:
                rest -= cost
            w.setVisible(w not in self.hidden)
        self.row.activate()
        self.panel.resize(min(width,self.panel.sizeHint().width()),self.panel.sizeHint().height())


def fit_inspector(c):
    if not c.active:
        return
    width = c.scroll.viewport().width()
    if width < 1:
        return
    for form in c.active.findChildren(QFormLayout):
        wrap = form.rowWrapPolicy()==QFormLayout.RowWrapPolicy.WrapAllRows
        policy = QFormLayout.RowWrapPolicy
        form.setRowWrapPolicy(policy.WrapAllRows if width < (300 if wrap else 276) else policy.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    compact = c.panel.width()<303
    short = c.panel.height()<300
    c.panel.layout().setSpacing(4 if compact else 8)
    c.footer.setSpacing(4)
    c.footer.setDirection(c.footer.Direction.TopToBottom if compact and not short else c.footer.Direction.LeftToRight)
    for i in range(c.footer.count()):
        b=c.footer.itemAt(i).widget()
        b.setMinimumHeight(30)
        css='padding: 2px 3px; font-size:12px;' if compact else ''
        if b.styleSheet()!=css:
            b.setStyleSheet(css)


def adapt_tool_pages(stack):
    """Only the visible page should determine the scroll area's minimum size."""
    from PySide6.QtWidgets import QSizePolicy, QTabWidget

    def follow(container):
        def update(current):
            for index in range(container.count()):
                page = container.widget(index)
                policy = QSizePolicy.Policy.Preferred if index == current else QSizePolicy.Policy.Ignored
                page.setSizePolicy(policy, policy)
            container.updateGeometry()
            stack.updateGeometry()

        container.currentChanged.connect(update)
        update(container.currentIndex())

    for label in stack.findChildren(QLabel):
        if label.text():
            label.setWordWrap(True)
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    for form in stack.findChildren(QFormLayout):
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    for tabs in stack.findChildren(QTabWidget):
        for i in range(tabs.count()):
            layout = tabs.widget(i).layout()
            if layout:
                layout.setContentsMargins(3, 6, 3, 6)
        follow(tabs)
    follow(stack)
