from functools import partial

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import QHBoxLayout, QMainWindow, QMessageBox, QStackedWidget, QVBoxLayout, QWidget
from sqlalchemy.exc import SQLAlchemyError

from ..rules import ADMIN, ROLES, RuleError, SessionEnded
from .cards import BagPage, FlightPage
from .icons import section_icon
from .screens import BagsPage, DirectoryPage, LoginPage, MenuPage, ProblemsPage, ReportsPage
from .widgets import label, panel


TITLE = "Учёт перевозки багажа на самолётах"


class AirportWindow(QMainWindow):
    def __init__(self, service, timezone):
        super().__init__()
        self.service = service
        self.tz = timezone
        self.actor = None
        self.setWindowTitle(TITLE)
        self.setWindowIcon(section_icon("Багаж"))
        self.setMinimumSize(1000, 650)
        self.resize(1280, 800)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        top = panel("topbar")
        top.setFixedHeight(54)
        title = QHBoxLayout(top)
        title.setContentsMargins(32, 0, 32, 0)
        mark = label()
        mark.setPixmap(section_icon("Багаж", 25).pixmap(QSize(25, 25)))
        mark.setFixedWidth(30)
        title.addWidget(mark)
        title.addWidget(label(TITLE, "brand"))
        title.addStretch(1)

        self.stack = QStackedWidget()
        self.footer = panel("footer")
        self.footer.setFixedHeight(40)
        footer = QHBoxLayout(self.footer)
        footer.setContentsMargins(32, 0, 32, 0)
        self.identity = label("", "muted")
        self.identity.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        footer.addStretch(1)
        footer.addWidget(self.identity)

        layout.addWidget(top)
        layout.addWidget(self.stack, 1)
        layout.addWidget(self.footer)
        self.setCentralWidget(central)
        self.refresh_shortcut = QShortcut(QKeySequence("F5"), self)
        self.refresh_shortcut.activated.connect(self.refresh)
        self.replace(LoginPage(self))

    @property
    def page(self):
        return self.stack.currentWidget()

    def replace(self, page):
        while self.stack.count():
            previous = self.stack.widget(0)
            self.stack.removeWidget(previous)
            previous.deleteLater()
        self.show_page(page)

    def show_page(self, page):
        self.stack.addWidget(page)
        self.stack.setCurrentWidget(page)
        self.refresh()
        self.update_footer()

    def back(self):
        if self.stack.count() < 2:
            return
        previous = self.page
        self.stack.setCurrentIndex(self.stack.count() - 2)
        self.stack.removeWidget(previous)
        previous.deleteLater()
        self.refresh()

    def update_footer(self):
        identity = ""
        if self.actor:
            identity = f"{self.actor.name}   ·   {self.actor.login}   ·   {ROLES[self.actor.role]}"
        self.identity.setText(identity)

    def sign_in(self, login, password):
        def login_action():
            self.actor = self.service.authenticate(login, password)
            self.replace(MenuPage(self))
        self.run(login_action)

    def end_session(self, notice=""):
        self.actor = None
        self.replace(LoginPage(self))
        if notice:
            self.page.show_message(notice)

    def sign_out(self):
        if self.actor is None:
            return
        notice = ""
        try:
            self.service.logout(self.actor)
        except SQLAlchemyError:
            notice = "Соединение с PostgreSQL потеряно. Выход выполнен."
        self.end_session(notice)

    def open_section(self, name):
        if name == "Сотрудники" and self.actor.role != ADMIN:
            self.page.show_message("Раздел доступен только администратору.", "error")
            return
        pages = {"Багаж": BagsPage, "Проблемы с багажом": ProblemsPage, "Отчёты": ReportsPage}
        form = pages.get(name, partial(DirectoryPage, title=name))
        self.show_page(form(self))

    def open_bag(self, item_id):
        self.show_page(BagPage(self, item_id))

    def open_flight(self, item_id):
        self.show_page(FlightPage(self, item_id))

    def run(self, action, saving=False):
        try:
            action()
            return True
        except SessionEnded as error:
            self.end_session(str(error))
        except RuleError as error:
            self.page.show_message(str(error), "error")
        except SQLAlchemyError:
            operation = "сохранение" if saving else "выполнение запроса"
            self.page.show_message(
                f"Не удалось подтвердить {operation}. Проверьте подключение к PostgreSQL и обновите данные.",
                "error",
            )
        return False

    def refresh(self, notice=""):
        if self.actor is None:
            return
        page = self.page
        page.show_message("")
        if self.run(page.refresh) and notice:
            page.show_message(notice)

    def change(self, action, notice):
        if self.run(action, saving=True):
            self.refresh(notice)

    @staticmethod
    def confirm(parent, prompt):
        window = QMessageBox(parent)
        window.setWindowTitle("Подтверждение")
        window.setTextFormat(Qt.TextFormat.PlainText)
        window.setText(prompt)
        confirm = window.addButton("Подтвердить", QMessageBox.ButtonRole.AcceptRole)
        cancel = window.addButton("Отмена", QMessageBox.ButtonRole.RejectRole)
        window.setDefaultButton(cancel)
        window.exec()
        return window.clickedButton() is confirm

    def closeEvent(self, event):
        if self.actor:
            try:
                self.service.logout(self.actor)
            except SQLAlchemyError:
                pass
        event.accept()
