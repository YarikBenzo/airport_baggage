from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, insert, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import undefer

from .catalogs import by_code, plane_model
from .models import Role, BagStatus, FlightStatus
from .models import AuditLog, Bag, BagOperation, Flight, Passenger, Plane, Problem, User
from .rules import (
    ADMIN, FLIGHT_STATES, LOADED, PLANNED, PROBLEM_KINDS, REGISTERED, ROLES,
    RuleError, SessionEnded, calculate_volume, check_capacity, clean_text, hash_password,
    next_bag_step, positive_number, valid_login, verify_password,
)


@dataclass(frozen=True)
class Actor:
    id: int
    login: str
    name: str
    role: str


@dataclass(frozen=True)
class Totals:
    count: int
    mass: Decimal
    volume: Decimal


def totals(bags):
    return Totals(
        len(bags),
        sum((bag.mass for bag in bags), Decimal(0)),
        sum((bag.volume for bag in bags), Decimal(0)),
    )


def audit(session, actor, action, details=None, login=""):
    session.execute(insert(AuditLog).inline().values(
        actor_id=actor.id if actor else None,
        actor_login=actor.login if actor else login,
        action=action,
        details=details or {},
    ))


def record_step(session, actor, bag, flight, kind):
    session.add(BagOperation(
        bag_id=bag.id, flight_id=flight.id, actor_id=actor.id, actor_name=actor.name,
        kind=kind, city=flight.origin if kind in (REGISTERED, LOADED) else flight.destination,
    ))


CONFLICTS = {
    "bags_tag_key": "Багаж с таким номером бирки уже существует.",
    "flights_number_key": "Рейс с таким номером уже существует.",
    "planes_tail_key": "Самолёт с таким бортовым номером уже существует.",
    "users_login_key": "Учётная запись с таким логином уже существует.",
    "uq_bag_operation": "Эта операция уже зарегистрирована.",
}

VOLUME = calculate_volume(Bag.length, Bag.width, Bag.height)
# Этот запрос используется при погрузке и изменении лимитов самолёта.
LOADED_TOTALS = select(
    Bag.flight_id, func.sum(Bag.mass), func.sum(VOLUME)
).where(Bag.status == LOADED).group_by(Bag.flight_id)


