from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF


# Контуры для кнопок разделов в сетке 24 × 24.
GLYPHS = {
    "Багаж": (
        [(4, 8), (20, 8), (20, 20), (4, 20), (4, 8)],
        [(9, 8), (9, 4), (15, 4), (15, 8)], [(8, 8), (8, 20)], [(16, 8), (16, 20)],
    ),
    "Рейсы": (
        [(3, 13), (10, 10), (10, 5), (12, 3), (14, 5), (14, 10), (21, 13),
         (21, 16), (14, 14), (14, 18), (17, 20), (17, 21), (12, 20), (7, 21),
         (7, 20), (10, 18), (10, 14), (3, 16), (3, 13)],
    ),
    "Самолёты": (
        [(3, 15), (9, 13), (5, 6), (8, 5), (15, 11), (19, 10), (21, 11),
         (20, 13), (7, 18), (3, 15)], [(4, 21), (20, 21)],
    ),
    "Пассажиры": (
        [(3, 20), (3, 17), (6, 14), (12, 14), (15, 17), (15, 20)],
        [(17, 14), (19, 14), (21, 17), (21, 20)],
    ),
    "Проблемы с багажом": ([(12, 3), (22, 21), (2, 21), (12, 3)], [(12, 9), (12, 14)]),
    "Отчёты": (
        [(5, 3), (14, 3), (19, 8), (19, 21), (5, 21), (5, 3)],
        [(14, 3), (14, 8), (19, 8)], [(9, 17), (9, 14)], [(12, 17), (12, 11)], [(15, 17), (15, 13)],
    ),
    "Сотрудники": ([(4, 20), (4, 16), (8, 13), (16, 13), (20, 16), (20, 20), (4, 20)],),
}


def section_icon(section, size=28):
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / 24, size / 24)
    pen = QPen(QColor("#245f98"), 1.5)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    for path in GLYPHS[section]:
        painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in path]))
    if section == "Пассажиры":
        painter.drawEllipse(QPointF(9, 8), 3, 3)
        painter.drawEllipse(QPointF(17.5, 8), 2.5, 2.5)
    elif section == "Сотрудники":
        painter.drawEllipse(QPointF(12, 7), 3.5, 3.5)
    elif section == "Проблемы с багажом":
        painter.drawPoint(QPointF(12, 17.5))
    painter.end()
    return QIcon(pixmap)
