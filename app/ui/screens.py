from collections import Counter
from datetime import datetime, time, timedelta
from functools import partial

from PyQt6.QtCore import QDate, QSize, Qt, QTimer
from PyQt6.QtWidgets import (
    QDateEdit, QDialog, QGridLayout, QLineEdit, QTabBar, QVBoxLayout, QWidget,
)

from ..models import Flight
from ..rules import (
    ADMIN, BAG_STATES, FLIGHT_STATES, PROBLEM_KINDS, ROLES,
)
from ..services import totals
from . import editors
from .icons import section_icon
from .widgets import (
    BAG_HEADERS, HISTORY_HEADERS, PROBLEM_HEADERS, Page, Table, bag_rows, button, combo,
    date_time, field, fixed, history_rows, label, line, panel, problem_rows, row,
)


SECTIONS = (
    "Багаж", "Рейсы", "Самолёты", "Пассажиры", "Проблемы с багажом", "Отчёты", "Сотрудники",
)
BAG_WIDTHS = (140, 265, 116, 115, 145)
PROBLEM_WIDTHS = (140, 180, 160, 144, 188)
HISTORY_WIDTHS = (165, 165, 150, 230)


class LoginPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        outer = QVBoxLayout(self)
        outer.setContentsMargins(25, 16, 25, 16)
        card = panel("loginPanel")
        card.setFixedWidth(474)
        form = QVBoxLayout(card)
        form.setContentsMargins(30, 25, 30, 28)
        form.setSpacing(13)
        form.addWidget(label("Вход в систему", "title"))
        self.tabs = QTabBar()
        self.tabs.setAccessibleName("Учебные учётные записи")
        self.tabs.setExpanding(True)
        self.tabs.addTab("Сотрудник")
        self.tabs.addTab("Администратор")
        form.addWidget(self.tabs)
        self.login = line(limit=40)
        self.password = line()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        form.addWidget(field("Логин", self.login))
        form.addWidget(field("Пароль", self.password))
        self.error = label("", "error")
        self.error.setWordWrap(True)
        self.error.hide()
        form.addWidget(self.error)
        self.submit = button("Войти", self.sign_in, "primary")
        self.submit.setMinimumHeight(39)
        form.addWidget(self.submit)
        outer.addStretch(1)
        outer.addWidget(card, alignment=Qt.AlignmentFlag.AlignHCenter)
        outer.addStretch(1)

        self.tabs.currentChanged.connect(self.choose_login)
        self.login.returnPressed.connect(self.password.setFocus)
        self.password.returnPressed.connect(self.sign_in)
        QTimer.singleShot(0, self.login.setFocus)

    def choose_login(self, tab):
        self.login.clear()
        self.password.clear()
        self.error.hide()
        self.login.setFocus()

    def sign_in(self):
        self.error.hide()
        self.submit.setEnabled(False)
        try:
            self.window.sign_in(self.login.text(), self.password.text())
        finally:
            self.submit.setEnabled(True)

    def show_message(self, message, style="error"):
        self.error.setObjectName(style)
        self.error.style().unpolish(self.error)
        self.error.style().polish(self.error)
        self.error.setText(message)
        self.error.show()
        self.password.selectAll()
        self.password.setFocus()

    def refresh(self):
        pass


