import sys

from PyQt6.QtCore import QLibraryInfo, QLocale, QTranslator
from PyQt6.QtWidgets import QApplication, QMessageBox

from app.config import ConfigError, app_timezone
from app.db import make_engine, make_sessions
from app.services import AirportService
from app.ui.widgets import STYLE
from app.ui.window import TITLE, AirportWindow


def main():
    qt = QApplication(sys.argv)
    qt.setApplicationName(TITLE)
    qt.setStyle("Fusion")
    qt.setStyleSheet(STYLE)
    locale = QLocale("ru_RU")
    QLocale.setDefault(locale)
    translator = QTranslator(qt)
    if translator.load(locale, "qtbase", "_", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        qt.installTranslator(translator)
    try:
        timezone = app_timezone()
        engine = make_engine()
    except ConfigError as error:
        dialog = QMessageBox(QMessageBox.Icon.Warning, "Настройки приложения", str(error))
        dialog.addButton("Закрыть", QMessageBox.ButtonRole.AcceptRole)
        dialog.exec()
        return 1
    window = AirportWindow(AirportService(make_sessions(engine)), timezone)
    window.show()
    try:
        return qt.exec()
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
