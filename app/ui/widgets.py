from PyQt6.QtCore import QAbstractTableModel, QModelIndex, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView, QComboBox, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QPushButton, QScrollArea, QSizePolicy, QTableView, QVBoxLayout, QWidget,
)

from ..rules import BAG_STATES, PROBLEM_KINDS


STYLE = """
QWidget { background: white; color: #17283b; font-size: 13px; }
QFrame#topbar { background: #f5f8fc; border-bottom: 1px solid #d5e0eb; }
QFrame#footer { background: #f5f8fc; border-top: 1px solid #d5e0eb; }
QLabel { background: transparent; }
QLabel#brand { font-size: 15px; font-weight: 700; }
QLabel#title { font-size: 30px; font-weight: 700; color: #132d49; }
QLabel#subtitle { font-size: 16px; font-weight: 700; color: #1b3857; }
QLabel#muted { color: #4a6078; }
QLabel#caption { color: #4a6078; font-size: 12px; }
QLabel#message { color: #1c4d7b; background: #eef6fe; padding: 8px 12px; border: 1px solid #c8dff4; }
QLabel#error { color: #842931; background: #fff3f4; padding: 8px 12px; border: 1px solid #edc2c7; }
QLabel#warning { color: #755013; background: #fff8e9; padding: 8px 12px; border: 1px solid #e8d6a8; }
QWidget#field { background: transparent; }
QLabel#empty { color: #4a6078; background: #f7faff; border: 1px dashed #cad9e8; }
QFrame#panel { background: #f6f9fd; border: 1px solid #d5e1ed; }
QFrame#loginPanel { border: 1px solid #d4dfeb; }
QLineEdit, QComboBox, QDateEdit, QDateTimeEdit, QPlainTextEdit {
  background: #ffffff; border: 1px solid #b8cadb; padding: 5px 9px;
  min-height: 23px; selection-background-color: #2566a5; selection-color: white;
}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QDateTimeEdit:focus, QPlainTextEdit:focus {
  border: 1px solid #286bb0;
}
QComboBox QAbstractItemView { selection-background-color: #d7e9fc; selection-color: #142a42; }
QPushButton {
  background: #f4f8fc; border: 1px solid #b9ccdf; border-radius: 0;
  min-height: 33px; padding: 0 14px; font-weight: 600;
}
QPushButton:hover { background: #e7f1fc; border-color: #7d9bb9; }
QPushButton:focus { border-color: #286bb0; }
QPushButton:pressed { background: #d5e7f9; }
QPushButton:disabled { color: #778697; background: #f5f6f8; border-color: #dee5ec; }
QPushButton#primary {
  background: #215f9c; color: white; border-color: #215f9c;
}
QPushButton#primary:hover { background: #194f84; }
QPushButton#primary:focus { border-color: #122e4b; }
QPushButton#primary:pressed { background: #163f67; }
QPushButton#primary:disabled { color: #778697; background: #f5f6f8; border-color: #dee5ec; }
QPushButton#tile {
  background: #f4f8fc; border-color: #c9daec; min-height: 102px;
  text-align: left; padding-left: 22px; font-size: 16px;
}
QPushButton#tile:hover, QPushButton#tile:focus { background: #e8f2fd; border-color: #7e9fc2; }
QTableView { gridline-color: #dbe5ef; border: 1px solid #cbd9e7; alternate-background-color: #f7fafc;
  selection-background-color: #dcecff; selection-color: #142a42; }
QHeaderView::section {
  background: #e0edf9; color: #233d56; border: 0; border-right: 1px solid #cbd9e7;
  border-bottom: 1px solid #cbd9e7; padding: 8px 9px; font-weight: 700;
}
QTabWidget::pane { border: 0; border-top: 1px solid #ccdbea; }
QTabBar::tab { background: #f4f8fc; border: 1px solid #ccdbea; padding: 9px 16px; }
QTabBar::tab:selected { background: #e0edf9; color: #1d5689; font-weight: 700; }
QScrollArea { border: 0; }
"""


BAG_HEADERS = ("Бирка", "Пассажир", "Рейс", "Масса, кг", "Статус")
HISTORY_HEADERS = ("Дата и время", "Операция", "Город", "Сотрудник")
PROBLEM_HEADERS = ("Бирка", "Вид проблемы", "Дата и время", "Состояние")
OPERATIONS = {
    "registered": "Регистрация", "loaded": "Погрузка", "unloaded": "Выгрузка", "issued": "Выдача",
}
OPERATION_COLORS = {
    "Зарегистрирован": "#415f7e", "Погружен": "#245b9b", "Выгружен": "#28596f",
    "Выдан": "#26634c", "Прибыл": "#26634c", "Отменён": "#883842",
    "Решённая": "#26634c", "Нерешённая": "#805111",
    "Заблокирована": "#883842", "Активна": "#26634c",
}


def label(text="", style=""):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    if style:
        widget.setObjectName(style)
    return widget


def button(text, action=None, style=""):
    widget = QPushButton(text)
    widget.setAutoDefault(False)
    if style:
        widget.setObjectName(style)
    if action is not None:
        widget.clicked.connect(action)
    return widget


