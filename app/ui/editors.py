from datetime import datetime, timedelta

from PyQt6.QtCore import QDateTime, Qt
from PyQt6.QtWidgets import (
    QComboBox, QDateTimeEdit, QDialog, QFormLayout, QLineEdit, QPlainTextEdit,
    QScrollArea, QVBoxLayout, QWidget,
)
from sqlalchemy.exc import SQLAlchemyError

from ..models import Bag, Flight, Passenger, Plane
from ..rules import BAG_STATES, PLANNED, PROBLEM_KINDS, ROLES, RuleError, SessionEnded
from .widgets import button, combo, date_time, fixed, label, line, row


class FormDialog(QDialog):
    def __init__(self, page, title, fields, save=None, save_label="Сохранить"):
        super().__init__(page)
        self.page = page
        self.setWindowTitle(title)
        self.resize(590, min(580, 150 + 44 * len(fields)))
        self.fields = [widget for _, widget in fields]
        self.result_id = None
        self.save = save
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 18)
        outer.addWidget(label(title, "subtitle"))
        self.error = label("", "error")
        self.error.setWordWrap(True)
        self.error.hide()
        outer.addWidget(self.error)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        form = QFormLayout(inner)
        form.setContentsMargins(0, 8, 3, 8)
        form.setVerticalSpacing(9)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        for prompt, widget in fields:
            caption = label(prompt, "muted")
            caption.setBuddy(widget)
            widget.setAccessibleName(prompt)
            form.addRow(caption, widget)
        scroll.setWidget(inner)
        outer.addWidget(scroll)
        cancel = button("Отмена" if save else "Закрыть", self.reject)
        actions = row(None, cancel)
        if save is not None:
            submit = button(save_label, self.submit, "primary")
            submit.setDefault(True)
            actions.addWidget(submit)
        outer.addLayout(actions)

    def submit(self):
        try:
            self.result_id = self.save(*(self.value(widget) for widget in self.fields))
        except SessionEnded as error:
            self.reject()
            self.page.window.end_session(str(error))
        except RuleError as error:
            self.show_error(str(error))
        except SQLAlchemyError:
            self.show_error("Не удалось сохранить данные. Проверьте подключение к PostgreSQL и повторите попытку.")
        else:
            self.accept()

    def show_error(self, message):
        self.error.setText(message)
        self.error.show()

    def value(self, widget):
        if isinstance(widget, QComboBox):
            return widget.currentData()
        if isinstance(widget, QDateTimeEdit):
            return widget.dateTime().toPyDateTime().replace(tzinfo=self.page.tz)
        if isinstance(widget, QPlainTextEdit):
            return widget.toPlainText()
        if isinstance(widget, QLineEdit):
            return widget.text()
        return widget.text()


def date_edit(value, tz):
    local = value.astimezone(tz).replace(tzinfo=None)
    widget = QDateTimeEdit(QDateTime(local))
    widget.setDisplayFormat("dd.MM.yyyy HH:mm")
    widget.setCalendarPopup(True)
    return widget


def paragraph(value="", readonly=False):
    widget = QPlainTextEdit(value)
    widget.setReadOnly(readonly)
    widget.setTabChangesFocus(True)
    widget.setFixedHeight(82)
    return widget


def edit_passenger(page, item=None):
    fields = [
        ("Фамилия", line(item.last_name if item else "", limit=70)),
        ("Имя", line(item.first_name if item else "", limit=70)),
        ("Отчество", line(item.middle_name if item else "", limit=70)),
    ]
    title = "Изменение пассажира" if item else "Новый пассажир"
    save = lambda *values: page.service.save_passenger(page.actor, item.id if item else None, *values)
    return FormDialog(page, title, fields, save)


def edit_plane(page, item=None):
    fields = [
        ("Модель", line(item.model if item else "", limit=80)),
        ("Бортовой номер", line(item.tail if item else "", limit=30)),
        ("Допустимая масса, кг", line(fixed(item.max_mass, 2) if item else "", "Например, 2100,00")),
        ("Объём отсеков, м³", line(fixed(item.max_volume, 3) if item else "", "Например, 14,000")),
    ]
    title = "Изменение самолёта" if item else "Новый самолёт"
    save = lambda *values: page.service.save_plane(page.actor, item.id if item else None, *values)
    return FormDialog(page, title, fields, save)


