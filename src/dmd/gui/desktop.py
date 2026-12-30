"""Desktop presentation for the existing DMD workspaces and proposal controllers."""
from PySide6.QtCore import QEvent, QObject, QRect, QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPalette, QPen
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel,
    QPushButton, QScrollArea, QSizePolicy, QStyle, QStyledItemDelegate,
    QToolBar, QToolButton, QVBoxLayout, QWidget,
)


# proposal.html. Measurements are logical pixels, including the catalog delegate.
PANEL = '#1d242d'
INK = '#e5ebf0'
ACCENT = '#6fe6cd'
CANVAS = '#141b23'
LINE = '#343d48'
ACTIVE = '#203e40'
SUBTLE = '#adbdcb'
CSS = """
QMainWindow, QToolBar { background:#101419; }
QMainWindow::separator { background:#343d48; width:1px; height:1px; }
QMainWindow::separator:hover { background:#6fe6cd; }
QWidget { color:#e5ebf0; font-family:"Segoe UI"; font-size:14px; }
QWidget:disabled { color:#91a1ae; }
QDockWidget, QDockWidget > QWidget, QMenu, QMenuBar, QAbstractItemView, QTabWidget::pane { background:#1d242d; }
QMenuBar { padding:3px 10px; border-bottom:1px solid #343d48; font-size:14px; spacing:8px; }
QMenuBar::item { padding:6px 10px; }
QMenu::item { padding:6px 28px; }
QMenuBar::item:selected, QMenu::item:selected, QTreeView::item:selected, QAbstractItemView::item:selected {background:#203e40;color:#6fe6cd;}
QToolBar { padding:8px 13px; spacing:9px; border:0; border-bottom:1px solid #343d48; }
QLabel#section { color:#6fe6cd; font-size:11px; font-weight:700; letter-spacing:1.65px; }
QLabel#toolTitle { font-size:19px; font-weight:700; }
QLabel#small, QStatusBar QLabel { color:#adbdcb; font-size:12px; }
QLabel#copy { color:#c2cdda; }
QLabel#brand { font-size:15px; font-weight:800; letter-spacing:2px; padding:0 9px; }
QFrame#home { background:#1b2530; border:1px solid #536170; border-radius:12px; }
#home QLabel#headline {font-size:30px; font-weight:700; }
#home QPushButton { text-align:left; padding:12px; }
QPushButton, QToolButton, QTabBar::tab {
  background:#28313c; border:1px solid #343d48; border-radius:5px; padding:7px 10px;
}
QPushButton:checked, QToolButton:checked, QTabBar::tab:selected {
  background:#203e40; border-color:#487772; color:#6fe6cd;
}
QToolButton#link, QPushButton#link, QStatusBar QToolButton { background:transparent; padding:5px; border:1px solid transparent; }
QMenuBar QToolButton, QStatusBar QToolButton { font-size:13px; }
QPushButton#confirm:enabled { background:#6fe6cd; color:#102827; font-weight:650; }
QComboBox, QLineEdit, QAbstractSpinBox {
  color:#e2edf4; background:#141b23; border:1px solid #465364; border-radius:4px;
  padding:6px 7px; min-height:19px; selection-background-color:#296663;
}
QComboBox QAbstractItemView { background:#1d242d; selection-background-color:#203e40; }
QAbstractSpinBox {padding-right:22px;}
QComboBox {padding-right:18px;}
QComboBox::drop-down {width:16px;}
QWidget#constructionInspector, QWidget#constructionInspector QDialog, QScrollArea > QWidget > QWidget, QWidget#inspectorFields, QWidget#extrusionFields, QWidget#extrusionFields QWidget#qt_scrollarea_viewport {background:#1d242d;}
QWidget#constructionInspector QPushButton {padding:7px 4px;}
QWidget#constructionInspector QPushButton#confirm:enabled {background:#6fe6cd;color:#102827;font-weight:650;}
QWidget#constructionInspector QPushButton#confirm:focus {border-color:white;}
QWidget#constructionInspector QLabel#feedback {padding:8px;}
QPushButton:hover, QToolButton:hover, QPushButton#link:hover, QToolButton#link:hover,
QPushButton:focus, QToolButton:focus, QToolButton#link:focus, QLineEdit:focus, QComboBox:focus,
QAbstractSpinBox:focus, QTreeView:focus, QCheckBox:focus { border:1px solid #6fe6cd; }
QPushButton#confirm:hover, QPushButton#confirm:focus {background:#9ff6dc; border-color:white;}
QScrollArea, QTreeWidget, QListWidget, QTabWidget::pane {border:0;}
QTreeWidget {font-size:13px;}
QTreeWidget::item {height:25px;}
QScrollBar:vertical {background:transparent; width:9px;}
QScrollBar:horizontal {background:transparent; height:9px;}
QScrollBar::handle {background:#465364; border-radius:4px; min-height:20px; min-width:20px;}
QScrollBar::add-line, QScrollBar::sub-line {height:0;width:0;}
QScrollBar::add-page, QScrollBar::sub-page {background:transparent;}
QStatusBar {background:#151b22;border-top:1px solid #343d48;min-height:40px;}
QStatusBar::item {border:none;}
QLabel#feedback {font-size:13px; padding:9px; border:1px solid #435365; border-radius:6px; background:#243543;}
QLabel#feedback[valid="true"] {background:#193635; border-color:#30605a;color:#9df0db;}
QLabel#feedback[valid="false"] {background:#422b28; border-color:#995f48;color:#ffbd9b;}
QWidget#viewportControlBar {background:#1c242e; border:1px solid #343d48; border-radius:6px;}
#viewportControlBar QComboBox {padding:3px; background:#203e40; color:#6fe6cd; border:none;}
#viewportControlBar QLabel, #viewportControlBar QComboBox, #viewportControlBar QToolButton {font-size:12px;}
QLabel#hint {background:#10161e; color:#e5ebf0; border-radius:16px; padding:7px 15px; border:1px solid #435365; font-size:13px;}
QToolTip {background:#10161e; padding:6px; color:#e5ebf0; border:1px solid #435365; font-size:13px;}
"""