class AirportService:
    def __init__(self, sessions):
        self.sessions = sessions

    def authenticate(self, login, password):
        login = login.strip().lower()
        with self.sessions.begin() as session:
            user = session.scalar(select(User).options(undefer(User.password_hash)).where(User.login == login))
            if not user or not verify_password(password, user.password_hash):
                error = "Неверный логин или пароль. Проверьте введённые данные."
                audit(session, user, "Неудачный вход", login=login[:40])
            elif user.blocked:
                error = "Учётная запись заблокирована. Обратитесь к администратору."
                audit(session, user, "Вход заблокирован")
            else:
                audit(session, user, "Вход")
                return Actor(user.id, user.login, user.name, user.role)
        raise RuleError(error)

    def logout(self, actor):
        with self.sessions.begin() as session:
            audit(session, actor, "Выход")

    @contextmanager
    def transaction(self, actor, admin=False):
        try:
            with self.sessions.begin() as session:
                user = session.get(User, actor.id)
                if not user or user.blocked:
                    raise SessionEnded("Учётная запись заблокирована. Войдите под действующей записью.")
                if user.role != actor.role:
                    raise SessionEnded("Роль изменилась. Войдите в систему заново.")
                if admin and user.role != ADMIN:
                    raise RuleError("Действие доступно только администратору.")
                role = "SET LOCAL ROLE baggage_admin" if user.role == ADMIN else "SET LOCAL ROLE baggage_employee"
                session.execute(text(role))
                yield session, user
        except IntegrityError as error:
            constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
            raise RuleError(CONFLICTS.get(constraint, "Сохранение отклонено. Проверьте заполненные данные.")) from None

    @staticmethod
    def get(session, model, item_id, lock=False):
        if item_id is None:
            raise RuleError("Выберите запись из списка.")
        if lock:
            item = session.scalar(select(model).where(model.id == item_id)
                                  .with_for_update(of=model).execution_options(populate_existing=True))
        else:
            item = session.get(model, item_id)
        if item is None:
            raise RuleError("Запись не найдена. Обновите список.")
        return item

    def choices(self, actor, model, label, order, *filters):
        with self.transaction(actor) as (session, _):
            items = session.scalars(select(model).where(*filters).order_by(order))
            return [(item.id, label(item)) for item in items]

    def list_passengers(self, actor, query=""):
        name = func.lower(func.concat_ws(" ", Passenger.last_name, Passenger.first_name, Passenger.middle_name))
        with self.transaction(actor) as (session, _):
            return list(session.scalars(select(Passenger)
                       .where(name.contains(query.strip().lower(), autoescape=True))
                       .order_by(Passenger.last_name, Passenger.first_name, Passenger.id)))

    def list_planes(self, actor):
        with self.transaction(actor) as (session, _):
            return list(session.scalars(select(Plane).order_by(Plane.tail)))

    def list_flights(self, actor, query=""):
        with self.transaction(actor) as (session, _):
            return list(session.scalars(select(Flight)
                        .where(func.lower(Flight.number).contains(query.strip().lower(), autoescape=True))
                        .order_by(Flight.departure.desc(), Flight.id)))

    def list_users(self, actor):
        with self.transaction(actor, admin=True) as (session, _):
            return list(session.scalars(select(User).order_by(User.login)))

    def list_bags(self, actor, query="", flight_id=None, status=None):
        with self.transaction(actor) as (session, _):
            return self.bags_query(session, query, flight_id, status)

    @staticmethod
    def bags_query(session, query="", flight_id=None, status=None):
        statement = select(Bag).order_by(Bag.id.desc())
        if query.strip():
            data = func.lower(func.concat_ws(" ", Bag.tag, Passenger.last_name,
                                             Passenger.first_name, Passenger.middle_name))
            statement = statement.join(Passenger, Bag.passenger_id == Passenger.id)
            statement = statement.where(data.contains(query.strip().lower(), autoescape=True))
        if flight_id is not None:
            statement = statement.where(Bag.flight_id == flight_id)
        if status:
            statement = statement.where(Bag.status == status)
        return list(session.scalars(statement))

    def list_problems(self, actor, resolved=None, start=None, end=None):
        statement = select(Problem).order_by(Problem.created_at.desc(), Problem.id.desc())
        if resolved is not None:
            criterion = Problem.resolved_at.is_not(None) if resolved else Problem.resolved_at.is_(None)
            statement = statement.where(criterion)
        if start is not None and end is not None:
            if start >= end:
                raise RuleError("Начало периода должно быть не позже окончания.")
            statement = statement.where(Problem.created_at >= start, Problem.created_at < end)
        with self.transaction(actor) as (session, _):
            return list(session.scalars(statement))

    def problem_details(self, actor, problem_id):
        with self.transaction(actor) as (session, _):
            return self.get(session, Problem, problem_id)

    @staticmethod
    def operation_history(session, bag_id):
        return list(session.scalars(select(BagOperation).where(BagOperation.bag_id == bag_id)
                                    .order_by(BagOperation.happened_at, BagOperation.id)))

    def history_by_tag(self, actor, tag):
        tag = clean_text(tag.upper(), "Номер бирки", 40)
        with self.transaction(actor) as (session, _):
            bag_id = session.scalar(select(Bag.id).where(Bag.tag == tag))
            if bag_id is None:
                raise RuleError("Багаж с таким номером бирки не найден.")
            return self.operation_history(session, bag_id)

    def bag_details(self, actor, bag_id):
        with self.transaction(actor) as (session, _):
            bag = self.get(session, Bag, bag_id)
            history = self.operation_history(session, bag_id)
            problems = list(session.scalars(select(Problem).where(Problem.bag_id == bag_id)
                                            .order_by(Problem.created_at, Problem.id)))
            return bag, history, problems

    def flight_details(self, actor, flight_id):
        with self.transaction(actor) as (session, _):
            flight = self.get(session, Flight, flight_id)
            return flight, self.bags_query(session, flight_id=flight_id)

    def save_passenger(self, actor, item_id, last_name, first_name, middle_name):
        with self.transaction(actor) as (session, user):
            item = self.get(session, Passenger, item_id, lock=True) if item_id is not None else Passenger()
            item.last_name = clean_text(last_name, "Фамилия", 70)
            item.first_name = clean_text(first_name, "Имя", 70)
            item.middle_name = clean_text(middle_name, "Отчество", 70, required=False)
            session.add(item)
            session.flush()
            audit(session, user, "Изменение пассажира" if item_id else "Добавление пассажира",
                  {"passenger_id": item.id})
            return item.id

    @staticmethod
    def lock_plane(session, plane_id):
        # Одна блокировка на самолёт для погрузки, переназначения и изменения лимитов.
        session.execute(select(func.pg_advisory_xact_lock(1, plane_id)))

    def save_plane(self, actor, item_id, model, tail, max_mass, max_volume):
        with self.transaction(actor, admin=True) as (session, user):
            mass = positive_number(max_mass, "Допустимая масса", 12, 2)
            volume = positive_number(max_volume, "Вместимость", 14, 3)
            if item_id is not None:
                self.lock_plane(session, item_id)
                item = self.get(session, Plane, item_id)
                for _, loaded_mass, loaded_volume in session.execute(
                    LOADED_TOTALS.join(Flight, Bag.flight_id == Flight.id).where(Flight.plane_id == item_id)
                ):
                    check_capacity(loaded_mass, loaded_volume, mass, volume)
            else:
                item = Plane()
            item.model_ref = plane_model(session, clean_text(model, "Модель", 80))
            item.tail = clean_text(tail.upper(), "Бортовой номер", 30)
            item.max_mass, item.max_volume = mass, volume
            session.add(item)
            session.flush()
            audit(session, user, "Изменение самолёта" if item_id else "Добавление самолёта",
                  {"plane_id": item.id})
            return item.id

    def save_flight(self, actor, item_id, number, origin, destination, departure, arrival, plane_id):
        with self.transaction(actor, admin=True) as (session, user):
            if (not isinstance(departure, datetime) or not isinstance(arrival, datetime)
                    or departure.utcoffset() is None or arrival.utcoffset() is None or arrival <= departure):
                raise RuleError("Укажите дату и время. Прибытие должно быть позже отправления.")
            item = self.get(session, Flight, item_id, lock=True) if item_id is not None else Flight(status_ref=by_code(session, FlightStatus, PLANNED))
            if plane_id is None:
                raise RuleError("Выберите самолёт.")
            self.lock_plane(session, plane_id)
            plane = self.get(session, Plane, plane_id)
            if item_id is not None and item.plane_id != plane_id:
                loaded = session.execute(LOADED_TOTALS.where(Bag.flight_id == item_id)).one_or_none()
                if loaded:
                    check_capacity(loaded[1], loaded[2], plane.max_mass, plane.max_volume)
            item.number = clean_text(number.upper(), "Номер рейса", 24)
            item.origin = clean_text(origin, "Город отправления", 80)
            item.destination = clean_text(destination, "Город прибытия", 80)
            if item.origin.lower() == item.destination.lower():
                raise RuleError("Города отправления и прибытия должны различаться.")
            item.departure, item.arrival, item.plane_id = departure, arrival, plane_id
            session.add(item)
            session.flush()
            audit(session, user, "Изменение рейса" if item_id else "Добавление рейса",
                  {"flight_id": item.id})
            return item.id

    def set_flight_status(self, actor, flight_id, expected, status):
        with self.transaction(actor) as (session, user):
            flight = self.get(session, Flight, flight_id, lock=True)
            if expected != flight.status:
                raise RuleError("Статус рейса уже изменён. Проверьте актуальные данные.")
            if status not in FLIGHT_STATES:
                raise RuleError("Выберите статус рейса.")
            if status == flight.status:
                return
            flight.status_ref = by_code(session, FlightStatus, status)
            audit(session, user, "Изменение статуса рейса", {
                "flight_id": flight.id, "before": FLIGHT_STATES[expected], "after": FLIGHT_STATES[status],
            })

    def save_bag(self, actor, item_id, tag, passenger_id, flight_id, mass, length, width, height):
        with self.transaction(actor) as (session, user):
            tag = clean_text(tag.upper(), "Бирка", 40)
            if flight_id is None or passenger_id is None:
                raise RuleError("Выберите пассажира и рейс.")
            if item_id is not None:
                bag = self.get(session, Bag, item_id, lock=True)
                if bag.status != REGISTERED:
                    raise RuleError("Изменение багажа доступно до погрузки.")
                if bag.tag != tag and session.scalar(select(Problem.id).where(Problem.bag_id == item_id).limit(1)):
                    raise RuleError("У багажа есть связанная проблема. Изменить номер бирки нельзя.")
            else:
                bag = Bag(status_ref=by_code(session, BagStatus, REGISTERED))
            flight = self.get(session, Flight, flight_id, lock=True)
            if flight.status != PLANNED:
                raise RuleError("Регистрация и изменение багажа доступны только на запланированном рейсе.")
            self.get(session, Passenger, passenger_id)
            previous_tag, previous_flight_id = bag.tag, bag.flight_id
            bag.tag, bag.passenger_id, bag.flight_id = tag, passenger_id, flight_id
            bag.mass = positive_number(mass, "Масса", 9, 2)
            bag.length = positive_number(length, "Длина", 9, 2)
            bag.width = positive_number(width, "Ширина", 9, 2)
            bag.height = positive_number(height, "Высота", 9, 2)
            session.add(bag)
            session.flush()
            if item_id is None:
                record_step(session, user, bag, flight, REGISTERED)
            audit(session, user, "Изменение багажа" if item_id else "Регистрация багажа", {
                "bag_id": bag.id, "tag": bag.tag, "previous_tag": previous_tag,
                "flight_id": flight_id, "previous_flight_id": previous_flight_id,
            })
            return bag.id

    def advance_bag(self, actor, bag_id, expected_status, expected_flight):
        with self.transaction(actor) as (session, user):
            bag = self.get(session, Bag, bag_id, lock=True)
            if bag.flight_id != expected_flight:
                raise RuleError("Багаж перенесён на другой рейс. Проверьте сведения в карточке.")
            flight = self.get(session, Flight, bag.flight_id, lock=True)
            status, action = next_bag_step(expected_status, bag.status, flight.status)
            if status == LOADED:
                self.lock_plane(session, flight.plane_id)
                plane = session.get(Plane, flight.plane_id, populate_existing=True)
                loaded = session.execute(LOADED_TOTALS.where(Bag.flight_id == flight.id)).one_or_none()
                mass, volume = loaded[1:] if loaded else (Decimal(0), Decimal(0))
                check_capacity(mass + bag.mass, volume + bag.volume, plane.max_mass, plane.max_volume)
            bag.status_ref = by_code(session, BagStatus, status)
            record_step(session, user, bag, flight, status)
            audit(session, user, action, {"bag_id": bag.id, "tag": bag.tag, "flight_id": flight.id})

    def add_problem(self, actor, bag_id, kind, description):
        with self.transaction(actor) as (session, user):
            bag = self.get(session, Bag, bag_id, lock=True)
            if kind not in PROBLEM_KINDS:
                raise RuleError("Выберите вид проблемы.")
            problem = Problem(
                bag_id=bag.id, kind=kind, description=clean_text(description, "Описание", 3000),
                actor_id=user.id, actor_name=user.name,
            )
            session.add(problem)
            session.flush()
            audit(session, user, "Регистрация проблемы", {"problem_id": problem.id, "bag_id": bag.id})
            return problem.id

    def resolve_problem(self, actor, problem_id, resolution):
        with self.transaction(actor) as (session, user):
            problem = self.get(session, Problem, problem_id, lock=True)
            if problem.resolved:
                raise RuleError("Проблема уже отмечена решённой.")
            problem.resolution = clean_text(resolution, "Пояснение решения", 3000)
            problem.resolved_at = func.now()
            problem.resolved_by = user.id
            problem.resolver_name = user.name
            audit(session, user, "Решение проблемы", {"problem_id": problem.id, "bag_id": problem.bag_id})

    @staticmethod
    def protect_admin(session, item):
        if item.role == ADMIN and not item.blocked:
            count = session.scalar(select(func.count(User.id)).where(User.role == ADMIN, User.blocked.is_(False)))
            if count <= 1:
                raise RuleError("Должен остаться хотя бы один активный администратор.")

    def save_user(self, actor, item_id, login, name, role, password):
        with self.transaction(actor, admin=True) as (session, user):
            if role not in ROLES:
                raise RuleError("Выберите роль сотрудника.")
            login = valid_login(login)
            password_hash = hash_password(password, login) if password or item_id is None else None
            session.execute(text("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE"))
            item = self.get(session, User, item_id) if item_id is not None else User()
            if role != ADMIN:
                self.protect_admin(session, item)
            item.login = login
            item.name = clean_text(name, "ФИО", 160)
            item.role_ref = by_code(session, Role, role)
            if password_hash is not None:
                item.password_hash = password_hash
            session.add(item)
            session.flush()
            audit(session, user, "Изменение сотрудника" if item_id else "Добавление сотрудника",
                  {"user_id": item.id, "login": item.login})
            return item.id

    def set_blocked(self, actor, item_id, blocked):
        with self.transaction(actor, admin=True) as (session, user):
            session.execute(text("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE"))
            item = self.get(session, User, item_id)
            if item.blocked == blocked:
                return
            if blocked:
                self.protect_admin(session, item)
            item.blocked = blocked
            audit(session, user, "Блокировка сотрудника" if blocked else "Разблокировка сотрудника",
                  {"user_id": item.id, "login": item.login})