class MenuPage(Page):
    def __init__(self, window):
        super().__init__(window, "Главное меню")
        self.header.addWidget(button("Выйти", window.sign_out))
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(14)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        for index, name in enumerate(SECTIONS):
            if name == "Сотрудники" and self.actor.role != ADMIN:
                continue
            tile = button(name, partial(window.open_section, name), "tile")
            tile.setIcon(section_icon(name))
            tile.setIconSize(QSize(26, 26))
            grid.addWidget(tile, index // 3, index % 3)
        self.body.addLayout(grid)
        self.body.addStretch(1)


class BagsPage(Page):
    def __init__(self, window):
        super().__init__(window, "Багаж", "В главное меню", refresh=True)
        self.search = line(placeholder="Номер бирки или ФИО пассажира")
        self.flight = combo([], prompt="Все рейсы")
        self.status = combo(BAG_STATES.items(), prompt="Все статусы")
        self.table = Table(BAG_HEADERS, BAG_WIDTHS)
        self.open = button("Открыть карточку", self.open_bag)
        self.open.setEnabled(False)
        self.count = label("", "muted")
        self.body.addLayout(row((field("Бирка или пассажир", self.search), 3),
                                (field("Рейс", self.flight), 2), (field("Статус", self.status), 2)))
        self.body.addLayout(row(button("Найти", window.refresh), button("Добавить", self.add, "primary"),
                                self.open, None, self.count))
        self.body.addWidget(self.table, 1)
        self.search.returnPressed.connect(window.refresh)
        self.flight.currentIndexChanged.connect(lambda _index: window.refresh())
        self.status.currentIndexChanged.connect(lambda _index: window.refresh())
        self.table.selection_changed.connect(lambda: self.open.setEnabled(self.table.selected_id() is not None))
        self.table.doubleClicked.connect(self.open_bag)

    def refresh(self):
        current = self.flight.currentData()
        flights = self.service.choices(self.actor, Flight, lambda f: f.number, Flight.number)
        self.flight.blockSignals(True)
        self.flight.clear()
        self.flight.addItem("Все рейсы", None)
        for key, name in flights:
            self.flight.addItem(name, key)
        self.flight.setCurrentIndex(max(0, self.flight.findData(current)))
        self.flight.blockSignals(False)
        bags = self.service.list_bags(self.actor, self.search.text(), self.flight.currentData(), self.status.currentData())
        self.count.setText(f"Найдено мест: {len(bags)}")
        self.table.set_rows(bag_rows(bags))

    def open_bag(self):
        item_id = self.table.selected_id()
        if item_id is not None:
            self.window.open_bag(item_id)

    def add(self):
        def show():
            if editors.edit_bag(self).exec() == QDialog.DialogCode.Accepted:
                self.window.refresh("Багаж зарегистрирован.")
        self.window.run(show)


DIRECTORIES = {
    "Рейсы": (
        ("Рейс", "Маршрут", "Отправление", "Прибытие", "Самолёт", "Статус"),
        (108, 200, 145, 145, 150, 131), "list_flights", editors.edit_flight,
    ),
    "Самолёты": (
        ("Модель", "Бортовой номер", "Допустимая масса, кг", "Объём отсеков, м³"),
        (255, 170, 190, 185), "list_planes", editors.edit_plane,
    ),
    "Пассажиры": (("Код", "ФИО"), (112, 200), "list_passengers", editors.edit_passenger),
    "Сотрудники": (("Логин", "ФИО", "Роль", "Состояние"), (155, 286, 175, 150),
                   "list_users", editors.edit_user),
}


class DirectoryPage(Page):
    def __init__(self, window, title):
        super().__init__(window, title, "В главное меню", refresh=True)
        self.section = title
        headers, widths, service_method, self.editor = DIRECTORIES[title]
        self.read = getattr(self.service, service_method)
        self.items = {}
        self.table = Table(headers, widths)
        self.search = None
        self.open = None
        self.edit = None
        self.block = None
        actions = row()
        if title in ("Рейсы", "Пассажиры"):
            prompt = "Номер рейса" if title == "Рейсы" else "ФИО пассажира"
            self.search = line(placeholder=prompt)
            self.search.setAccessibleName(prompt)
            self.search.returnPressed.connect(window.refresh)
            actions.addWidget(self.search, 1)
            actions.addWidget(button("Найти", window.refresh))
        if self.actor.role == ADMIN or title == "Пассажиры":
            actions.addWidget(button("Добавить", partial(self.show_editor, False), "primary"))
            self.edit = button("Изменить", partial(self.show_editor, True))
            actions.addWidget(self.edit)
        if title == "Рейсы":
            self.open = button("Открыть рейс", self.open_flight)
            actions.addWidget(self.open)
            self.table.doubleClicked.connect(self.open_flight)
        if title == "Сотрудники":
            self.block = button("Заблокировать", self.change_block)
            actions.addWidget(self.block)
        if self.search is None:
            actions.addStretch(1)
        if actions.count() > 1:
            self.body.addLayout(actions)
        self.body.addWidget(self.table, 1)
        self.count = label("", "muted")
        self.body.addWidget(self.count)
        self.table.selection_changed.connect(self.selection_changed)
        self.selection_changed()

    def refresh(self):
        records = self.read(self.actor, self.search.text()) if self.search is not None else self.read(self.actor)
        self.items = {item.id: item for item in records}
        self.table.set_rows([(item.id, self.cells(item)) for item in records])
        self.count.setText(f"Записей: {len(records)}")

    def cells(self, item):
        if self.section == "Рейсы":
            return (item.number, f"{item.origin} — {item.destination}", date_time(item.departure, self.tz),
                    date_time(item.arrival, self.tz), item.plane.tail, FLIGHT_STATES[item.status])
        if self.section == "Самолёты":
            return (item.model, item.tail, fixed(item.max_mass, 2), fixed(item.max_volume, 3))
        if self.section == "Пассажиры":
            return (item.id, item.full_name)
        return (item.login, item.name, ROLES[item.role], "Заблокирована" if item.blocked else "Активна")

    def selection_changed(self):
        item = self.items.get(self.table.selected_id())
        for control in (self.edit, self.open, self.block):
            if control is not None:
                control.setEnabled(item is not None)
        if self.block is not None:
            self.block.setText("Разблокировать" if item and item.blocked else "Заблокировать")

    def open_flight(self):
        item_id = self.table.selected_id()
        if item_id is not None:
            self.window.open_flight(item_id)

    def show_editor(self, edit):
        item = self.items.get(self.table.selected_id()) if edit else None
        if edit and item is None:
            return

        def show():
            dialog = self.editor(self, item)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.window.refresh("Данные сохранены.")
                self.table.select_id(dialog.result_id)
        self.window.run(show)

    def change_block(self):
        item = self.items.get(self.table.selected_id())
        if item is None:
            return
        verb = "Разблокировать" if item.blocked else "Заблокировать"
        if self.window.confirm(self, f"{verb} учётную запись «{item.login}»?"):
            self.window.change(lambda: self.service.set_blocked(self.actor, item.id, not item.blocked),
                               "Состояние учётной записи изменено.")


class ProblemsPage(Page):
    def __init__(self, window):
        super().__init__(window, "Проблемы с багажом", "В главное меню", refresh=True)
        self.state = combo([(False, "Нерешённые"), (True, "Решённые")], prompt="Все состояния")
        self.state.setAccessibleName("Состояние проблемы")
        self.table = Table(PROBLEM_HEADERS + ("Описание",), PROBLEM_WIDTHS)
        self.open = button("Открыть", self.open_problem)
        self.open.setEnabled(False)
        self.count = label("", "muted")
        self.body.addLayout(row((field("Состояние", self.state), 2), None))
        self.body.addLayout(row(button("Добавить", self.add, "primary"), self.open, None, self.count))
        self.body.addWidget(self.table, 1)
        self.state.currentIndexChanged.connect(lambda _index: window.refresh())
        self.table.selection_changed.connect(lambda: self.open.setEnabled(self.table.selected_id() is not None))
        self.table.doubleClicked.connect(self.open_problem)

    def refresh(self):
        problems = self.service.list_problems(self.actor, resolved=self.state.currentData())
        self.table.set_rows(problem_rows(problems, self.tz, include_description=True))
        self.count.setText(f"Найдено проблем: {len(problems)}")

    def add(self):
        def show():
            if editors.add_problem(self).exec() == QDialog.DialogCode.Accepted:
                self.window.refresh("Проблема зарегистрирована.")
        self.window.run(show)

    def open_problem(self):
        item_id = self.table.selected_id()
        if item_id is None:
            return

        def show():
            problem = self.service.problem_details(self.actor, item_id)
            if editors.view_problem(self, problem).exec() == QDialog.DialogCode.Accepted:
                self.window.refresh("Проблема отмечена решённой.")
        self.window.run(show)


REPORTS = (
    ("flight", "Багаж по рейсу"),
    ("summary", "Сводка по количеству, массе и объёму"),
    ("problems", "Проблемы за период"),
    ("history", "История операций по бирке"),
)


def date_control(value):
    control = QDateEdit(value)
    control.setDisplayFormat("dd.MM.yyyy")
    control.setCalendarPopup(True)
    return control


class ReportsPage(Page):
    def __init__(self, window):
        super().__init__(window, "Отчёты", "В главное меню", refresh=True)
        self.report = combo(REPORTS)
        self.report.setMinimumWidth(280)
        self.flight = combo([], prompt="Выберите рейс")
        self.tag = line(placeholder="Введите номер бирки", limit=40)
        now = datetime.now(self.tz)
        today = QDate(now.year, now.month, now.day)
        self.from_date = date_control(QDate(today.year(), today.month(), 1))
        self.to_date = date_control(today)
        self.flight_field = field("Рейс", self.flight)
        self.tag_field = field("Номер бирки", self.tag)
        self.start_field = field("Период с", self.from_date)
        self.end_field = field("Период по", self.to_date)
        self.body.addLayout(row((field("Вид отчёта", self.report), 3), (self.flight_field, 2),
                                (self.tag_field, 2), (self.start_field, 1), (self.end_field, 1)))
        self.body.addLayout(row(button("Сформировать", self.generate, "primary"), None))
        self.hint = label("Выберите параметры и нажмите «Сформировать».", "empty")
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint.setMinimumHeight(170)
        self.body.addWidget(self.hint, 1)
        self.table = Table(BAG_HEADERS, BAG_WIDTHS)
        self.body.addWidget(self.table, 1)
        self.summary = label("", "message")
        self.summary.setWordWrap(True)
        self.body.addWidget(self.summary)
        self.generated = False
        self.report.currentIndexChanged.connect(self.parameters_changed)
        self.flight.currentIndexChanged.connect(self.parameters_changed)
        self.tag.textChanged.connect(self.parameters_changed)
        self.tag.returnPressed.connect(self.generate)
        self.from_date.dateChanged.connect(self.parameters_changed)
        self.to_date.dateChanged.connect(self.parameters_changed)
        self.parameters_changed()

    def parameters_changed(self):
        report = self.report.currentData()
        self.flight_field.setVisible(report in ("flight", "summary"))
        self.tag_field.setVisible(report == "history")
        self.start_field.setVisible(report == "problems")
        self.end_field.setVisible(report == "problems")
        self.generated = False
        self.hint.show()
        self.table.hide()
        self.summary.hide()
        self.show_message("")

    def refresh(self):
        current = self.flight.currentData()
        flights = self.service.choices(self.actor, Flight, lambda f: f.number, Flight.number)
        self.flight.blockSignals(True)
        self.flight.clear()
        self.flight.addItem("Выберите рейс", None)
        for key, name in flights:
            self.flight.addItem(name, key)
        self.flight.setCurrentIndex(max(0, self.flight.findData(current)))
        self.flight.blockSignals(False)
        if self.generated:
            self.build_report()

    def generate(self):
        self.show_message("")
        self.window.run(self.build_report)

    def build_report(self):
        report = self.report.currentData()
        if report in ("flight", "summary"):
            flight, bags = self.service.flight_details(self.actor, self.flight.currentData())
            total = totals(bags)
            if report == "summary":
                heads = ("Рейс", "Количество мест", "Масса, кг", "Объём, м³")
                widths = (140, 180, 175, 175)
                rows = [(flight.id, (flight.number, total.count, fixed(total.mass, 2), fixed(total.volume, 3)))]
            else:
                heads, widths, rows = BAG_HEADERS, BAG_WIDTHS, bag_rows(bags)
            summary = (f"Всего мест: {total.count}    |    Масса: {fixed(total.mass, 2)} кг"
                       f"    |    Объём: {fixed(total.volume, 3)} м³")
        elif report == "history":
            history = self.service.history_by_tag(self.actor, self.tag.text())
            heads, widths, rows = HISTORY_HEADERS, HISTORY_WIDTHS, history_rows(history, self.tz)
            summary = f"Операций: {len(history)}"
        else:
            start = datetime.combine(self.from_date.date().toPyDate(), time.min, tzinfo=self.tz)
            end = datetime.combine(self.to_date.date().toPyDate() + timedelta(days=1), time.min, tzinfo=self.tz)
            problems = self.service.list_problems(self.actor, start=start, end=end)
            heads, widths = PROBLEM_HEADERS + ("Описание",), PROBLEM_WIDTHS
            rows = problem_rows(problems, self.tz, include_description=True)
            counts = Counter(p.kind for p in problems)
            kinds = "    |    ".join(f"{name}: {counts[key]}" for key, name in PROBLEM_KINDS.items())
            summary = f"Всего: {len(problems)}    |    {kinds}"

        self.generated = True
        self.hint.hide()
        self.table.set_rows(rows, heads, widths)
        self.table.show()
        self.summary.setText(summary)
        self.summary.show()