def label(text, role='copy'):
    item = QLabel(text)
    item.setTextFormat(Qt.TextFormat.PlainText)
    item.setObjectName(role)
    item.setWordWrap(role in ('copy', 'toolTitle'))
    item.setMinimumWidth(0)
    return item


def button(title, callback, role=''):
    b = QPushButton(title)
    b.setObjectName(role)
    b.setAutoDefault(False)
    b.clicked.connect(lambda: callback())
    return b


def shortcut(action, title=None):
    b = QToolButton()
    b.setObjectName('link')
    b.setDefaultAction(action)
    if title:
        b.setText(title)
        b.setAccessibleName(action.text().replace('&',''))
        b.setToolTip(action.toolTip())
    return b


def column(widget, padding=0):
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(padding, padding, padding, padding)
    layout.setSpacing(10)
    return layout


def flexible(widget):
    widget.setMinimumWidth(0)
    widget.setSizePolicy(QSizePolicy.Policy.Ignored, widget.sizePolicy().verticalPolicy())


def feedback(widget, enabled):
    widget.setObjectName('feedback')
    widget.setWordWrap(True)
    flexible(widget)
    widget.setProperty('valid', enabled)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.updateGeometry()


def card_text(entry):
    if entry.preset=='ACCESS':
        return 'Opening frame','Select a linked passage'
    names = {'Flat wall panel':'Wall detail', 'Flat floor platform':'Raised floor',
             'Flat ceiling drop':'Ceiling drop', 'Pillars':'Pillar row', 'Stairs':'Straight stairs',
             'Edit face / Anchor copy':'Edit face', 'Draw & edit brushes':'Draw brush',
             'Brush replica from MAP':'Local MAP', 'Extract reference copy':'Extract selection'}
    detail = {'layout':'Independent layout', 'thickness':'Built wall', 'profile':'Built surface',
              'element':'Built room', 'modular':'Modular assembly', 'array':'Fit inside room',
              'regenerate':'Existing assembly', 'reference':'Static brushes only',
              'vertex':'One manual brush', 'section':'Solid from outline',
              'xyz':'Inspect a selection', 'faces':'Select one plane',
              'polyline':'Draw a room or solid', 'brush':'Precision tools', 'materials':'Surface mapping',
              'advanced':'Precision tools', 'anchor':'Source and support'}
    caption = {'NEW':'Size & corners','LINK':'Pick a room wall','PILLAR':'Floor support', 'WALL':'Built wall', 'FLOOR':'Floor slab',
               'CEILING':'Ceiling slab', 'STAIRS':'Run and rise', 'FRAME':'Posts and lintel',
               'DUCT':'Ceiling support', 'BEAM':'Span a room'}
    return names.get(entry.title, entry.title), caption.get(entry.preset,detail.get(entry.family,''))


class CardDelegate(QStyledItemDelegate):
    """Keep QListWidget keyboard navigation and accessible item names."""
    def paint(self, p, option, index):
        entry = index.data(Qt.ItemDataRole.UserRole)
        if not entry:
            return
        p.save()
        r = option.rect.adjusted(1, 1, -2, -6)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & (QStyle.StateFlag.State_MouseOver | QStyle.StateFlag.State_HasFocus))
        p.setRenderHint(p.RenderHint.Antialiasing)
        p.setBrush(QColor(ACTIVE if selected else '#28313c'))
        p.setPen(QPen(QColor(ACCENT if hover else '#487772' if selected else LINE)))
        p.drawRoundedRect(r, 5, 5)
        title, detail = card_text(entry)
        enabled = bool(index.flags() & Qt.ItemFlag.ItemIsEnabled)
        if not enabled:
            detail = 'Unavailable in this context'
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        icon.paint(p, QRect(r.x()+7,r.center().y()-19,40,38))
        font = QFont(option.font)
        x = r.left()+52
        for text,size,bold,dy,color in ((title,14,True,-11,ACCENT if selected else INK),
                                        (detail,12,False,10,SUBTLE)):
            font.setPixelSize(size)
            font.setBold(bold)
            p.setFont(font)
            p.setPen(QColor(color if enabled else SUBTLE))
            box = QRect(x,r.center().y()+dy-10,max(0,r.right()-x-4),22)
            p.drawText(box,Qt.AlignmentFlag.AlignVCenter,
                       p.fontMetrics().elidedText(text,Qt.TextElideMode.ElideRight,box.width()))
        p.restore()