def edit_flight(page, item=None):
    planes = page.service.choices(page.actor, Plane, lambda p: f"{p.tail} · {p.model}", Plane.tail)
    if not planes:
        raise RuleError("Добавьте самолёт в разделе «Самолёты».")
    now = datetime.now(page.tz).replace(second=0, microsecond=0)
    fields = [
        ("Номер рейса", line(item.number if item else "", "Например, КВ-201", 24)),
        ("Город отправления", line(item.origin if item else "", limit=80)),
        ("Город прибытия", line(item.destination if item else "", limit=80)),
        ("Отправление", date_edit(item.departure if item else now, page.tz)),
        ("Прибытие", date_edit(item.arrival if item else now + timedelta(hours=2), page.tz)),
        ("Самолёт", combo(planes, item.plane_id if item else None, "Выберите самолёт")),
    ]
    title = "Изменение рейса" if item else "Новый рейс"
    save = lambda *values: page.service.save_flight(page.actor, item.id if item else None, *values)
    return FormDialog(page, title, fields, save)


def edit_bag(page, item=None):
    passengers = page.service.choices(page.actor, Passenger, lambda p: p.full_name, Passenger.last_name)
    flights = page.service.choices(page.actor, Flight, lambda f: f"{f.number} · {f.origin} — {f.destination}",
                                   Flight.number, Flight.status == PLANNED)
    if not passengers or not flights:
        raise RuleError("Для регистрации нужны пассажир и запланированный рейс.")
    fields = [
        ("Номер бирки", line(item.tag if item else "", "Например, 0012345690", 40)),
        ("Пассажир", combo(passengers, item.passenger_id if item else None, "Выберите пассажира")),
        ("Рейс", combo(flights, item.flight_id if item else None, "Выберите рейс")),
        ("Масса, кг", line(fixed(item.mass, 2) if item else "", "Например, 18,50")),
        ("Длина, см", line(fixed(item.length, 2) if item else "")),
        ("Ширина, см", line(fixed(item.width, 2) if item else "")),
        ("Высота, см", line(fixed(item.height, 2) if item else "")),
    ]
    title = "Изменение багажа" if item else "Регистрация багажа"
    save = lambda *values: page.service.save_bag(page.actor, item.id if item else None, *values)
    return FormDialog(page, title, fields, save)


def edit_user(page, item=None):
    password = line(placeholder="Оставьте пустым, чтобы сохранить пароль" if item else "От 12 символов")
    password.setEchoMode(QLineEdit.EchoMode.Password)
    fields = [
        ("Логин", line(item.login if item else "", limit=40)),
        ("ФИО", line(item.name if item else "", limit=160)),
        ("Роль", combo(ROLES.items(), item.role if item else None, "Выберите роль")),
        ("Пароль", password),
    ]
    title = "Изменение сотрудника" if item else "Новый сотрудник"
    save = lambda *values: page.service.save_user(page.actor, item.id if item else None, *values)
    return FormDialog(page, title, fields, save)


def add_problem(page, bag_id=None):
    bags = page.service.choices(page.actor, Bag, lambda b: f"{b.tag} · {b.passenger.full_name}", Bag.tag)
    if not bags:
        raise RuleError("Сначала зарегистрируйте багаж.")
    selector = combo(bags, bag_id, "Выберите бирку")
    selector.setEnabled(bag_id is None)
    fields = [
        ("Номер бирки", selector),
        ("Вид проблемы", combo(PROBLEM_KINDS.items(), prompt="Выберите вид")),
        ("Описание", paragraph()),
    ]
    return FormDialog(page, "Новая проблема", fields,
                      lambda *values: page.service.add_problem(page.actor, *values))


def view_problem(page, problem):
    fields = [
        ("Номер бирки", label(problem.bag.tag)),
        ("Вид проблемы", label(PROBLEM_KINDS[problem.kind])),
        ("Дата и сотрудник", label(f"{date_time(problem.created_at, page.tz)} · {problem.actor_name}")),
        ("Этап перевозки", label(BAG_STATES[problem.bag.status])),
        ("Описание", paragraph(problem.description, readonly=True)),
    ]
    if problem.resolved:
        fields.extend([
            ("Решено", label(f"{date_time(problem.resolved_at, page.tz)} · {problem.resolver_name}")),
            ("Пояснение решения", paragraph(problem.resolution, readonly=True)),
        ])
        return FormDialog(page, "Сведения о проблеме", fields)
    resolution = paragraph()
    fields.append(("Пояснение решения", resolution))
    return FormDialog(page, "Сведения о проблеме", fields,
                      lambda *values: page.service.resolve_problem(page.actor, problem.id, values[-1]),
                      "Отметить решённой")
