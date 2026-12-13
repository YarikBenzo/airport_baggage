from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric,
    String, Text, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.associationproxy import association_proxy
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from .rules import calculate_volume


class Base(DeclarativeBase):
    pass


def nonblank(column):
    return CheckConstraint(f"length(btrim({column})) > 0", name=f"nonblank_{column}")


def positive(column):
    return CheckConstraint(
        f"{column} > 0 AND {column} < 'Infinity'::numeric", name=f"positive_{column}"
    )


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    code: Mapped[str] = mapped_column(String(12), unique=True)
    name: Mapped[str] = mapped_column(String(40), unique=True)


class BagStatus(Base):
    __tablename__ = "bag_statuses"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    code: Mapped[str] = mapped_column(String(12), unique=True)
    name: Mapped[str] = mapped_column(String(40), unique=True)


class FlightStatus(Base):
    __tablename__ = "flight_statuses"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    code: Mapped[str] = mapped_column(String(12), unique=True)
    name: Mapped[str] = mapped_column(String(40), unique=True)


class PlaneModel(Base):
    __tablename__ = "plane_models"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        nonblank("name"),
        CheckConstraint("length(login) >= 3 AND login = lower(btrim(login))", name="valid_login"),
            CheckConstraint("password_hash ~ '^[$]2[aby][$][0-9]{2}[$][./A-Za-z0-9]{53}$'", name="bcrypt_hash"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    login: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    password_hash: Mapped[str] = mapped_column(String(60), deferred=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"))
    role_ref: Mapped["Role"] = relationship(lazy="joined")
    role = association_proxy("role_ref", "code")
    blocked: Mapped[bool] = mapped_column(Boolean, server_default="false")


class Plane(Base):
    __tablename__ = "planes"
    __table_args__ = (nonblank("tail"), positive("max_mass"), positive("max_volume"))

    id: Mapped[int] = mapped_column(primary_key=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("plane_models.id"))
    model_ref: Mapped["PlaneModel"] = relationship(lazy="joined")
    model = association_proxy("model_ref", "name")
    tail = mapped_column(String(30), unique=True, nullable=False)
    max_mass = mapped_column(Numeric(12, 2), nullable=False)
    max_volume = mapped_column(Numeric(14, 3), nullable=False)


class Flight(Base):
    __tablename__ = "flights"
    __table_args__ = (
        nonblank("number"), nonblank("origin"), nonblank("destination"),
        CheckConstraint("lower(origin) <> lower(destination)", name="different_cities"),
        CheckConstraint("arrival > departure", name="valid_schedule"),
        )

    id: Mapped[int] = mapped_column(primary_key=True)
    number = mapped_column(String(24), unique=True, nullable=False)
    origin = mapped_column(String(80), nullable=False)
    destination = mapped_column(String(80), nullable=False)
    departure = mapped_column(DateTime(timezone=True), nullable=False)
    arrival = mapped_column(DateTime(timezone=True), nullable=False)
    plane_id = mapped_column(ForeignKey("planes.id", ondelete="RESTRICT"), nullable=False, index=True)
    status_id: Mapped[int] = mapped_column(ForeignKey("flight_statuses.id"), server_default="1")
    status_ref: Mapped["FlightStatus"] = relationship(lazy="joined")
    status = association_proxy("status_ref", "code")
    plane = relationship(Plane, lazy="joined")


class Passenger(Base):
    __tablename__ = "passengers"
    __table_args__ = (nonblank("last_name"), nonblank("first_name"))

    id: Mapped[int] = mapped_column(primary_key=True)
    last_name = mapped_column(String(70), nullable=False, index=True)
    first_name = mapped_column(String(70), nullable=False)
    middle_name = mapped_column(String(70), nullable=False, server_default="")

    @property
    def full_name(self):
        return " ".join(part for part in (self.last_name, self.first_name, self.middle_name) if part)


class Bag(Base):
    __tablename__ = "bags"
    __table_args__ = (
        nonblank("tag"), positive("mass"), positive("length"), positive("width"), positive("height"),
            Index("ix_bags_flight_status", "flight_id", "status_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tag = mapped_column(String(40), unique=True, nullable=False)
    passenger_id = mapped_column(ForeignKey("passengers.id", ondelete="RESTRICT"), nullable=False, index=True)
    flight_id = mapped_column(ForeignKey("flights.id", ondelete="RESTRICT"), nullable=False)
    mass = mapped_column(Numeric(9, 2), nullable=False)
    length = mapped_column(Numeric(9, 2), nullable=False)
    width = mapped_column(Numeric(9, 2), nullable=False)
    height = mapped_column(Numeric(9, 2), nullable=False)
    status_id: Mapped[int] = mapped_column(ForeignKey("bag_statuses.id"), server_default="1")
    status_ref: Mapped["BagStatus"] = relationship(lazy="joined")
    status = association_proxy("status_ref", "code")
    passenger = relationship(Passenger, lazy="joined")
    flight = relationship(Flight, lazy="joined")

    @property
    def volume(self):
        return calculate_volume(self.length, self.width, self.height)


class BagOperation(Base):
    __tablename__ = "bag_operations"
    __table_args__ = (
        CheckConstraint("kind IN ('registered', 'loaded', 'unloaded', 'issued')", name="valid_operation"),
        Index("uq_bag_operation", "bag_id", "kind", unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    bag_id = mapped_column(ForeignKey("bags.id", ondelete="RESTRICT"), nullable=False)
    flight_id = mapped_column(ForeignKey("flights.id", ondelete="RESTRICT"), nullable=False)
    actor_id = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    actor_name = mapped_column(String(160), nullable=False)
    kind = mapped_column(String(12), nullable=False)
    city = mapped_column(String(80), nullable=False)
    happened_at = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Problem(Base):
    __tablename__ = "problems"
    __table_args__ = (
        nonblank("description"),
        CheckConstraint("kind IN ('delay', 'loss', 'damage')", name="valid_problem_kind"),
        CheckConstraint(
            "(resolved_at IS NULL AND resolved_by IS NULL AND resolver_name IS NULL AND resolution IS NULL) OR "
            "(resolved_at IS NOT NULL AND resolved_by IS NOT NULL AND resolver_name IS NOT NULL "
            "AND resolution IS NOT NULL AND length(btrim(resolution)) > 0)",
            name="valid_resolution",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    bag_id = mapped_column(ForeignKey("bags.id", ondelete="RESTRICT"), nullable=False, index=True)
    kind = mapped_column(String(12), nullable=False)
    description = mapped_column(Text, nullable=False)
    actor_id = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    actor_name = mapped_column(String(160), nullable=False)
    created_at = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), index=True)
    resolved_at = mapped_column(DateTime(timezone=True))
    resolved_by = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    resolver_name = mapped_column(String(160))
    resolution = mapped_column(Text)
    bag = relationship(Bag, lazy="joined")

    @property
    def resolved(self):
        return self.resolved_at is not None


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_id = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    actor_login = mapped_column(String(40), nullable=False)
    action = mapped_column(String(80), nullable=False)
    details = mapped_column(JSONB, nullable=False)
    happened_at = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