def panel(name="panel"):
    widget = QFrame()
    widget.setObjectName(name)
    return widget


def field(text, widget):
    container = QWidget()
    container.setObjectName("field")
    layout = QVBoxLayout(container)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(5)
    title = label(text, "muted")
    title.setBuddy(widget)
    widget.setAccessibleName(text)
    layout.addWidget(title)
    layout.addWidget(widget)
    return container


def line(value="", placeholder="", limit=0):
    widget = QLineEdit(str(value))
    widget.setPlaceholderText(placeholder)
    if limit:
        widget.setMaxLength(limit)
    return widget


def combo(choices, selected=None, prompt=None):
    widget = QComboBox()
    widget.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    widget.setMinimumContentsLength(12)
    if prompt is not None:
        widget.addItem(prompt, None)
    for value, name in choices:
        widget.addItem(name, value)
    position = widget.findData(selected)
    if position >= 0:
        widget.setCurrentIndex(position)
    return widget


def row(*widgets):
    layout = QHBoxLayout()
    layout.setSpacing(9)
    for widget in widgets:
        if widget is None:
            layout.addStretch(1)
        elif isinstance(widget, QWidget):
            layout.addWidget(widget)
        else:
            layout.addWidget(widget[0], widget[1])
    return layout


def fixed(value, places):
    return f"{value:.{places}f}".replace(".", ",")


def date_time(value, tz):
    return value.astimezone(tz).strftime("%d.%m.%Y %H:%M")


def bag_rows(bags):
    return [(b.id, (b.tag, b.passenger.full_name, b.flight.number, fixed(b.mass, 2), BAG_STATES[b.status]))
            for b in bags]


def history_rows(history, tz):
    return [(op.id, (date_time(op.happened_at, tz), OPERATIONS[op.kind], op.city, op.actor_name))
            for op in history]


def problem_rows(problems, tz, include_description=False):
    rows = []
    for p in problems:
        values = (p.bag.tag, PROBLEM_KINDS[p.kind], date_time(p.created_at, tz),
                  "Решённая" if p.resolved else "Нерешённая")
        if include_description:
            values += (p.description,)
        rows.append((p.id, values))
    return rows


class TableModel(QAbstractTableModel):
    def __init__(self, headers, rows, parent):
        super().__init__(parent)
        self.headers = headers
        self.rows = rows

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.headers)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        value = str(self.rows[index.row()][1][index.column()])
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return value
        if role == Qt.ItemDataRole.ForegroundRole and value in OPERATION_COLORS:
            return QColor(OPERATION_COLORS[value])
        return None

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self.headers[section]
        return None


class Table(QTableView):
    selection_changed = pyqtSignal()

    def __init__(self, headers, widths, height=245):
        super().__init__()
        self.headers, self.widths = headers, widths
        self.setMinimumHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.verticalHeader().hide()
        self.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.verticalHeader().setDefaultSectionSize(34)
        self.horizontalHeader().setMinimumSectionSize(72)
        self.horizontalHeader().setStretchLastSection(True)
        self.setWordWrap(False)
        self.set_rows([])

    def set_rows(self, rows, headers=None, widths=None):
        selected = self.selected_id() if self.model() is not None else None
        model = self.model()
        self.headers = self.headers if headers is None else headers
        self.widths = self.widths if widths is None else widths
        self.setModel(TableModel(self.headers, rows, self))
        for column, width in enumerate(self.widths):
            self.setColumnWidth(column, width)
        if model is not None:
            model.deleteLater()
        self.selectionModel().selectionChanged.connect(lambda *_: self.selection_changed.emit())
        self.select_id(selected)
        self.selection_changed.emit()

    def selected_id(self):
        selected = self.selectionModel().selectedRows()
        if selected:
            return self.model().rows[selected[0].row()][0]
        return None

    def select_id(self, item_id):
        if item_id is not None:
            for index, (key, _) in enumerate(self.model().rows):
                if key == item_id:
                    self.selectRow(index)
                    self.scrollTo(self.model().index(index, 0))
                    break

    def sizeHint(self):
        return QSize(500, self.minimumHeight())


class Page(QWidget):
    def __init__(self, window, title, back=None, refresh=False):
        super().__init__()
        self.window = window
        self.service = window.service
        self.tz = window.tz

        outer = QVBoxLayout(self)
        outer.setContentsMargins(32, 24, 32, 22)
        outer.setSpacing(15)
        self.title = label(title, "title")
        self.title.setAccessibleName(title)
        self.header = row(self.title, None)
        if refresh:
            self.header.addWidget(button("Обновить", window.refresh))
        if back:
            self.header.addWidget(button(back, window.back))
        outer.addLayout(self.header)

        self.message = label("", "message")
        self.message.setWordWrap(True)
        self.message.hide()
        outer.addWidget(self.message)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(0, 0, 2, 0)
        self.body.setSpacing(13)
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)

    @property
    def actor(self):
        return self.window.actor

    def show_message(self, message, style="message"):
        self.message.setObjectName(style)
        self.message.style().unpolish(self.message)
        self.message.style().polish(self.message)
        self.message.setText(message)
        self.message.setVisible(bool(message))

    def refresh(self):
        pass
