from PyQt6.QtWidgets import QDialog, QGridLayout

from ..rules import BAG_STATES, BAG_STEPS, FLIGHT_STATES, LOADED, REGISTERED, STEP_BUTTONS
from ..services import totals
from . import editors
from .screens import BAG_WIDTHS, HISTORY_WIDTHS, PROBLEM_WIDTHS
from .widgets import (
    BAG_HEADERS, HISTORY_HEADERS, PROBLEM_HEADERS, Page, Table, bag_rows, button, combo,
    date_time, field, fixed, history_rows, label, panel, problem_rows, row,
)


class Facts:
    def __init__(self, names, columns=3):
        self.widget = panel()
        grid = QGridLayout(self.widget)
        grid.setContentsMargins(15, 11, 15, 11)
        grid.setHorizontalSpacing(17)
        grid.setVerticalSpacing(9)
        self.values = []
        for index, name in enumerate(names):
            value = label()
            value.setWordWrap(True)
            grid.addWidget(field(name, value), index // columns, index % columns)
            grid.setColumnStretch(index % columns, 1)
            self.values.append(value)

    def update(self, *values):
        for widget, value in zip(self.values, values):
            widget.setText(str(value))


class BagPage(Page):
    def __init__(self, window, item_id):
        super().__init__(window, "Карточка багажа", "Назад", refresh=True)
        self.item_id = item_id
        self.bag = None
        self.facts = Facts(("Бирка", "Пассажир", "Рейс", "Масса и объём", "Габариты", "Статус"))
        self.edit = button("Изменить", self.show_editor)
        self.next = button("Подтвердить погрузку", self.advance, "primary")
        self.add = button("Добавить проблему", self.add_problem)
        self.operation_note = label("", "muted")
        self.operation_note.setWordWrap(True)
        self.history = Table(HISTORY_HEADERS, HISTORY_WIDTHS, height=125)
        self.problems = Table(PROBLEM_HEADERS + ("Описание",), PROBLEM_WIDTHS, height=115)
        self.open = button("Открыть проблему", self.open_problem)
        self.open.setEnabled(False)
        self.body.addWidget(self.facts.widget)
        self.body.addLayout(row(self.edit, self.next, self.add, None))
        self.body.addWidget(self.operation_note)
        self.body.addWidget(label("История операций", "subtitle"))
        self.body.addWidget(self.history, 1)
        self.body.addLayout(row(label("Проблемы с багажом", "subtitle"), None, self.open))
        self.body.addWidget(self.problems, 1)
        self.problems.selection_changed.connect(lambda: self.open.setEnabled(self.problems.selected_id() is not None))
        self.problems.doubleClicked.connect(self.open_problem)
        self.edit.setEnabled(False)
        self.next.setEnabled(False)
        self.add.setEnabled(False)

    def refresh(self):
        self.bag, history, problems = self.service.bag_details(self.actor, self.item_id)
        b, f = self.bag, self.bag.flight
        dimensions = " × ".join(fixed(value, 2) for value in (b.length, b.width, b.height))
        self.facts.update(
            b.tag, b.passenger.full_name, f"{f.number} · {f.origin} — {f.destination}",
            f"{fixed(b.mass, 2)} кг / {fixed(b.volume, 3)} м³", f"{dimensions} см", BAG_STATES[b.status],
        )
        self.edit.setEnabled(b.status == REGISTERED)
        self.add.setEnabled(True)
        step = BAG_STEPS.get(b.status)
        self.next.setVisible(step is not None)
        note = f"Статус рейса: {FLIGHT_STATES[f.status]}."
        if step is not None:
            self.next.setText(STEP_BUTTONS[b.status])
            self.next.setEnabled(step[1] == f.status)
            if step[1] != f.status:
                note += f" Операция «{step[2]}» доступна при статусе «{FLIGHT_STATES[step[1]]}»."
        self.operation_note.setText(note)
        self.history.set_rows(history_rows(history, self.tz))
        self.problems.set_rows(problem_rows(problems, self.tz, include_description=True))

    def show_editor(self):
        def show():
            if editors.edit_bag(self, self.bag).exec() == QDialog.DialogCode.Accepted:
                self.window.refresh("Изменения багажа сохранены.")
        self.window.run(show)

    def advance(self):
        bag = self.bag
        if bag and self.window.confirm(self, f"{self.next.text()} для бирки «{bag.tag}»?"):
            self.window.change(
                lambda: self.service.advance_bag(self.actor, bag.id, bag.status, bag.flight_id),
                "Операция подтверждена.",
            )

    def add_problem(self):
        def show():
            if editors.add_problem(self, self.item_id).exec() == QDialog.DialogCode.Accepted:
                self.window.refresh("Проблема зарегистрирована.")
        self.window.run(show)

    def open_problem(self):
        item_id = self.problems.selected_id()
        if item_id is not None:
            def show():
                problem = self.service.problem_details(self.actor, item_id)
                if editors.view_problem(self, problem).exec() == QDialog.DialogCode.Accepted:
                    self.window.refresh("Проблема отмечена решённой.")
            self.window.run(show)


class FlightPage(Page):
    def __init__(self, window, item_id):
        super().__init__(window, "Карточка рейса", "Назад", refresh=True)
        self.item_id = item_id
        self.flight = None
        self.facts = Facts(("Рейс и маршрут", "Самолёт", "Багажных мест", "Отправление", "Прибытие", "Статус рейса"))
        self.status = combo(FLIGHT_STATES.items())
        self.save = button("Изменить статус", self.set_status, "primary")
        self.status.setAccessibleName("Новый статус рейса")
        self.save.setEnabled(False)
        self.status.setEnabled(False)
        self.status.currentIndexChanged.connect(self.status_selected)
        self.limits = Table(("Показатель", "Всего", "Погружено", "Лимит", "Остаток к погрузке"),
                            (145, 132, 133, 140, 180), height=106)
        self.limits.setFixedHeight(107)
        self.note = label("", "warning")
        self.note.setWordWrap(True)
        self.note.hide()
        self.table = Table(BAG_HEADERS, BAG_WIDTHS, height=156)
        self.open = button("Открыть багаж", self.open_bag)
        self.open.setEnabled(False)
        self.table.selection_changed.connect(lambda: self.open.setEnabled(self.table.selected_id() is not None))
        self.table.doubleClicked.connect(self.open_bag)
        self.body.addWidget(self.facts.widget)
        self.body.addLayout(row(label("Новый статус", "muted"), self.status, self.save, None))
        self.body.addWidget(label("Загрузка самолёта", "subtitle"))
        self.body.addWidget(self.limits)
        self.body.addWidget(self.note)
        self.body.addLayout(row(label("Багаж рейса", "subtitle"), None, self.open))
        self.body.addWidget(self.table, 1)

    def refresh(self):
        flight, bags = self.service.flight_details(self.actor, self.item_id)
        self.flight = flight
        plane = flight.plane
        total, loaded = totals(bags), totals([b for b in bags if b.status == LOADED])
        self.facts.update(
            f"{flight.number} · {flight.origin} — {flight.destination}",
            f"{plane.tail} · {plane.model}", total.count, date_time(flight.departure, self.tz),
            date_time(flight.arrival, self.tz), FLIGHT_STATES[flight.status],
        )
        self.status.setEnabled(True)
        self.status.setCurrentIndex(self.status.findData(flight.status))
        self.status_selected()
        self.limits.set_rows([
            ("mass", ("Масса, кг", fixed(total.mass, 2), fixed(loaded.mass, 2),
                      fixed(plane.max_mass, 2), fixed(plane.max_mass - loaded.mass, 2))),
            ("volume", ("Объём, м³", fixed(total.volume, 3), fixed(loaded.volume, 3),
                        fixed(plane.max_volume, 3), fixed(plane.max_volume - loaded.volume, 3))),
        ])
        exceeded = []
        if total.mass > plane.max_mass:
            exceeded.append("массе")
        if total.volume > plane.max_volume:
            exceeded.append("объёму")
        self.note.setVisible(bool(exceeded))
        self.note.setText(f"Весь зарегистрированный багаж превышает лимит по {' и '.join(exceeded)}.")
        self.table.set_rows(bag_rows(bags))

    def status_selected(self):
        self.save.setEnabled(self.flight is not None and self.status.currentData() != self.flight.status)

    def set_status(self):
        flight, status = self.flight, self.status.currentData()
        if flight and self.window.confirm(self, f"Установить для рейса «{flight.number}» статус «{FLIGHT_STATES[status]}»?"):
            self.window.change(
                lambda: self.service.set_flight_status(self.actor, flight.id, flight.status, status),
                "Статус рейса изменён.",
            )

    def open_bag(self):
        item_id = self.table.selected_id()
        if item_id is not None:
            self.window.open_bag(item_id)