class Desktop(QObject):
    def __init__(self,w):
        super().__init__(w)
        self.w = w
        self.c = c = w.construction
        self.started = False
        self.compact = None
        self.mesh_selected = False
        self.subject = 'New project'
        self.menus()
        self.activities()
        self.docks()
        self.start_card()
        self.viewport_controls()
        from .responsive import ViewportTools
        self.adaptive = {}
        for i in range(w.workspace.stack.count()):
            page=w.workspace.stack.widget(i)
            scroller=page.findChild(QScrollArea,'viewportControlScroller')
            if scroller:
                self.adaptive[page]=ViewportTools(scroller,(c.left,c.right),w.workspace)
                page.installEventFilter(self)
        c.scroll.viewport().installEventFilter(self)
        w.workspace.spatial_view.currentIndexChanged.connect(lambda *_: QTimer.singleShot(0,self.arrange))
        panels=w.menuBar().addMenu('Panels')
        grid_menu=panels.addMenu('Grid')
        def grid_choices():
            grid_menu.clear()
            combo=w.grid_combo
            for i in range(combo.count()):
                action=grid_menu.addAction(combo.itemText(i))
                action.setCheckable(True)
                action.setChecked(combo.currentIndex()==i)
                action.setEnabled(combo.isEnabled())
                action.triggered.connect(lambda checked=False,index=i: combo.setCurrentIndex(index))
        grid_menu.aboutToShow.connect(grid_choices)
        for dock in (c.left,c.right):
            panels.addAction(dock.toggleViewAction())
        palette = w.palette()
        for role, value in [('Window',PANEL),('WindowText',INK),('Button','#28313c'),
                            ('ButtonText',INK),('Base',CANVAS),('Text',INK),
                            ('Highlight','#296663'),('HighlightedText',INK)]:
            palette.setColor(getattr(QPalette.ColorRole,role),QColor(value))
        w.setPalette(palette)
        w.setStyleSheet(CSS)
        w.installEventFilter(self)
        w.document.project_changed.connect(self.new_document)
        w.document.content_changed.connect(self.refresh)
        w.selection.changed.connect(self.refresh)
        w.workspace.changed.connect(self.context)
        w.windowTitleChanged.connect(self.refresh)
        w.grid.changed.connect(self.refresh)
        self.context()
        QTimer.singleShot(0,self.fit)

    def menus(self):
        w = self.w
        m = w.menuBar()
        self.brand=label('DMD','brand')
        m.setCornerWidget(self.brand,Qt.Corner.TopLeftCorner)
        self.nav = nav = QWidget(m)
        row = QHBoxLayout(nav)
        row.setContentsMargins(0,0,14,0)
        self.project = label('','small')
        self.project.setFixedWidth(245)
        self.project.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.project)
        for name,title in [('undo','↶'),('redo','↷'),('export_map','Export MAP…')]:
            b = shortcut(w.actions[name],title)
            b.setMinimumWidth(34)
            if name=='export_map':
                b.setMinimumWidth(116)
            b.setAccessibleName(name.replace('_',' ').title())
            w.actions[name].changed.connect(lambda b=b,t=title:b.setText(t))
            row.addWidget(b)
        m.setCornerWidget(nav,Qt.Corner.TopRightCorner)

    def activities(self):
        w,c = self.w,self.c
        bar = w.findChild(QToolBar,'activityBar')
        bar.setStyleSheet('')
        for a in list(bar.actions()):
            if a.isSeparator():
                bar.removeAction(a)
        for action in (c.design,c.physical,*c.svg_actions):
            bar.removeAction(action)
            action.setVisible(True)
        bar.insertAction(c.activities['Build'],c.activities['Design'])
        for a in c.activities.values():
            a.setVisible(True)
        fill = QWidget()
        bar.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
        toolbar = w.findChild(QToolBar,'workspaceToolbar')
        toolbar.setSizePolicy(QSizePolicy.Policy.Maximum,QSizePolicy.Policy.Preferred)
        toolbar.setMaximumWidth(148)
        w.grid_combo.setAccessibleName('Grid size')
        fill.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
        bar.insertWidget(c.view_action,fill)
        self.environment = label('SVG Design','small')
        bar.insertWidget(c.view_action,self.environment)
        toolbar.removeAction(w.actions['export_map'])
        for a in list(toolbar.actions()):
            if a.isSeparator():
                toolbar.removeAction(a)
        toolbar.setMovable(False)
        toolbar.removeAction(w.snap_button)
        view = next(a.menu() for a in w.menuBar().actions() if a.text()=='View')
        view.addMenu(w.snap_menu)
        w.snap_menu.setTitle('Snap')
        bar.show()
        toolbar.show()

    def docks(self):
        w,c = self.w,self.c
        for dock,area in [(c.left,Qt.DockWidgetArea.LeftDockWidgetArea),
                          (c.right,Qt.DockWidgetArea.RightDockWidgetArea)]:
            dock.setFloating(False)
            w.addDockWidget(area,dock)
            dock.setTitleBarWidget(QWidget())
            dock.titleBarWidget().setFixedHeight(0)
        for dock in w.bottom_docks:
            dock.hide()
            dock.setFloating(False)
            w.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea,dock)
            if dock is not w.bottom_docks[0]:
                w.tabifyDockWidget(w.bottom_docks[0],dock)
            dock.hide()
        status=w.statusBar()
        self.preflight = shortcut(w.connection_action, 'Preflight')
        status.addWidget(self.preflight)
        for name in ('Problems','Output','History','Inspector','Materials'):
            b=shortcut(w.docks[name].toggleViewAction())
            status.addWidget(b)
        for item in (w.snap_status,w.grid_status,w.engine_status):
            item.hide()
        w.ready_status.setMinimumWidth(0)
        w.ready_status.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Preferred)
        w.ready_status.setMaximumWidth(470)
        w.project_panel.tree.setHeaderHidden(True)
        w.project_panel.tree.setIndentation(13)
        left = QWidget()
        col = column(left,16)
        self.left_title=label('PROJECT','section')
        col.addWidget(self.left_title)
        col.addWidget(c.left_stack,1)
        c.left.setWidget(left)
        self.tree=w.project_panel
        self.tree.layout().setStretch(0,1)
        self.tree.tree.setMinimumHeight(112)
        self.design_tools=QWidget()
        tools=column(self.design_tools)
        tools.addWidget(shortcut(c.svg_actions[2]))
        self.extrude_design=button('Extrude →',c.open_extrusion,'confirm')
        self.connect_pair = button('Connect', w.connection_action.trigger)
        tools.addWidget(self.connect_pair)
        self.edit_link = button('Edit Connection', w.edit_connection_action.trigger)
        tools.addWidget(self.edit_link)
        tools.addWidget(self.extrude_design)
        self.left_title.setBuddy(self.tree.tree)
        c.list.setStyleSheet('')
        c.list.setItemDelegate(CardDelegate(c.list))
        c.list.setAccessibleName('Tool catalog')
        c.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        c.search.setPlaceholderText('Find a tool…')
        c.search.setAccessibleName('Search tools or presets')
        c.list.setSpacing(0)
        c.list.setMinimumWidth(0)
        c.left_stack.setMinimumWidth(0)
        c.search.parentWidget().layout().setContentsMargins(0,0,0,0)
        c.hint.setObjectName('small')
        self.ref_actions=QWidget()
        ref=column(self.ref_actions)
        for name in ['Normalize copy','Check grid','Review dimensions']:
            ref.addWidget(button(name,lambda key=name:self.review(key),'link'))
        c.search.parentWidget().layout().insertWidget(2,self.ref_actions)
        right=QWidget()
        col=column(right,16)
        row=QHBoxLayout()
        row.addWidget(label('INSPECTOR','section'),1)
        self.toggle=button('Tools',self.show_tools,'link')
        row.addWidget(self.toggle)
        col.addLayout(row)
        self.title=label('','toolTitle')
        col.addWidget(self.title)
        col.addWidget(c.right_stack,1)
        col.addWidget(self.design_tools)
        c.right.setWidget(right)
        c.right_stack.setMinimumWidth(0)
        c.panel.setMinimumWidth(0)
        c.panel.setStyleSheet('')
        c.panel.layout().setContentsMargins(0,0,0,0)
        c.panel.layout().setSpacing(8)
        c.right_stack.currentChanged.connect(self.heading)
        self.build_options=c.search.parentWidget()
        c.left_stack.removeWidget(self.build_options)
        self.pair_tools=QWidget()
        options=column(self.pair_tools)
        for operation in ("Joint","Connect"):
            options.addWidget(button("Align Rooms" if operation=="Joint" else "Connect Rooms",
                                     lambda checked=False,op=operation:self.w.room_pair(op)))
        self.build_options.layout().addWidget(self.pair_tools)
        c.right_stack.addWidget(self.build_options)
        self.summary=QWidget()
        c.right_stack.addWidget(self.summary)
        s=column(self.summary)
        self.description=label('')
        s.addWidget(self.description)
        self.values=label('')
        self.values.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        s.addWidget(self.values)
        self.more=button('Requirements && limits',self.details,'link')
        self.more.setCheckable(True)
        s.addWidget(self.more)
        self.help=label('')
        self.help.hide()
        s.addWidget(self.help)
        s.addStretch(1)
        self.message=label('','feedback')
        self.message.setWordWrap(True)
        s.addWidget(self.message)
        self.next=button('Extrude →',c.svg_actions[-1].trigger,'confirm')
        s.addWidget(self.next)
        self.extrusion()

    def extrusion(self):
        c=self.c
        panel=self.w.workspace.extrusion_panel
        panel.setObjectName('extrusionFields')
        page=QWidget()
        layout=column(page)
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(panel)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.viewport().setAutoFillBackground(False)
        panel.setAutoFillBackground(False)
        panel.setStyleSheet('QWidget#extrusionFields {background:#1d242d;}')
        layout.addWidget(scroll,1)
        panel.layout().setContentsMargins(0,0,0,0)
        panel.express.layout().setContentsMargins(0,0,0,0)
        actions=panel.preview_button.parentWidget()
        actions.hide()
        panel.generate_button.setStyleSheet('')
        panel.generate_button.setObjectName('confirm')
        panel.generate_button.setMinimumHeight(37)
        for item in (panel.preview_button,panel.action_state,panel.generate_button):
            layout.addWidget(item)
            item.show()
        panel.action_state.setWordWrap(True)
        panel.action_state.setObjectName('feedback')
        panel.generate_button.installEventFilter(self)
        panel.preview_button.clicked.connect(self.frame_extrusion)
        for item in panel.findChildren(QComboBox):
            item.setMinimumContentsLength(5)
            item.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            item.setMinimumWidth(0)
        for item in panel.findChildren(QLabel):
            item.setWordWrap(True)
            item.setMinimumWidth(0)
        layout.addWidget(button('Cancel',self.cancel_extrusion))
        self.extrude=page
        c.right_stack.addWidget(page)

    def frame_extrusion(self):
        view=self.w.workspace.views['ASSEMBLY']
        if self.w.workspace.extrusion_panel.current_proposal:
            view.frame_project()
            view.navigation.dolly_perspective(1.48)
            view.update()

    def cancel_extrusion(self):
        self.w.workspace.extrusion_panel.invalidate_preview()
        self.c.design.trigger()

    def show_tools(self):
        if self.c.active:
            return
        stack=self.c.right_stack
        if self.c.current in ('3D','BRUSH'):
            stack.setCurrentWidget(self.build_options if stack.currentIndex()==0 else self.w.tools_panel)
        else:
            stack.setCurrentWidget(self.summary if stack.currentIndex()==0 else self.w.tools_panel)
        self.heading()

    def review(self,key):
        d=self.c.active
        if not getattr(d,'ref',False):
            self.w.show_xyz()
            d=self.c.active
        if d and d.ref:
            if key=='Normalize copy':
                d.mode.setCurrentIndex(0)
            d.preview()
            self.c.scroll.ensureWidgetVisible(d.info if key=='Review dimensions' else d.mode)
            if key=='Check grid':
                self.w.statusBar().showMessage(d.status.text(),6000)

    def details(self):
        self.help.setVisible(self.more.isChecked())

    def viewport_controls(self):
        self.bars={}
        for i,name in enumerate(('SVG','ASSEMBLY','BRUSH','3D')):
            page=self.w.workspace.stack.widget(i)
            page.findChild(QLabel,'workspaceTitle').hide()
            scroller=page.findChild(QScrollArea,'viewportControlScroller')
            if name=='BRUSH':
                continue
            page.layout().removeWidget(scroller)
            bar=scroller.widget()
            row=bar.layout()
            row.setSpacing(5)
            for widget in bar.findChildren(QComboBox):
                widget.setAccessibleName(row.itemAt(row.indexOf(widget)-1).widget().text())
                row.itemAt(row.indexOf(widget)-1).widget().hide()
                widget.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContentsOnFirstShow)
            for key,text in [('frame_project','Frame'),('frame_selection','F')]:
                row.addWidget(shortcut(self.w.actions[key],text))
            if name=='3D':
                row.addWidget(shortcut(self.w.actions['isolate_3d'],'Isolate'))
                row.addWidget(shortcut(self.w.actions['unhide_3d'],'Show all'))
            scroller.setStyleSheet('QScrollArea {background:transparent;}')
            scroller.viewport().setAutoFillBackground(False)
            scroller.raise_()
            self.bars[page]=scroller
            page.installEventFilter(self)
        self.hint=label('Start with a floor plan','hint')
        self.hint.setParent(self.w.workspace)
        self.hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hint.raise_()

    def start_card(self):
        self.home=QFrame(self.w.workspace)
        self.home.setObjectName('home')
        layout=column(self.home,32)
        layout.addWidget(label('NEW PROJECT','section'))
        layout.addSpacing(8)
        headline=label('Start with a floor plan','headline')
        headline.setWordWrap(True)
        layout.addWidget(headline)
        layout.addWidget(label('Sketch the rooms first. Review their height and walls before building in 3D.'))
        layout.addSpacing(5)
        layout.addWidget(button('Draw in SVG    →',self.draw,'confirm'))
        layout.addWidget(button('Import SVG…',self.w.actions['import_svg'].trigger))
        layout.addWidget(button('Work with brushes',lambda:self.w.workspace_actions['BRUSH'].trigger()))
        self.home.raise_()

    def draw(self):
        self.started=True
        self.refresh()
        self.w.workspace.views['SVG'].setFocus()

    def new_document(self,*_):
        self.started=False
        if self.c.current in ('3D','BRUSH'):
            self.c.activate(self.c.activity,False)
        self.context()

    def context(self,*_):
        c=self.c
        name=c.current
        if name!='SVG':
            self.started=True
        for a in c.activities.values():
            a.setVisible(True)
        for action in c.svg_actions:
            action.setVisible(name in ('SVG','ASSEMBLY'))
        if not c.active:
            c.right_stack.setCurrentWidget(self.extrude if name=='ASSEMBLY' else
                                           self.build_options if name=='3D' and c.activity in ('Build','Edit Geometry') else self.w.tools_panel)
        if name=='ASSEMBLY' and not getattr(self,'visited',False):
            self.visited=True
            self.w.workspace.assembly_view.setCurrentText('Perspective')
        self.refresh()
        self.fit()

    def heading(self,*_):
        c=self.c
        if not hasattr(self,'summary'):
            return
        ref=bool(self.w.document.project.physical_world.extensions.get('dmd.brush-replica')) and c.activity=='Edit Geometry'
        is_tools=c.right_stack.currentIndex()==0
        c.right_stack.setMinimumWidth(self.w.tools_panel.minimumWidth() if is_tools else 0)
        self.ref_actions.setVisible(ref and c.current=='3D')
        self.toggle.setVisible(not c.active and c.current!='ASSEMBLY')
        self.toggle.setText(('Catalog' if is_tools else ('Precision' if c.current=='BRUSH' else 'Camera')) if c.current in ('3D','BRUSH') else ('Help' if is_tools else 'Tools'))
        self.environment.setText('SVG Design' if c.current in ('SVG','ASSEMBLY') else '3D Workspace')
        self.design_tools.setVisible(c.current=='SVG' and is_tools and not c.active)
        if c.active:
            name=c.right.windowTitle()
            if hasattr(c.active,'plane_details'):
                name='Plane details' if c.active.advanced.isChecked() else 'Move face' if not c.active.source else 'Anchor copy'
            self.title.setText('Reference copy' if getattr(c.active,'ref',False) else name)
        elif c.current=='ASSEMBLY':
            self.title.setText('Extrusion')
        elif c.right_stack.currentWidget() is self.build_options:
            self.title.setText('References' if ref else c.activity)
        elif is_tools:
            self.title.setText({'BRUSH':'Precision','SVG':'Design','3D':'Camera & tools'}.get(c.current,'Tools'))
        else:
            self.title.setText(self.subject)
        self.arrange()

    def refresh(self,*_):
        w,c=self.w,self.c
        p=w.document.project
        with QSignalBlocker(w.grid_combo):
            w.grid_combo.setCurrentText(str(w.grid.value))
        mesh=c.current=='3D' and any(m.id==w.selection.primary_id for m in p.imported_meshes)
        if not c.active and c.current=='3D' and (mesh or self.mesh_selected):
            c.right_stack.setCurrentWidget(w.tools_panel if mesh else self.build_options)
        self.mesh_selected=mesh and not c.active
        obj=next((s for s in p.semantic_world.objects if s.id==w.selection.primary_id),None)
        selected=next((s for s in p.physical_world.objects if s.id==w.selection.primary_id),None)
        deck=next((d for d in p.decks if d.id==getattr(obj or selected,'deck_id',None)),None)
        if not deck and len(p.decks)==1:
            deck=p.decks[0]
        title=w.windowTitle().split(' — ')[0]
        self.project.setText(self.project.fontMetrics().elidedText(title+'    /    '+(deck.name if deck else 'No Deck'),Qt.TextElideMode.ElideMiddle,240))
        empty=not (p.semantic_world.objects or p.physical_world.objects or p.sources or p.decks or p.imported_meshes)
        if not empty:
            self.started=True
        self.home.setVisible(not self.started)
        self.home.raise_()
        svg=c.current=='SVG'
        chosen = set(self.w.selection.selected_ids)
        self.pair_tools.setVisible(c.current=='3D' and c.activity=='Build' and len(chosen)==2)
        kinds = {o.kind for o in p.semantic_world.objects if o.id in chosen}
        self.edit_link.setVisible(svg and not c.active and len(chosen)==1 and bool(kinds & {'ROOM','CORRIDOR'}))
        self.connect_pair.setVisible(svg and not c.active and
            ((len(chosen)==1 and bool(kinds & {'ROOM','CORRIDOR'})) or
             (len(chosen)==2 and kinds=={'ROOM','CORRIDOR'})))
        self.subject=(obj or selected).name if obj or selected else 'New project' if not self.started else c.activity
        self.description.setText('Draw rooms in SVG, then generate their walls and floors.' if svg else
                                 'Choose a preset or a tool. Select compatible geometry in the viewport or Project.')
        self.values.clear()
        if obj and svg and obj.footprint:
            xs,ys=zip(*obj.footprint)
            self.description.setText(f'{obj.kind.title()} · Adjust the footprint in SVG.')
            self.values.setText(f'Width       {max(xs)-min(xs):g} u\n\nLength     {max(ys)-min(ys):g} u\n\nDeck         '+next((d.name for d in p.decks if d.id==obj.deck_id),'Unassigned'))
        self.help.setText('Assign a Deck before extrusion. Use Tools for shapes, exact transforms and authoring.' if svg else
                          'Place a layout in free space. Choose a built room for structural elements. Use Precision for drawing and CSG.')
        self.message.setText('Ready for a new plan' if not self.started else
                             'Assign a Deck before extrusion' if obj and svg and not obj.deck_id else
                             'Review the extrusion settings' if svg else 'Select a tool to begin')
        feedback(self.message,False if svg and obj and not obj.deck_id else True if not self.started else None)
        self.next.setVisible(svg and self.started)
        draft_ready = svg and not c.active and any(o.properties.get('draft_origin') and not o.generated_object_ids
                                                   for o in p.semantic_world.objects)
        self.hint.setText('Layout ready · Extrude → Preview Extrusion → Generate Brushes' if draft_ready else
                          'Start with a floor plan' if not self.started else
                          'Review the shell before generating' if c.current=='ASSEMBLY' else
                          'Drag the amber handle or adjust values' if svg and getattr(c.active,'local_edit',False) else
                          'Review the opening or cancel' if svg and getattr(c.active,'optional_preflight',False) else
                          'Select a room or draw a new shape' if svg else
                          'Esc cancels this tool' if c.active else 'Home frames the project')
        self.hint.setVisible(c.current!='BRUSH' and self.w.workspace.height()>=410)
        self.hint.raise_()
        self.heading()

    def fit(self):
        w=self.w
        brush=w.workspace.stack.widget(2).findChild(QScrollArea,'viewportControlScroller')
        brush.widget().adjustSize()
        brush.setFixedHeight(brush.widget().height()+13)
        narrow=w.width()<=(1090 if self.compact else 1050)
        from PySide6.QtCore import QSize
        for name in ('activityBar','workspaceToolbar'):
            toolbar=w.findChild(QToolBar,name)
            size=18 if narrow else 22
            toolbar.setIconSize(QSize(size,size))
            for item in toolbar.findChildren(QToolButton):
                item.setMinimumHeight(30)
        if self.compact!=narrow or self.c.left.width()<150:
            if w.isVisible():
                self.compact=narrow
            w.resizeDocks([self.c.left,self.c.right],[190,246] if narrow else [235,295],Qt.Orientation.Horizontal)
        self.preflight.setVisible(not narrow)
        self.project.setVisible(w.width()>1070)
        self.title.setVisible(w.height()>=550)
        self.c.right.widget().layout().setContentsMargins(*([5 if narrow else 14]*4))
        self.environment.setVisible(not narrow)
        self.w.ready_status.setMaximumWidth(max(170,min(470,w.width()-550)))
        self.arrange()

    def arrange(self):
        w=self.w.workspace
        width,height=w.width(),w.height()
        if not hasattr(self,'hint'):
            return
        page=w.stack.currentWidget()
        bar=self.bars.get(page)
        if hasattr(self,'adaptive') and page in self.adaptive:
            tools=self.adaptive[page]
            tools.fit(max(48,page.width()-(30 if bar else 4)))
            if not bar:
                tools.panel.parentWidget().parentWidget().setFixedHeight(tools.panel.height()+3)
        if bar:
            panel=bar.widget()
            panel.setMinimumWidth(0)

            x=min(width-30,panel.width())
            bar.setFixedSize(max(x,40),panel.height()+(12 if x<panel.width() else 2))
            bar.move(15,15)
            bar.raise_()
        self.home.setFixedWidth(max(260,min(490,int(width*.88))))
        self.home.adjustSize()
        self.home.move((width-self.home.width())//2,max(0,(height-self.home.height())//2))
        self.hint.setVisible(height>=410 and self.c.current!="BRUSH")
        self.hint.setMaximumWidth(max(120,width-28))
        self.hint.setWordWrap(True)
        self.hint.resize(min(width-28,self.hint.sizeHint().width()),self.hint.sizeHint().height())
        self.hint.move((width-self.hint.width())//2,height-self.hint.height()-19)
        if not self.started:
            self.hint.setVisible(height>self.home.height()+130)
            if bar:
                bar.setVisible(height>self.home.height()+130)
        elif bar:
            bar.show()

    def inspect(self,d):
        from .responsive import fit_inspector
        QTimer.singleShot(0,lambda: fit_inspector(self.c))
        from .face_dialog import FaceDialog
        from PySide6.QtWidgets import QAbstractSpinBox, QFormLayout
        c=self.c
        self.mesh_selected=False
        layout=d.layout()
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(10)
        first=layout.itemAt(0).widget()
        if isinstance(first,QLabel):
            first.setObjectName('copy')
            first.setMinimumHeight(0)
            if getattr(d,'ref',False):
                first.setText('Reference only · Source unchanged · No installation. Review the temporary copy below.')
        for form in d.findChildren(QFormLayout):
            form.setContentsMargins(0,0,0,0)
            form.setHorizontalSpacing(5)
            form.setVerticalSpacing(9)
        for field in d.findChildren(QAbstractSpinBox):
            field.setAlignment(Qt.AlignmentFlag.AlignRight)
            field.setMinimumWidth(80)
            field.setStyleSheet('QAbstractSpinBox { padding-right: 20px; } QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {width:16px;}')
            field.setAccessibleName(field.accessibleName() or field.toolTip())
        for form in d.findChildren(QFormLayout):
            for i in range(form.rowCount()):
                pair=form.itemAt(i,QFormLayout.ItemRole.FieldRole)
                desc=form.itemAt(i,QFormLayout.ItemRole.LabelRole)
                if pair and desc and isinstance(desc.widget(),QLabel) and pair.widget():
                    desc.widget().setBuddy(pair.widget())
                    pair.widget().setAccessibleName(desc.widget().text())
        if c.modular or c.elements:
            # The outer scroll owns the whole form. Avoid nested scrollbars for a single parameter list.
            inner=d.findChild(QScrollArea)
            content=inner.takeWidget()
            content.setObjectName('inspectorFields')
            layout.insertWidget(layout.indexOf(inner),content)
            inner.hide()
        if c.elements:
            details=button('Requirements && limits',lambda: d.description.setVisible(details.isChecked()),'link')
            details.setCheckable(True)
            d.description.hide()
            layout.addWidget(details)
            layout.addWidget(d.description)
            form=content.layout()
            for key in ('width','depth','height'):
                d.labels[key].setText(key.title())
            advanced=button('Placement && material…',lambda:None,'link')
            advanced.setCheckable(True)
            layout.insertWidget(layout.indexOf(content)+1,advanced)
            def update_fields(*_):
                wall=d.placement.currentIndex()==1
                for key in ('x','y','z','material','anchor','element'):
                    form.setRowVisible(d.fields[key],advanced.isChecked() and (not wall or key=='material'))
            d.placement.currentIndexChanged.connect(update_fields)
            d.fields['element'].currentIndexChanged.connect(update_fields)
            advanced.toggled.connect(update_fields)
            update_fields()
        if isinstance(d,FaceDialog):
            first.setText('Select a visible face. The opposite plane stays fixed.')
            d.mode.setItemText(0,'Along normal')
            d.mode.setItemText(1,'Plane position')
            d.info.setMinimumHeight(0)
            d.advanced=button('Advanced…',lambda:None)
            d.advanced.setCheckable(True)
            d.plane_details=label('')
            d.plane_details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            layout.insertWidget(2,d.plane_details)
            layout.insertWidget(layout.indexOf(d.anchor),d.advanced)
            d.advanced.toggled.connect(d.show_details)
            d.advanced.toggled.connect(self.heading)
            d.show_details()
        if getattr(d,'ref',False):
            for field in d.fields:
                field.setMinimumWidth(143)
        items=[c.footer.itemAt(i).widget() for i in range(c.footer.count())]
        for b in items:
            c.footer.removeWidget(b)
            flexible(b)
            if b.text()=='Close copy':
                b.setText('Close review')
                b.setObjectName('confirm')
        for b in sorted(items,key=lambda b:b.objectName()=='confirm'):
            c.footer.addWidget(b,3 if b.objectName()=='confirm' else 2)
            b.style().unpolish(b)
            b.style().polish(b)
            b.setMinimumHeight(36)
        d.status.setMinimumHeight(58)
        d.status.setMaximumHeight(112)
        d.status.installEventFilter(self)
        feedback(d.status,d.accept_button.isEnabled() if not getattr(d,'ref',False) else None)
        d.accept_button.installEventFilter(self)
        self.refresh()

    def eventFilter(self,obj,event):
        if event.type()==QEvent.Type.EnabledChange and obj is self.w.workspace.extrusion_panel.generate_button:
            feedback(self.w.workspace.extrusion_panel.action_state,obj.isEnabled())
        if event.type()==QEvent.Type.EnabledChange and self.c.active and obj is self.c.active.accept_button:
            feedback(self.c.active.status,obj.isEnabled())
        if event.type()==QEvent.Type.ToolTip and self.c.active and obj is self.c.active.status:
            obj.setToolTip(obj.text())
        if event.type()==QEvent.Type.Resize:
            if obj is self.w:
                QTimer.singleShot(0,self.fit)
            elif obj is self.c.scroll.viewport():
                from .responsive import fit_inspector
                fit_inspector(self.c)
            elif obj in self.adaptive:
                self.arrange()
        return False
