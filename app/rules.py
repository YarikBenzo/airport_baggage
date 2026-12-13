import re
from decimal import Decimal, InvalidOperation

import bcrypt


EMPLOYEE = "employee"
ADMIN = "admin"
ROLES = {EMPLOYEE: "Сотрудник", ADMIN: "Администратор"}

PLANNED = "planned"
DEPARTED = "departed"
ARRIVED = "arrived"
CANCELLED = "cancelled"
FLIGHT_STATES = {
    PLANNED: "Запланирован",
    DEPARTED: "Вылетел",
    ARRIVED: "Прибыл",
    CANCELLED: "Отменён",
}

REGISTERED = "registered"
LOADED = "loaded"
UNLOADED = "unloaded"
ISSUED = "issued"
BAG_STATES = {
    REGISTERED: "Зарегистрирован",
    LOADED: "Погружен",
    UNLOADED: "Выгружен",
    ISSUED: "Выдан",
}

# Исходный статус -> следующий статус, требуемый статус рейса, название операции.
BAG_STEPS = {
    REGISTERED: (LOADED, PLANNED, "Погрузка"),
    LOADED: (UNLOADED, ARRIVED, "Выгрузка"),
    UNLOADED: (ISSUED, ARRIVED, "Выдача"),
}
STEP_BUTTONS = {
    REGISTERED: "Подтвердить погрузку",
    LOADED: "Подтвердить выгрузку",
    UNLOADED: "Подтвердить выдачу",
}
PROBLEM_KINDS = {"delay": "Задержка", "loss": "Утрата", "damage": "Повреждение"}


class RuleError(Exception):
    pass


class SessionEnded(RuleError):
    pass


def clean_text(value, label, limit, required=True):
    value = value.strip()
    if required and not value:
        raise RuleError(f"Заполните поле «{label}».")
    if len(value) > limit:
        raise RuleError(f"Поле «{label}» должно содержать не более {limit} символов.")
    return value


def normalize_login(value):
    return clean_text(value, "Логин", 40).lower()


def valid_login(value):
    value = normalize_login(value)
    if not re.fullmatch(r"[a-zа-яё0-9._-]{3,40}", value):
        raise RuleError("Логин должен содержать от 3 до 40 букв, цифр или знаков . _ -.")
    return value


def hash_password(password, login):
    if (len(password) < 12 or len(password.encode("utf-8")) > 72
            or not any(c.isupper() for c in password)
            or not any(c.islower() for c in password)
            or not any(c.isdigit() for c in password)
            or not any(not c.isalnum() and not c.isspace() for c in password)
            or login.casefold() in password.casefold()):
        raise RuleError(
            "Пароль должен содержать от 12 символов и не более 72 байт, "
            "строчные и заглавные буквы, цифру и спецсимвол. Логин в пароле запрещён."
        )
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("ascii")


def verify_password(password, password_hash):
    raw = password.encode("utf-8")
    if not 1 <= len(raw) <= 72:
        return False
    try:
        return bcrypt.checkpw(raw, password_hash.encode("ascii"))
    except ValueError:
        return False


def positive_number(value, label, digits, scale):
    try:
        number = Decimal(str(value).strip().replace(",", "."))
        if number.is_finite() and 0 < number < 10 ** (digits - scale):
            rounded = number.quantize(Decimal(1).scaleb(-scale))
            if number == rounded:
                return rounded
    except InvalidOperation:
        pass
    raise RuleError(f"Поле «{label}» должно содержать положительное число с точностью до {scale} знаков.")


def calculate_volume(length, width, height):
    return length * width * height * Decimal("0.000001")


def next_bag_step(expected, current, flight_status):
    if expected != current:
        raise RuleError("Статус багажа уже изменён. Откройте карточку и проверьте историю.")
    if current not in BAG_STEPS:
        raise RuleError("Багаж уже выдан.")
    new_status, allowed_flight_status, action = BAG_STEPS[current]
    if flight_status != allowed_flight_status:
        raise RuleError(f"Операция «{action}» доступна, когда рейс имеет статус «{FLIGHT_STATES[allowed_flight_status]}».")
    return new_status, action


def check_capacity(mass, volume, max_mass, max_volume):
    exceeded = []
    if mass > max_mass:
        exceeded.append("массе")
    if volume > max_volume:
        exceeded.append("объёму")
    if exceeded:
        raise RuleError(f"Превышен лимит самолёта по {' и '.join(exceeded)}.")
